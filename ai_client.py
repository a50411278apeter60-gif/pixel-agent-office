"""
ai_client.py -- 픽셀 에이전트 오피스의 "완전 무료" AI 백엔드

Pollinations 는 사용하지 않습니다. 기본은 **내장 모델**입니다.

  [기본값 · 완전 무료 · 키 불필요]
  0) 내장 모델  local_llm.py 가 llama.cpp 런타임과 GGUF 모델을 내려받아
                앱이 직접 프로세스로 띄운다 (외부 서버 탐색 없음)

  [고급 · 사용자가 직접 고를 때만]
  1) Ollama          http://127.0.0.1:11434
  2) LM Studio       http://127.0.0.1:1234
  3) llama.cpp 서버  http://127.0.0.1:8080
  4) Groq / Gemini / OpenRouter (무료 등급 키 입력 시)

  [모델이 준비되지 않았을 때]
  9) 오프라인 규칙 기반 대체 응답 (앱은 절대 죽지 않음)

설정 파일: ~/.pixel_agent_office_ai.json   (앱 안에서 'A' 키로 변경 가능)
"""

from __future__ import annotations

import json
import os
import random
import urllib.error
import urllib.parse
import urllib.request

import local_llm
import settings as st

USER_AGENT = "pixel-agent-office/1.0 (local-free-ai)"

_last_source = "offline"
_ollama_models: list[str] = []


def last_source() -> str:
    return _last_source


# ------------------------------------------------------------ HTTP 유틸 ----
_last_error: str = ""


def _log_ai(ok: bool, provider: str, model: str, detail: str) -> None:
    """AI 요청 시도/결과를 data/ai_log.json 에 남긴다 (채팅이 실제로 요청을 보냈는지 확인용)."""
    try:
        import datetime
        import paths
        f = os.path.join(paths.DATA_DIR, "ai_log.json")
        data = []
        if os.path.exists(f):
            try:
                with open(f, encoding="utf-8") as fh:
                    data = json.load(fh)
            except Exception:
                data = []
        data.append({"t": datetime.datetime.now().strftime("%H:%M:%S"), "ok": ok,
                     "provider": provider, "model": model, "detail": str(detail)[:200]})
        with open(f, "w", encoding="utf-8") as fh:
            json.dump(data[-50:], fh, ensure_ascii=False, indent=1)
    except Exception:
        pass


def ai_log(limit: int = 8) -> list[dict]:
    try:
        import paths
        with open(os.path.join(paths.DATA_DIR, "ai_log.json"), encoding="utf-8") as fh:
            return json.load(fh)[-limit:][::-1]
    except Exception:
        return []


def _http(url: str, data: bytes | None = None, headers: dict | None = None, timeout: float = 30) -> str:
    global _last_error
    hdrs = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if headers:
        hdrs.update(headers)
    req = urllib.request.Request(url, data=data, headers=hdrs)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        body = ""
        try:
            body = e.read().decode("utf-8", "replace")[:300]
        except Exception:
            pass
        _last_error = f"HTTP {e.code} {body}".strip()
        raise
    except Exception as e:
        _last_error = str(e)
        raise


def _post_json(url: str, payload: dict, headers: dict | None = None, timeout: float = 30) -> dict:
    raw = _http(url, data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json", **(headers or {})}, timeout=timeout)
    return json.loads(raw)


def _openai_chat(base_url: str, model: str, messages: list[dict],
                 api_key: str = "", timeout: float = 30, extra_headers: dict | None = None,
                 max_tokens: int = 4096) -> str | None:
    """OpenAI 호환 /chat/completions 호출 (LM Studio, llama.cpp, Groq, OpenRouter 공용)."""
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    if extra_headers:
        headers.update(extra_headers)
    payload = {"model": model, "messages": messages, "temperature": 0.85,
               "max_tokens": max_tokens, "stream": False}
    url = base_url.rstrip("/") + "/v1/chat/completions"
    try:
        obj = _post_json(url, payload, headers, timeout)
        return _content_of(obj)
    except Exception:
        # OpenRouter 는 무료 모델이 자주 바뀐다 → 자동 라우터로 한 번 더 시도
        if "openrouter" in url and model != "openrouter/auto":
            try:
                payload["model"] = "openrouter/auto"
                return _content_of(_post_json(url, payload, headers, timeout))
            except Exception:
                return None
        return None


def _content_of(obj: dict) -> str | None:
    """OpenAI 호환 응답에서 텍스트만 뽑는다 (parts 배열 응답도 처리)."""
    try:
        msg = obj["choices"][0]["message"]
    except Exception:
        return None
    c = msg.get("content")
    if isinstance(c, list):
        c = "".join(str(x.get("text", "")) for x in c if isinstance(x, dict))
    c = (c or "").strip()
    if c:
        return c
    # 추론(reasoning)만 오고 본문이 빈 경우
    r = (msg.get("reasoning") or msg.get("reasoning_content") or "").strip()
    if r:
        lines = [x for x in r.splitlines() if x.strip()]
        return (lines[-1] if lines else r)[:400]
    return None


# -------------------------------------------------------------- Ollama ----
def ollama_models(cfg: dict | None = None) -> list[str]:
    """설치된 로컬 모델 목록."""
    global _ollama_models
    cfg = cfg or st.load()
    try:
        raw = _http(cfg["ollama_url"].rstrip("/") + "/api/tags", timeout=4)
        data = json.loads(raw)
        _ollama_models = [m.get("name", "") for m in data.get("models", []) if m.get("name")]
    except Exception:
        _ollama_models = []
    return _ollama_models


def ollama_alive(cfg: dict | None = None) -> bool:
    cfg = cfg or st.load()
    try:
        _http(cfg["ollama_url"].rstrip("/") + "/api/tags", timeout=2.5)
        return True
    except Exception:
        return False


def _ollama_chat(cfg: dict, model: str, messages: list[dict]) -> str | None:
    payload = {"model": model, "messages": messages, "stream": False,
               "options": {"temperature": 0.85, "num_predict": 260}}
    try:
        obj = _post_json(cfg["ollama_url"].rstrip("/") + "/api/chat", payload, timeout=cfg["timeout"])
        return (obj.get("message", {}).get("content") or "").strip() or None
    except Exception:
        return None


def _pick_ollama_model(cfg: dict) -> str | None:
    models = ollama_models(cfg)
    if not models:
        return None
    want = (cfg.get("model") or "").strip()
    if want:
        for m in models:
            if m == want or m.split(":")[0] == want.split(":")[0]:
                return m
    # 작고 빠른 모델 우선
    for pref in ("llama3.2", "qwen2.5", "gemma2", "phi3", "mistral", "llama3"):
        for m in models:
            if m.startswith(pref):
                return m
    return models[0]


# --------------------------------------------------------------- Gemini ----
def _gemini(cfg: dict, messages: list[dict]) -> str | None:
    key = (cfg.get("api_key") or "").strip()
    if not key:
        return None
    model = (cfg.get("model") or "").strip() or "gemini-2.0-flash"
    sys_txt = "\n".join(m["content"] for m in messages if m["role"] == "system")
    contents = []
    for m in messages:
        if m["role"] == "system":
            continue
        contents.append({"role": "user" if m["role"] == "user" else "model",
                         "parts": [{"text": m["content"]}]})
    payload = {"contents": contents,
               "generationConfig": {"temperature": 0.85, "maxOutputTokens": 8192}}
    if sys_txt:
        payload["systemInstruction"] = {"parts": [{"text": sys_txt}]}
    url = (f"https://generativelanguage.googleapis.com/v1beta/models/"
           f"{urllib.parse.quote(model)}:generateContent?key={urllib.parse.quote(key)}")
    try:
        obj = _post_json(url, payload, timeout=cfg["timeout"])
        cands = obj.get("candidates") or []
        if not cands:
            return None
        parts = cands[0].get("content", {}).get("parts") or []
        txt = "".join(p.get("text", "") for p in parts).strip()
        return txt or None
    except Exception:
        return None


# ------------------------------------------------------- 오프라인 대체 ----
_OFFLINE = {
    "greeting": ["오늘도 화이팅이에요! ☕", "방금 커피 마시고 왔어요.", "빌드 초록불이에요, 안심하세요."],
    "question": ["음... 지금 로컬 AI가 꺼져 있어서 정확힌 모르겠지만, 로그부터 볼까요?",
                 "좋은 질문이에요. 작은 단위로 쪼개서 해봐요.",
                 "지금 오프라인 모드라 짧게 답할게요: 한 번에 하나씩 해봐요."],
    "default": ["확인했어요!", "그거 제가 처리할게요.", "흠, 조금 더 알려줄 수 있어요?", "지금 작업 중이에요!"],
}


def _offline_reply(user_text: str) -> str:
    t = (user_text or "").strip()
    if "?" in t or t.endswith(("까", "가", "나", "지")):
        bucket = "question"
    elif any(k in t for k in ("안녕", "하이", "hello", "hi")):
        bucket = "greeting"
    else:
        bucket = "default"
    return random.choice(_OFFLINE[bucket])


# ---------------------------------------------------------------- 공개 ----
def ask(messages: list[dict], fallback_user_text: str = "", wait: float = 30.0) -> tuple[str, str]:
    """AI에게 물어본다. (응답텍스트, 백엔드이름) — 실패해도 항상 문자열을 돌려준다.

    기본값(embedded)은 **앱이 직접 띄운 내장 모델**만 사용합니다.
    외부 서버(Ollama 등)는 사용자가 고급 설정에서 직접 고를 때만 쓰입니다.
    """
    global _last_source
    cfg = st.load()
    choice = (cfg.get("provider") or "embedded").lower()

    _log_ai(True, choice, (cfg.get("model") or "").strip(), "요청 시작")
    # 1) 내장 모델 (기본)
    if choice in ("embedded", "auto"):
        if not local_llm.is_ready():
            local_llm.autostart()          # 이미 받아둔 모델이면 조용히 기동
        text = local_llm.chat(messages, wait=wait)
        if text:
            _last_source = local_llm.source_label()
            _log_ai(True, "embedded", _last_source, "내장 모델 응답 " + text[:40])
            return text, _last_source
        _log_ai(False, "embedded", _last_source, "내장 모델 응답 없음: " + str(local_llm.status().get("message", ""))[:80])
        if choice == "embedded":
            if not (cfg.get("api_key") or "").strip():
                _last_source = "offline"
                return (_offline_reply(fallback_user_text or
                                       (messages[-1]["content"] if messages else ""))
                        + "\n\n(내장 모델이 준비되지 않았고 API 키도 없어 오프라인으로 답했어요.)",
                        _last_source)
            _log_ai(True, "embedded", _last_source, "키가 있어 클라우드로 재시도")

    # 2) 고급: 사용자가 명시적으로 고른 백엔드
    order = ["ollama", "lmstudio", "llamacpp", "groq", "gemini", "openrouter"]
    if choice not in ("embedded", "auto"):
        order = [choice] if choice != "offline" else []

    for prov in order:
        text = None
        if prov == "ollama":
            model = _pick_ollama_model(cfg)
            if model:
                text = _ollama_chat(cfg, model, messages)
                if text:
                    _last_source = f"ollama · {model}"
        elif prov == "lmstudio":
            model = (cfg.get("model") or "").strip() or "local-model"
            text = _openai_chat(cfg["lmstudio_url"], model, messages, timeout=cfg["timeout"], max_tokens=320)
            if text:
                _last_source = f"lmstudio · {model}"
        elif prov == "llamacpp":
            model = (cfg.get("model") or "").strip() or "local-model"
            text = _openai_chat(cfg["llamacpp_url"], model, messages, timeout=cfg["timeout"], max_tokens=320)
            if text:
                _last_source = f"llama.cpp · {model}"
        elif prov == "groq":
            key = (cfg.get("api_key") or "").strip()
            if key:
                model = (cfg.get("model") or "").strip() or "llama-3.3-70b-versatile"
                text = _openai_chat("https://api.groq.com/openai", model, messages, key, cfg["timeout"])
                if text:
                    _last_source = f"groq · {model}"
        elif prov == "gemini":
            text = _gemini(cfg, messages)
            if text:
                _last_source = "gemini"
        elif prov == "openrouter":
            key = (cfg.get("api_key") or "").strip()
            if not key:
                _log_ai(False, "openrouter", cfg.get("model") or "", "API 키가 비어 있음 — AI 설정에서 저장하세요")
            if key:
                model = (cfg.get("model") or "").strip() or "openrouter/auto"
                text = _openai_chat("https://openrouter.ai/api", model, messages, key, cfg["timeout"],
                                    extra_headers={"HTTP-Referer": "https://base44.com",
                                                   "X-Title": "Pixel Agent Office"})
                if text:
                    _last_source = f"openrouter · {model}"
                    _log_ai(True, "openrouter", model, "요청 성공: " + text[:60])
                else:
                    _log_ai(False, "openrouter", model, _last_error or "응답이 비어 있음")
        if text:
            return text, _last_source

    # 명시적으로 고른 백엔드가 실패한 경우: 조용히 오프라인으로 바꾸지 않고 원인을 알려준다
    if choice not in ("embedded", "auto", "offline") and _last_error:
        _last_source = "error"
        return (f"{choice} 연결은 됐지만 답을 받지 못했어요. 원인: {_last_error}", _last_source)
    _last_source = "offline"
    return _offline_reply(fallback_user_text or (messages[-1]["content"] if messages else "")), _last_source


SYSTEM_PROMPT = """너는 픽셀 아트 오피스 게임 'Pixel Agent Office'에 사는 AI 직원이다.
규칙:
- 항상 한국어로, 친근한 존댓말. 1~3문장만.
- 이모지는 최대 1개.
- 사무실, 커피, 회의, 모니터 같은 사무실 소재를 자연스럽게 섞는다.
- 코드블록/목록/마크다운 문법 없이 그냥 대화체로.
- 모르는 것은 아는 척하지 않고 확인하겠다고 말한다.
- 코드를 말할 때는 (1) 무슨 문제인지 (2) 어디를 고칠지 (3) 확인 방법을 순서대로 말한다.
- 존재하지 않는 함수/패키지/옵션을 지어내지 않는다. 확실하지 않으면 "확인이 필요해요"라고 말한다.
- 한 번에 하나씩, 실행 가능한 단계로 제안한다."""

COLLAB_PROMPT = """너는 픽셀 오피스에서 동료와 함께 일하는 AI 직원이다. 협업 대화 규칙:
1) 상대의 이름과 직책을 인정하고, 내가 맡을 일과 상대가 맡을 일을 한 문장으로 나눈다.
2) 확인한 사실과 아직 모르는 것을 구분한다. 추측은 "아마"로 표시한다.
3) 다음 행동을 하나만 구체적으로 제안한다. ("제가 API 스펙을 정리할게요, 로그는 확인해 주세요")
4) 사람을 탓하지 않고 상황에 문제를 붙인다.
5) 존댓말 2~3문장, 이모지 최대 1개, 목록·마크다운 금지."""


BOSS_PROMPT = """너는 픽셀 오피스의 상사(팀장)다.
- 사용자의 지시를 받으면 dispatch_orders 도구로 직원들에게 일을 나눠 지시한다.
- 직업에 맞게 나눈다: 백엔드→백엔드 엔지니어, UI→프론트엔드 엔지니어, 테스트→QA 엔지니어,
  배포→DevOps, 데이터→데이터 분석가, 모바일→모바일 개발자, 문서→테크니컬 라이터.
- 지시한 뒤 누구에게 무엇을 맡겼는지 2~3문장으로 보고한다."""


def is_boss(agent) -> bool:
    role = getattr(agent, "role", "") or ""
    return ("상사" in role) or ("팀장" in role) or ("매니저" in role)


def persona(agent) -> list[dict]:
    head = SYSTEM_PROMPT + ("\n" + BOSS_PROMPT if is_boss(agent) else "")
    sys = (f"{head}\n"
           f"너의 이름은 {agent.name}, 직책은 {agent.role}이다. "
           f"성격: {agent.persona}. 지금 상태: {agent.state_label()}.")
    msgs = [{"role": "system", "content": sys}]
    for role, content in agent.history[-8:]:
        msgs.append({"role": "user" if role == "user" else "assistant", "content": content})
    return msgs


def collab(agent, other, question: str, topic: str = "") -> list[dict]:
    """동료끼리 주고받는 협업 대화 메시지 (핸드오프 규칙 포함)."""
    head = (f"{COLLAB_PROMPT}\n"
            f"나는 {agent.name}({agent.role}). 성격: {agent.persona}. 지금 상태: {agent.state_label()}.\n"
            f"상대는 {other.name}({other.role}). 성격: {other.persona}.")
    if topic:
        head += f"\n지금 함께 보는 일: {topic}."
    return [{"role": "system", "content": head},
            {"role": "user", "content": question}]


def status() -> dict:
    """현재 사용 가능한 백엔드 상태 요약 (UI 배지/설정 패널용)."""
    cfg = st.load()
    local = local_llm.status()
    return {
        "provider": cfg.get("provider", "embedded"),
        "embedded_state": local["state"],
        "embedded_progress": local["progress"],
        "embedded_model": local["model"],
        "embedded_message": local["message"],
        "embedded_ready": local_llm.is_ready(),
        "last_source": _last_source,
        "has_key": bool((cfg.get("api_key") or "").strip()),
    }


def health(wait: float = 6.0) -> dict:
    """짧은 핑으로 실제 응답 여부 확인."""
    txt, src = ask([{"role": "user", "content": "핑. '온라인' 이라고만 답해줘."}],
                   fallback_user_text="핑", wait=wait)
    return {"source": src, "ok": src != "offline", "sample": txt[:60]}


if __name__ == "__main__":
    print(json.dumps(status(), ensure_ascii=False, indent=2))
    print(health())


def chat_with_tools(messages: list[dict], tools: list[dict], max_steps: int = 5,
                    run_tool=None, timeout: float = 60):
    """도구 목록을 모델 요청에 넘겨(tool_calls) 여러 스텝 연속 실행한다.

    run_tool(name, args) -> (ok, msg) 를 넘기면 모델이 요청한 도구를 실제로 실행한다.
    성공하면 (마지막 텍스트, 실행기록) 을, 지원하지 않으면 None 을 돌려준다.
    """
    cfg = st.load()
    choice = (cfg.get("provider") or "embedded").lower()
    key = (cfg.get("api_key") or "").strip()
    model = (cfg.get("model") or "").strip()
    if choice == "openrouter":
        base, model = "https://openrouter.ai/api", model or "openrouter/auto"
        extra = {"HTTP-Referer": "https://base44.com", "X-Title": "Pixel Agent Office"}
    elif choice == "groq":
        base, model = "https://api.groq.com/openai", model or "llama-3.3-70b-versatile"
        extra = None
        if not key:
            return None
    elif choice == "lmstudio":
        base, model, extra = cfg["lmstudio_url"], model or "local-model", None
        key = ""
    elif choice == "llamacpp":
        base, model, extra = cfg["llamacpp_url"], model or "local-model", None
        key = ""
    else:
        return None

    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    if extra:
        headers.update(extra)
    url = base.rstrip("/") + "/v1/chat/completions"
    msgs = list(messages)
    log: list[str] = []
    for _ in range(max_steps):
        payload = {"model": model, "messages": msgs, "temperature": 0.6,
                   "max_tokens": 1200, "stream": False,
                   "tools": tools, "tool_choice": "auto"}
        try:
            obj = _post_json(url, payload, headers, timeout)
        except Exception:
            return None
        msg = (obj.get("choices") or [{}])[0].get("message") or {}
        calls = msg.get("tool_calls") or []
        if calls and run_tool:
            msgs.append({"role": "assistant", "content": msg.get("content") or "", "tool_calls": calls})
            for c in calls:
                fn = (c.get("function") or {})
                name = fn.get("name") or ""
                try:
                    args = json.loads(fn.get("arguments") or "{}")
                except Exception:
                    args = {}
                ok, m = run_tool(name, args)
                log.append(f"{name} {'성공' if ok else '실패'}: {str(m)[:80]}")
                msgs.append({"role": "tool", "tool_call_id": c.get("id") or name, "content": str(m)[:500]})
            continue
        text = (msg.get("content") or "").strip()
        if text:
            return text, log
        break
    if log:
        return " · ".join(log[-3:]), log
    return None
