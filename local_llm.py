"""
local_llm.py -- 내장 로컬 LLM 런타임 (외부 서버 탐색 없음)

앱이 스스로:
  1) OS에 맞는 llama.cpp 실행 파일을 내려받아 압축을 풀고
  2) GGUF 모델 파일을 내려받은 뒤
  3) 자기 프로세스로 llama-server 를 띄워 127.0.0.1 의 임의 포트에 바인딩하고
  4) 앱이 종료될 때 자식 프로세스를 함께 정리합니다.

사용자는 Ollama 같은 서버를 따로 설치/실행할 필요가 없습니다.
(llama-cpp-python 이 설치되어 있으면 프로세스 없이 파이썬 안에서 바로 추론합니다.)

저장 위치: ~/.pixel_agent_office/{models,runtime}
"""

from __future__ import annotations

import atexit
import json
import os
import platform
import shutil
import socket
import subprocess
import sys
import tarfile
import threading
import time
import urllib.request
import zipfile

try:
    import paths as _paths
    _paths.migrate()
    APP_DIR = str(_paths.DATA_DIR)
    MODEL_DIR = str(_paths.MODEL_DIR)
    RUNTIME_DIR = str(_paths.RUNTIME_DIR)
    LOG_PATH = str(_paths.LOG_PATH)
except Exception:                                              # noqa: BLE001
    APP_DIR = os.path.join(os.path.expanduser("~"), ".pixel_agent_office")
    MODEL_DIR = os.path.join(APP_DIR, "models")
    RUNTIME_DIR = os.path.join(APP_DIR, "runtime")
    LOG_PATH = os.path.join(APP_DIR, "llama-server.log")

LLAMA_TAG = "b13171"
_GH = f"https://github.com/ggml-org/llama.cpp/releases/download/{LLAMA_TAG}"
_HF = "https://huggingface.co"

# id -> (표시 이름, 파일명, URL, 대략 크기(MB), 설명)
MODELS = {
    # 32K 컨텍스트 · Q4_K_M(4비트) · KV 캐시 q8 → 같은 램으로 문맥을 8배 넓힌다
    "qwen3-1.7b": (
        "Qwen3 1.7B", "Qwen3-1.7B-Q4_K_M.gguf",
        f"{_HF}/unsloth/Qwen3-1.7B-GGUF/resolve/main/Qwen3-1.7B-Q4_K_M.gguf",
        1056, "32K 문맥 · 성능 최고 · PC 추천",
    ),
    "qwen3-0.6b": (
        "Qwen3 0.6B", "Qwen3-0.6B-Q4_K_M.gguf",
        f"{_HF}/unsloth/Qwen3-0.6B-GGUF/resolve/main/Qwen3-0.6B-Q4_K_M.gguf",
        378, "32K 문맥 · 가볍고 똑똑 · 모바일 추천",
    ),
    "lfm2-350m": (
        "LFM2 350M", "LFM2-350M-Q4_K_M.gguf",
        f"{_HF}/LiquidAI/LFM2-350M-GGUF/resolve/main/LFM2-350M-Q4_K_M.gguf",
        208, "32K 문맥 · 초경량 · 가장 빠름",
    ),
}
DEFAULT_MODEL = "qwen3-0.6b"

# (system, machine) -> (파일명, 압축형식)
RUNTIMES = {
    ("Linux", "x86_64"): (f"llama-{LLAMA_TAG}-bin-ubuntu-x64.tar.gz", "tar"),
    ("Linux", "aarch64"): (f"llama-{LLAMA_TAG}-bin-ubuntu-arm64.tar.gz", "tar"),
    ("Linux", "arm64"): (f"llama-{LLAMA_TAG}-bin-ubuntu-arm64.tar.gz", "tar"),
    ("Windows", "AMD64"): (f"llama-{LLAMA_TAG}-bin-win-cpu-x64.zip", "zip"),
    ("Windows", "x86_64"): (f"llama-{LLAMA_TAG}-bin-win-cpu-x64.zip", "zip"),
    ("Windows", "ARM64"): (f"llama-{LLAMA_TAG}-bin-win-cpu-arm64.zip", "zip"),
    ("Darwin", "arm64"): (f"llama-{LLAMA_TAG}-bin-macos-arm64.tar.gz", "tar"),
    ("Darwin", "x86_64"): (f"llama-{LLAMA_TAG}-bin-macos-x64.tar.gz", "tar"),
}

STATE = {
    "state": "idle",      # idle | downloading | extracting | starting | ready | error
    "progress": 0.0,
    "message": "아직 준비되지 않음",
    "model": DEFAULT_MODEL,
    "engine": "",
}
_lock = threading.Lock()
_boot_thread: threading.Thread | None = None
_proc: subprocess.Popen | None = None
_port: int | None = None
_llm = None            # llama-cpp-python 인스턴스 (있으면)
_ready = threading.Event()
_last_use = time.time()
_idle_thread: threading.Thread | None = None


# ------------------------------------------------------------------ util --
def _set(**kw):
    with _lock:
        STATE.update(kw)


def status() -> dict:
    with _lock:
        return dict(STATE)


def is_ready() -> bool:
    return _ready.is_set() and (STATE["state"] == "ready")


def is_busy() -> bool:
    return STATE["state"] in ("downloading", "extracting", "starting")


def model_path(model_id: str | None = None) -> str:
    mid = model_id or STATE["model"]
    return os.path.join(MODEL_DIR, MODELS[mid][1])


def has_model(model_id: str | None = None) -> bool:
    """이미 받아둔 모델이면 True (다시 내려받지 않는다)."""
    p = model_path(model_id)
    if not (os.path.exists(p) and os.path.getsize(p) > 1_000_000):
        return False
    ok = p + ".ok"
    if os.path.exists(ok):
        try:
            return int(open(ok, encoding="utf-8").read().strip() or 0) == os.path.getsize(p)
        except Exception:
            return True
    return True


def runtime_binary() -> str | None:
    key = (platform.system(), platform.machine())
    entry = RUNTIMES.get(key)
    if not entry:
        return None
    name = "llama-server.exe" if platform.system() == "Windows" else "llama-server"
    for root, _dirs, files in os.walk(RUNTIME_DIR):
        if name in files:
            return os.path.join(root, name)
    return None


def runtime_supported() -> bool:
    return (platform.system(), platform.machine()) in RUNTIMES


# -------------------------------------------------------------- download --
def _download(url: str, dest: str, label: str, lo: float = 0.0, hi: float = 1.0) -> None:
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    tmp = dest + ".part"
    already = os.path.getsize(tmp) if os.path.exists(tmp) else 0
    headers = {"User-Agent": "pixel-agent-office/2.0"}
    if already:
        headers["Range"] = f"bytes={already}-"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=60) as r:
        code = getattr(r, "status", 200)
        if code != 206:
            already = 0                      # 이어받기 미지원 → 처음부터
        cr = r.headers.get("Content-Range") or ""
        if code == 206 and "/" in cr:
            total = int(cr.split("/")[-1])
        else:
            total = int(r.headers.get("Content-Length") or 0)
        with open(tmp, "ab" if already else "wb") as f:
          got = already
          while True:
            chunk = r.read(262144)
            if not chunk:
                break
            f.write(chunk)
            got += len(chunk)
            if total:
                frac = min(1.0, got / total)
                _set(progress=lo + (hi - lo) * frac,
                     message=f"{label} 내려받는 중 {got // 1048576}/{total // 1048576}MB")
            else:
                _set(progress=lo + (hi - lo) * 0.5,
                     message=f"{label} 내려받는 중 {got // 1048576}MB")
          if total and got != total:
            raise RuntimeError(f"내려받기가 중간에 끊겼습니다 ({got}/{total} bytes)")
    os.replace(tmp, dest)
    try:
        with open(dest + ".ok", "w", encoding="utf-8") as m:
            m.write(str(os.path.getsize(dest)))
    except Exception:
        pass


def _safe_extract(archive: str, kind: str, dest: str) -> None:
    os.makedirs(dest, exist_ok=True)
    dest_abs = os.path.abspath(dest)

    def _ok(name: str) -> bool:
        target = os.path.abspath(os.path.join(dest, name))
        return target.startswith(dest_abs)

    if kind == "zip":
        with zipfile.ZipFile(archive) as z:
            for m in z.infolist():
                if _ok(m.filename):
                    z.extract(m, dest)
    else:
        with tarfile.open(archive, "r:*") as t:
            members = [m for m in t.getmembers() if _ok(m.name)]
            try:
                t.extractall(dest, members=members, filter="data")
            except TypeError:
                t.extractall(dest, members=members)
    if platform.system() != "Windows":
        for root, _d, files in os.walk(dest):
            for f in files:
                if f.startswith("llama-") or f.startswith("lib") or "." not in f:
                    try:
                        os.chmod(os.path.join(root, f), 0o755)
                    except Exception:
                        pass


def ensure_runtime() -> str | None:
    """런타임 실행 파일 경로를 반환. 없으면 내려받는다."""
    binary = runtime_binary()
    if binary:
        return binary
    key = (platform.system(), platform.machine())
    if key not in RUNTIMES:
        _set(state="error", message=f"지원하지 않는 OS: {key[0]} {key[1]}")
        return None
    fname, kind = RUNTIMES[key]
    os.makedirs(RUNTIME_DIR, exist_ok=True)
    archive = os.path.join(RUNTIME_DIR, fname)
    _set(state="downloading", progress=0.0, message="로컬 AI 런타임 내려받는 중")
    if not os.path.exists(archive):
        _download(f"{_GH}/{fname}", archive, "런타임", 0.0, 0.12)
    _set(state="extracting", message="런타임 압축 푸는 중")
    _safe_extract(archive, kind, RUNTIME_DIR)
    try:
        os.remove(archive)
    except Exception:
        pass
    return runtime_binary()


def ensure_model(model_id: str | None = None) -> str | None:
    mid = model_id or STATE["model"]
    if mid not in MODELS:
        mid = DEFAULT_MODEL
    path = model_path(mid)
    if has_model(mid):
        return path
    _set(state="downloading", model=mid, progress=0.12, message=f"{MODELS[mid][0]} 내려받는 중")
    _download(MODELS[mid][2], path, MODELS[mid][0], 0.12, 1.0)
    return path


# ----------------------------------------------------------------- serve --
def _free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def _health(port: int, timeout: float = 1.0) -> bool:
    try:
        req = urllib.request.Request(f"http://127.0.0.1:{port}/health",
                                     headers={"User-Agent": "pixel-agent-office/2.0"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return b'"ok"' in r.read(200)
    except Exception:
        return False


def _threads() -> int:
    """속도 우선: 물리 코어 수(최소 2, 최대 12). 논리 코어를 다 쓰면 오히려 느려진다."""
    n = os.cpu_count() or 4
    phys = n // 2 if n >= 8 else n          # 하이퍼스레딩 환경 보정
    return max(2, min(12, phys))


def _warmup() -> None:
    """모델 그래프를 미리 한 번 돌려 첫 응답 지연을 줄인다."""
    try:
        if _llm is not None:
            _llm.create_chat_completion(messages=[{"role": "user", "content": "hi"}],
                                        max_tokens=1, temperature=0.0)
            return
        if _port:
            payload = {"model": "local", "messages": [{"role": "user", "content": "hi"}],
                       "max_tokens": 1, "temperature": 0.0, "stream": False}
            req = urllib.request.Request(f"http://127.0.0.1:{_port}/v1/chat/completions",
                                         data=json.dumps(payload).encode("utf-8"),
                                         headers={"Content-Type": "application/json"})
            urllib.request.urlopen(req, timeout=60).read()
    except Exception:
        pass


def resolve_model(model_id: str | None = None) -> str:
    """저장된 모델 id 를 현재 카탈로그에 맞춰 정규화한다."""
    for cand in (model_id, STATE.get("model"), DEFAULT_MODEL):
        if cand and cand in MODELS:
            return cand
    return DEFAULT_MODEL


def _boot(model_id: str | None = None):
    global _proc, _port, _llm
    try:
        touch()
        if model_id:
            _set(model=model_id)
        mid = STATE["model"]
        if mid not in MODELS:                 # 예전 모델 이름(qwen2.5 등) → 새 기본값
            mid = DEFAULT_MODEL
            _set(model=mid)
        # 1) llama-cpp-python 이 있으면 프로세스 없이 인프로세스로
        path = ensure_model(mid)
        if not path:
            return
        try:
            from llama_cpp import Llama  # type: ignore

            _set(state="starting", progress=1.0, message="모델 메모리에 올리는 중")
            _llm = Llama(model_path=path, n_ctx=CTX_TOKENS, n_batch=256, n_threads=_threads(),
                         verbose=False)
            _warmup()
            _set(state="ready", progress=1.0, engine="llama-cpp-python",
                 message=f"내장 모델 준비 완료 · {MODELS[mid][0]}")
            _ready.set()
            return
        except Exception:
            _llm = None

        # 2) 앱이 직접 llama-server 프로세스를 띄운다
        binary = ensure_runtime()
        if not binary:
            return
        _set(state="starting", progress=1.0, message="로컬 서버 띄우는 중")
        port = _free_port()
        rdir = os.path.dirname(binary)
        env = os.environ.copy()
        if platform.system() == "Linux":
            env["LD_LIBRARY_PATH"] = rdir + (":" + env.get("LD_LIBRARY_PATH", "")
                                             if env.get("LD_LIBRARY_PATH") else "")
        cmd = [binary, "-m", path, "-c", str(CTX_TOKENS), "-b", "256", "-ub", "128",
               "-fa", "on", "--cache-type-k", "q8_0", "--cache-type-v", "q8_0",
               "-np", "1",
               "-t", str(_threads()),
               "--host", "127.0.0.1", "--port", str(port), "--no-webui"]
        os.makedirs(APP_DIR, exist_ok=True)
        log = open(LOG_PATH, "ab")
        creationflags = 0
        if platform.system() == "Windows":
            creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        _proc = subprocess.Popen(cmd, cwd=rdir, env=env, stdout=log, stderr=log,
                                 stdin=subprocess.DEVNULL, creationflags=creationflags)
        _port = port
        deadline = time.time() + 180
        while time.time() < deadline:
            if _proc.poll() is not None:
                _set(state="error", message=f"로컬 서버가 종료됨 (로그: {LOG_PATH})")
                return
            if _health(port):
                _warmup()
                _set(state="ready", progress=1.0, engine="llama-server",
                     message=f"내장 모델 준비 완료 · {MODELS[mid][0]} (포트 {port})")
                _ready.set()
                return
            time.sleep(0.6)
        _set(state="error", message="로컬 서버 응답 없음 (모델 로딩 시간 초과)")
    except Exception as e:  # pragma: no cover
        _set(state="error", message=f"내장 모델 실패: {type(e).__name__}: {e}")


def start(model_id: str | None = None, block: bool = False) -> None:
    """백그라운드에서 런타임+모델 준비 후 로컬 추론 서버를 띄운다."""
    global _boot_thread, _idle_thread
    touch()
    if not model_id:
        try:
            import settings as _st
            model_id = _st.load().get("model") or DEFAULT_MODEL
        except Exception:
            model_id = DEFAULT_MODEL
    model_id = resolve_model(model_id)
    if _idle_thread is None or not _idle_thread.is_alive():
        _idle_thread = threading.Thread(target=_idle_watch, daemon=True, name="local-llm-idle")
        _idle_thread.start()
    if is_ready():
        return
    if _boot_thread and _boot_thread.is_alive():
        return
    _ready.clear()
    _boot_thread = threading.Thread(target=_boot, args=(model_id,), daemon=True,
                                    name="local-llm-boot")
    _boot_thread.start()
    if block:
        _boot_thread.join(timeout=300)


def autostart() -> bool:
    """이미 내려받은 모델이 있으면 앱 시작 시 조용히 띄운다."""
    if is_ready() or is_busy():
        return False
    if has_model():
        start()
        return True
    _set(state="idle", message="내장 모델을 아직 내려받지 않았습니다")
    return False


def stop():
    global _proc, _port, _llm
    _ready.clear()
    if _proc and _proc.poll() is None:
        try:
            _proc.terminate()
            _proc.wait(timeout=5)
        except Exception:
            try:
                _proc.kill()
            except Exception:
                pass
    _proc = None
    _port = None
    _llm = None
    _set(state="idle", message="내장 모델 중지됨")


# ------------------------------------------------------------------ chat --
def wait_ready(seconds: float = 0.0) -> bool:
    if is_ready():
        return True
    if seconds <= 0:
        return False
    return _ready.wait(seconds)


def _no_think(messages: list[dict]) -> list[dict]:
    """Qwen3 사고 모드 끄기: 시스템 메시지에 /no_think 를 붙인다."""
    out = []
    for m in messages:
        if m.get("role") == "system":
            out.append({"role": "system", "content": (m.get("content") or "") + " /no_think"})
        else:
            out.append(m)
    if not any(m.get("role") == "system" for m in out):
        out.insert(0, {"role": "system", "content": "/no_think"})
    return out


CTX_TOKENS = 2048          # 32K 모델을 2K 창으로만 사용 (KV 캐시 = 램 대부분)
PROMPT_CHARS = 2400        # 한국어 ≈ 2자/토큰 → 약 1200토큰 (출력 180토큰 여유)


def fit_messages(messages: list[dict], budget: int = PROMPT_CHARS) -> list[dict]:
    """컨텍스트를 넘지 않도록 system + 최근 대화만 남긴다."""
    sys_parts = [str(m.get("content") or "") for m in messages if m.get("role") == "system"]
    sys_text = " ".join(" ".join(sys_parts).split())[:520]
    rest = [m for m in messages if m.get("role") != "system"]
    room = budget - len(sys_text)
    out: list[dict] = []
    for i in range(len(rest) - 1, -1, -1):
        m = rest[i]
        content = " ".join(str(m.get("content") or "").split())
        if not content:
            continue
        cap = 600 if i == len(rest) - 1 else 200
        if len(content) > cap:
            content = content[:cap] + "…"
        if len(content) > room:
            if out:
                break
            content = content[:max(80, room)]
        room -= len(content)
        role = "assistant" if m.get("role") == "assistant" else "user"
        out.insert(0, {"role": role, "content": content})
        if room <= 0:
            break
    return [{"role": "system", "content": sys_text}] + out


IDLE_UNLOAD_SEC = 300      # 5분 동안 대화가 없으면 모델을 메모리에서 내린다


def touch() -> None:
    """마지막 사용 시각 갱신 (자동 언로드 타이머용)."""
    global _last_use
    _last_use = time.time()


def _idle_watch() -> None:
    """유휴 상태가 길면 모델을 내려 램을 돌려준다. 다음 대화 때 2초 만에 다시 올라온다."""
    while True:
        time.sleep(20)
        try:
            if not is_ready():
                continue
            if time.time() - _last_use < IDLE_UNLOAD_SEC:
                continue
            _set(state="idle", progress=0.0, message="램 절약을 위해 모델을 내렸습니다 (다음 대화 때 자동 재시작)")
            stop()
        except Exception:
            pass


def chat(messages: list[dict], max_tokens: int = 120, temperature: float = 0.8,
         wait: float = 0.0) -> str | None:
    """내장 모델로 답변 생성. 준비 전이면 (필요 시 기다렸다가) None."""
    messages = fit_messages(messages)
    touch()
    mid = (STATE.get("model") or DEFAULT_MODEL)
    if mid.startswith("qwen3"):
        messages = _no_think(messages)
    if not is_ready():
        if has_model():
            start()
        if not wait_ready(wait):
            return None
    if _llm is not None:
        try:
            out = _llm.create_chat_completion(
                messages=messages, max_tokens=max_tokens, temperature=temperature)
            return (out["choices"][0]["message"]["content"] or "").strip() or None
        except Exception:
            return None
    if not _port:
        return None
    payload = {"model": "local", "messages": messages, "temperature": temperature,
               "max_tokens": max_tokens, "stream": False}
    req = urllib.request.Request(
        f"http://127.0.0.1:{_port}/v1/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json",
                 "User-Agent": "pixel-agent-office/2.0"})
    try:
        with urllib.request.urlopen(req, timeout=180) as r:
            obj = json.loads(r.read().decode("utf-8", "replace"))
        return (obj["choices"][0]["message"]["content"] or "").strip() or None
    except Exception:
        return None


def source_label() -> str:
    st = status()
    mid = st.get("model", DEFAULT_MODEL)
    name = MODELS.get(mid, (mid,))[0]
    return f"내장 {name}"


def cleanup_hint() -> str:
    return APP_DIR


atexit.register(stop)
