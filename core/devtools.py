"""devtools — 목업 없는 실제 개발 도구(파이썬/웹/데스크톱 공통).

안드로이드 앱의 DevTools.java 와 같은 이름·같은 동작을 쓴다.
 · 파일 입출력은 파이썬이 직접 읽고 쓴다(따옴표·줄바꿈이 깨지지 않고, 권한 오류를 그대로 알려 준다)
 · 터미널·git·python·pip 은 실제 프로세스로 실행한다
상대 경로는 모두 project/ 폴더 기준이라 결과물 폴더에 바로 보인다.
"""
from __future__ import annotations

import os
import shlex
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROJECT = ROOT / "project"
TIMEOUT = 60

# name, desc, [(arg, desc)], cmd(표시용)
SPEC = [
    ("term_run", "터미널 명령을 실제로 실행합니다(python·pip·git 사용 가능).", [("cmd", "실행할 명령"), ("cwd", "작업 폴더(비우면 project)")], ""),
    ("write_file", "파일을 만들거나 통째로 덮어씁니다. 상대 경로는 project 폴더 기준. 코드는 반드시 이 도구로 저장하세요.", [("path", "파일 경로"), ("content", "파일 전체 내용")], ""),
    ("append_file", "파일 끝에 내용을 덧붙입니다.", [("path", "파일 경로"), ("content", "덧붙일 내용")], ""),
    ("read_file", "파일 내용을 읽습니다(최대 8000자).", [("path", "파일 경로")], ""),
    ("list_dir", "폴더 안의 파일·폴더 목록을 보여 줍니다.", [("path", "폴더 경로")], ""),
    ("make_dir", "폴더를 만듭니다(중간 폴더 포함).", [("path", "폴더 경로")], ""),
    ("delete_path", "파일 또는 폴더를 삭제합니다.", [("path", "삭제할 경로")], ""),
    ("py_install", "파이썬과 pip 상태를 확인합니다(없으면 설치 안내).", [], "command -v python3 || command -v python; python3 --version; pip --version"),
    ("py_run", "파이썬 코드를 실제로 실행하고 출력을 돌려줍니다.", [("code", "실행할 파이썬 코드")], ""),
    ("py_file", "project 안의 파이썬 파일을 실행합니다.", [("path", "파이썬 파일 경로"), ("args", "인자(선택)")], ""),
    ("pip_install", "pip로 파이썬 패키지를 설치합니다.", [("package", "패키지 이름")], ""),
    ("pip_list", "설치된 pip 패키지 목록을 봅니다.", [], "pip list"),
    ("git_init", "폴더에 git 저장소를 만듭니다.", [("path", "폴더")], ""),
    ("git_state", "git 상태와 최근 커밋을 봅니다.", [("path", "저장소 폴더")], ""),
    ("git_save", "변경을 모두 스테이징하고 커밋합니다.", [("path", "저장소 폴더"), ("message", "커밋 메시지")], ""),
    ("git_clone", "원격 저장소를 복제합니다.", [("url", "저장소 주소"), ("dest", "폴더 이름(선택)")], ""),
    ("git_pull", "원격 변경을 가져옵니다.", [("path", "저장소 폴더")], ""),
    ("git_diff", "변경 내용을 diff로 봅니다.", [("path", "저장소 폴더")], ""),
    ("env_check", "실행 환경(python·pip·git·저장 위치)을 점검합니다.", [], ""),
]

NAMES = [s[0] for s in SPEC]


def catalog() -> list[dict]:
    return [{"name": n, "desc": d, "cmd": c or "(실제 실행)", "args": [[a, "", ad] for a, ad in args]}
            for n, d, args, c in SPEC]


def schema() -> list[dict]:
    out = []
    for n, d, args, _c in SPEC:
        props = {a: {"type": "string", "description": ad} for a, ad in args}
        req = [a for a, ad in args if "선택" not in ad and "비우면" not in ad]
        out.append({"type": "function", "function": {
            "name": n, "description": d,
            "parameters": {"type": "object", "properties": props, "required": req}}})
    return out


def _blank(v) -> bool:
    if v is None:
        return True
    s = str(v).strip()
    return s in ("", "값", "예", "선택", "없음", "null", "-", "예시")


def _path(p: str) -> Path | None:
    """project 기준 경로. 상대 경로가 project 밖으로 나가면 None."""
    if _blank(p):
        return PROJECT
    raw = str(p).strip()
    f = Path(raw) if raw.startswith("/") else (PROJECT / raw)
    try:
        if not raw.startswith("/"):
            base = PROJECT.resolve()
            got = f.resolve()
            if not (got == base or base in got.parents):
                return None
    except Exception:
        return None
    return f


def _run(cmd: str, cwd: Path | None = None) -> dict:
    work = str(cwd) if cwd and Path(cwd).is_dir() else str(PROJECT)
    PROJECT.mkdir(parents=True, exist_ok=True)
    try:
        p = subprocess.run(cmd, shell=True, cwd=work, capture_output=True, text=True, timeout=TIMEOUT,
                           env={**os.environ, "PYTHONIOENCODING": "utf-8", "GIT_PAGER": "cat"})
        out = (p.stdout or "") + (p.stderr or "")
        return {"ok": p.returncode == 0, "code": p.returncode, "out": out[-6000:]}
    except subprocess.TimeoutExpired:
        return {"ok": False, "code": -1, "out": "", "error": "%d초 안에 끝나지 않았습니다" % TIMEOUT}
    except Exception as exc:
        return {"ok": False, "code": -1, "out": "", "error": "%s: %s" % (type(exc).__name__, exc)}


def _text(cmd: str, r: dict) -> str:
    if r.get("error"):
        return "실행하지 못했습니다: %s" % r["error"]
    body = r["out"] if r["out"].strip() else "(출력 없음)"
    return "명령: %s\n종료 코드: %d\n출력:\n%s" % (cmd, r["code"], body)


def run(name: str, args: dict | None) -> str:
    """도구를 실행하고 모델에게 돌려줄 텍스트를 만든다."""
    args = args or {}
    g = lambda k: "" if _blank(args.get(k)) else str(args.get(k))
    PROJECT.mkdir(parents=True, exist_ok=True)

    if name in ("write_file", "append_file"):
        f = _path(g("path"))
        if f is None:
            return "저장하지 못했습니다: project 폴더 밖으로 나가는 경로는 쓸 수 없습니다."
        try:
            f.parent.mkdir(parents=True, exist_ok=True)
            with open(f, "a" if name == "append_file" else "w", encoding="utf-8") as fp:
                fp.write(args.get("content") or "")
            return "%s: %s (%d바이트)" % ("덧붙였습니다" if name == "append_file" else "저장했습니다",
                                        f, f.stat().st_size)
        except Exception as exc:
            return "저장하지 못했습니다: %s (%s)" % (exc, f)

    if name == "read_file":
        f = _path(g("path"))
        if f is None:
            return "읽지 못했습니다: project 폴더 밖 경로입니다."
        if not f.is_file():
            return "읽지 못했습니다: 파일이 없습니다(%s)." % f
        t = f.read_text(encoding="utf-8", errors="replace")
        if len(t) > 8000:
            t = t[:8000] + "\n…(이후 생략)"
        return "%s (%d바이트)\n%s" % (f, f.stat().st_size, t)

    if name == "list_dir":
        d = _path(g("path"))
        if d is None:
            return "목록을 볼 수 없습니다: project 폴더 밖 경로입니다."
        if not d.is_dir():
            return "폴더가 아닙니다: %s" % d
        kids = sorted(d.iterdir())
        if not kids:
            return "%s — 비어 있습니다." % d
        return str(d) + "\n" + "\n".join(
            ("[폴더] " if k.is_dir() else "[파일] ") + k.name + ("" if k.is_dir() else "  (%d바이트)" % k.stat().st_size)
            for k in kids[:200])

    if name == "make_dir":
        d = _path(g("path"))
        if d is None:
            return "폴더를 만들 수 없습니다: project 폴더 밖 경로입니다."
        d.mkdir(parents=True, exist_ok=True)
        return "폴더 준비됨: %s" % d

    if name == "delete_path":
        d = _path(g("path"))
        if d is None:
            return "삭제하지 않았습니다: project 폴더 밖 경로입니다."
        if d.resolve() == PROJECT.resolve():
            return "삭제하지 않았습니다: project 폴더 자체는 지울 수 없습니다."
        if not d.exists():
            return "이미 없습니다: %s" % d
        if d.is_dir():
            shutil.rmtree(d)
        else:
            d.unlink()
        return "삭제했습니다: %s" % d

    if name == "env_check":
        lines = ["저장 위치: %s" % PROJECT,
                 "python: %s" % (shutil.which("python3") or shutil.which("python") or "없음"),
                 "pip: %s" % (shutil.which("pip3") or shutil.which("pip") or "없음"),
                 "git: %s" % (shutil.which("git") or "없음")]
        r = _run("python3 --version 2>&1; git --version 2>&1")
        lines.append(r["out"].strip())
        return "\n".join(lines)

    if name == "term_run":
        cmd = g("cmd")
        if not cmd:
            return "실행하지 않았습니다: cmd(명령)가 비어 있습니다."
        cwd = _path(g("cwd")) if g("cwd") else None
        return _text(cmd, _run(cmd, cwd))

    if name == "py_run":
        code = args.get("code") or ""
        if not str(code).strip():
            return "실행하지 않았습니다: code(파이썬 코드)가 비어 있습니다."
        tmp = PROJECT / (".run_%d.py" % os.getpid())
        tmp.write_text(str(code), encoding="utf-8")
        try:
            py = shutil.which("python3") or shutil.which("python") or "python3"
            return _text("%s %s" % (py, tmp.name), _run("%s %s" % (shlex.quote(py), shlex.quote(tmp.name))))
        finally:
            tmp.unlink(missing_ok=True)

    if name == "py_file":
        f = _path(g("path"))
        if f is None or not f.is_file():
            return "실행하지 않았습니다: 파이썬 파일이 없습니다."
        py = shutil.which("python3") or shutil.which("python") or "python3"
        cmd = "%s %s %s" % (shlex.quote(py), shlex.quote(str(f)), g("args"))
        return _text(cmd, _run(cmd, f.parent))

    if name == "pip_install":
        pk = g("package")
        if not pk:
            return "설치하지 않았습니다: package 가 비어 있습니다."
        import re
        if not re.fullmatch(r"[A-Za-z0-9_.,=<>!~\[\]\- ]+", pk):
            return "설치하지 않았습니다: 패키지 이름에 허용되지 않는 문자가 있습니다."
        pip = shutil.which("pip3") or shutil.which("pip") or "pip"
        cmd = "%s install %s" % (shlex.quote(pip), pk)
        return _text(cmd, _run(cmd))

    if name == "pip_list":
        pip = shutil.which("pip3") or shutil.which("pip") or "pip"
        return _text("%s list" % pip, _run("%s list" % shlex.quote(pip)))

    if name == "git_clone":
        url = g("url")
        if not url:
            return "복제하지 않았습니다: url 이 비어 있습니다."
        dest = g("dest")
        cmd = "git clone %s %s" % (shlex.quote(url), shlex.quote(dest) if dest else "")
        return _text(cmd.strip(), _run(cmd))

    # 나머지 git 명령
    repo = _path(g("path"))
    if repo is None:
        return "실행하지 않았습니다: project 폴더 밖 경로입니다."
    q = shlex.quote(str(repo))
    if name == "git_init":
        repo.mkdir(parents=True, exist_ok=True)
        cmd = "cd %s && git init && git status --short | head -20" % q
    elif name == "git_state":
        cmd = "cd %s && git status --short --branch && echo --- && git log --oneline -n 8" % q
    elif name == "git_save":
        msg = g("message") or "업무 결과물 저장"
        cmd = ("cd %s && git add -A && git -c user.name='Pixel Agent' -c user.email='agent@pixel.local' "
               "commit -m %s && git log --oneline -n 3") % (q, shlex.quote(msg))
    elif name == "git_pull":
        cmd = "cd %s && git pull --ff-only" % q
    elif name == "git_diff":
        cmd = "cd %s && git diff --stat && git diff | head -150" % q
    else:
        return "알 수 없는 도구입니다: %s" % name
    return _text(cmd, _run(cmd))
