"""AI 모델 연동 설정 — OpenAI 호환(base_url + api key + 모델명).

어떤 서비스든 OpenAI 호환 엔드포인트면 그대로 붙는다.
  OpenRouter  https://openrouter.ai/api/v1
  OpenAI      https://api.openai.com/v1
  Groq        https://api.groq.com/openai/v1
  Together    https://api.together.xyz/v1
  Ollama      http://127.0.0.1:11434/v1     (무료 로컬)
  LM Studio   http://127.0.0.1:1234/v1      (무료 로컬)
  Gemini      https://generativelanguage.googleapis.com/v1beta/openai
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import aiohttp

import os as _os

# exe(frozen)·앱 모두 사용자 데이터 폴더(PAO_DATA)를 따른다
DATA = Path(_os.environ.get("PAO_DATA") or (Path(__file__).resolve().parent.parent / "data"))
DATA.mkdir(parents=True, exist_ok=True)
PATH = DATA / "ai_settings.json"

PRESETS: dict[str, dict[str, Any]] = {
    "openrouter": {"label": "OpenRouter", "base_url": "https://openrouter.ai/api/v1",
                   "model": "google/gemini-2.0-flash-exp:free", "needs_key": True},
    "openai": {"label": "OpenAI", "base_url": "https://api.openai.com/v1",
               "model": "gpt-4o-mini", "needs_key": True},
    "groq": {"label": "Groq (무료 티어)", "base_url": "https://api.groq.com/openai/v1",
             "model": "llama-3.3-70b-versatile", "needs_key": True},
    "together": {"label": "Together AI", "base_url": "https://api.together.xyz/v1",
                 "model": "meta-llama/Llama-3.3-70B-Instruct-Turbo-Free", "needs_key": True},
    "gemini": {"label": "Google Gemini (OpenAI 호환)",
               "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
               "model": "gemini-2.0-flash", "needs_key": True},
    "ollama": {"label": "Ollama (로컬·무료)", "base_url": "http://127.0.0.1:11434/v1",
               "model": "qwen2.5:3b", "needs_key": False},
    "lmstudio": {"label": "LM Studio (로컬·무료)", "base_url": "http://127.0.0.1:1234/v1",
                 "model": "local-model", "needs_key": False},
    "custom": {"label": "직접 입력", "base_url": "", "model": "", "needs_key": True},
}

DEFAULT = {"provider": "openrouter", "base_url": PRESETS["openrouter"]["base_url"],
           "api_key": "", "model": PRESETS["openrouter"]["model"],
           "temperature": 0.7, "max_tokens": 1024}


def load() -> dict:
    try:
        d = json.loads(PATH.read_text("utf-8"))
        out = dict(DEFAULT)
        out.update({k: v for k, v in d.items() if v is not None})
        return out
    except Exception:
        return dict(DEFAULT)


def save(cfg: dict) -> dict:
    cur = load()
    for k in ("provider", "base_url", "api_key", "model", "temperature", "max_tokens",
              "prompt_mode", "timeout"):
        if k in cfg and cfg[k] is not None:
            cur[k] = cfg[k]
    cur["base_url"] = str(cur.get("base_url") or "").rstrip("/")
    DATA.mkdir(parents=True, exist_ok=True)
    PATH.write_text(json.dumps(cur, ensure_ascii=False, indent=2), "utf-8")
    return cur


def masked(cfg: dict) -> dict:
    """화면에 보낼 때 키는 가린다."""
    out = dict(cfg)
    k = str(out.get("api_key") or "")
    out["api_key_set"] = bool(k)
    out["api_key_preview"] = (k[:6] + "…" + k[-4:]) if len(k) > 12 else ("설정됨" if k else "")
    out["api_key"] = ""
    return out


def _url(base: str, path: str) -> str:
    b = (base or "").rstrip("/")
    if b.endswith("/chat/completions"):
        return b
    return b + path



def normalize_messages(messages: list) -> list:
    """대화 역할을 user/assistant 교대로 정리한다.

    LM Studio(llama.cpp) 의 채팅 템플릿은 "Conversation roles must alternate
    user/assistant/user/assistant" 를 요구하며, 같은 역할이 연속되거나 tool 메시지가
    섞이면 400 을 돌려준다. 그래서 보내기 전에 한 번 정리한다.
      - 빈 내용 제거, content 를 문자열로
      - system 은 맨 앞 하나로 합침
      - 같은 역할이 연속되면 내용을 합쳐 하나로
      - role=="tool" 은 결과 설명을 담은 user 메시지로 바꿈
      - 첫 메시지는 user 로 시작(없으면 안내 문구 추가)
    """
    cleaned = []
    for m in messages or []:
        if not isinstance(m, dict):
            continue
        role = str(m.get("role") or "user")
        content = m.get("content")
        if content is None:
            content = ""
        if not isinstance(content, str):
            content = json.dumps(content, ensure_ascii=False)
        content = content.strip()
        if role == "tool":
            name = m.get("name") or "도구"
            content = "[도구 %s 실행 결과]\n%s" % (name, content)
            role = "user"
        if role not in ("system", "user", "assistant"):
            role = "user"
        if not content:
            continue
        # 완전히 같은 메시지가 연속되면 하나만 남긴다(재시도로 중복된 경우)
        if cleaned and cleaned[-1]["role"] == role and cleaned[-1]["content"] == content:
            continue
        cleaned.append({"role": role, "content": content})

    systems = [m["content"] for m in cleaned if m["role"] == "system"]
    rest = [m for m in cleaned if m["role"] != "system"]
    merged = []
    for m in rest:
        if merged and merged[-1]["role"] == m["role"]:
            merged[-1]["content"] += "\n\n" + m["content"]
        else:
            merged.append(dict(m))
    while merged and merged[0]["role"] == "assistant":
        merged.pop(0)                      # 대화는 user 로 시작해야 한다
    if not merged:
        merged = [{"role": "user", "content": "계속 진행해 주세요."}]
    if merged[0]["role"] != "user":
        merged.insert(0, {"role": "user", "content": "시작합니다."})
    out = []
    if systems:
        out.append({"role": "system", "content": "\n\n".join(systems)})
    out.extend(merged)
    return out


def _needs_alternation_fallback(res: dict) -> bool:
    """LM Studio 류의 '역할 교대/템플릿' 400 인지 판별."""
    if res.get("ok") or res.get("status") not in (400, 422):
        return False
    err = str(res.get("error") or "").lower()
    keys = ("alternate", "roles", "jinja", "parser", "template", "tool")
    return any(k in err for k in keys)

async def chat(messages: list[dict], cfg: dict | None = None, timeout: int | None = None) -> dict:
    """OpenAI 호환 /chat/completions 호출. 실제 오류를 그대로 돌려준다."""
    cfg = cfg or load()
    timeout = timeout or call_timeout(cfg, 90)
    base, model, key = cfg.get("base_url", ""), cfg.get("model", ""), cfg.get("api_key", "")
    if not base:
        return {"ok": False, "error": "base_url 이 비어 있습니다"}
    if not model:
        return {"ok": False, "error": "모델명이 비어 있습니다"}
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = "Bearer " + key
    body = {"model": model, "messages": normalize_messages(messages),
            "temperature": float(cfg.get("temperature", 0.7)),
            "max_tokens": int(cfg.get("max_tokens", 1024))}
    url = _url(base, "/chat/completions")
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=timeout)) as s:
            async with s.post(url, headers=headers, json=body) as r:
                text = await r.text()
                if r.status >= 400:
                    try:
                        j = json.loads(text)
                        msg = (j.get("error") or {}).get("message") if isinstance(j.get("error"), dict) else j.get("error")
                    except Exception:
                        msg = None
                    return {"ok": False, "status": r.status, "url": url,
                            "error": msg or text[:400]}
                j = json.loads(text)
                choice = (j.get("choices") or [{}])[0]
                content = (choice.get("message") or {}).get("content") or choice.get("text") or ""
                return {"ok": True, "status": r.status, "url": url, "model": j.get("model", model),
                        "reply": content, "usage": j.get("usage")}
    except Exception as e:
        return {"ok": False, "url": url, "error": "%s: %s" % (type(e).__name__, e)}


async def test(cfg: dict | None = None) -> dict:
    return await chat([{"role": "user", "content": "핑. 한 단어로만 답해줘."}], cfg, timeout=45)


# ── 도구를 연속해서 쓰는 채팅 ────────────────────────────────
MAX_STEPS = 80


# 서버가 채워 넣는다: 원본 pixel-agents 의 오피스 MCP 도구(McpTools)
MCP_REF = None


def mcp_schema() -> list:
    """원본 도구 25종을 모델이 실제로 고를 수 있게 function 스키마로 만든다."""
    out = []
    mcp = MCP_REF
    if mcp is None:
        return out
    try:
        for t in mcp.list_tools():
            params = t.get("parameters") or {"type": "object", "properties": {}}
            out.append({"type": "function", "function": {
                "name": t["name"],
                "description": "%s (오피스 도구)" % (t.get("description") or t["name"]),
                "parameters": params,
            }})
    except Exception:
        pass
    return out



LOCAL_HOSTS = ("localhost", "127.0.0.1", "0.0.0.0", "::1", "192.168.", "10.", ".local", "host.docker.internal")


def is_local(cfg: dict) -> bool:
    """LM Studio·Ollama 처럼 이 컴퓨터/사내에서 도는 서버인지."""
    base = str((cfg or {}).get("base_url") or "").lower()
    return any(h in base for h in LOCAL_HOSTS)


def prompt_mode(cfg: dict) -> str:
    """'lite' 면 간결 프롬프트, 'full' 이면 원본 전체. auto 는 로컬이면 lite."""
    mode = str((cfg or {}).get("prompt_mode") or "auto").lower()
    if mode in ("lite", "full"):
        return mode
    return "lite" if is_local(cfg) else "full"


def call_timeout(cfg: dict, default_remote: int = 120) -> int:
    """로컬 모델은 프롬프트 처리가 느리므로 넉넉히(기본 300초)."""
    try:
        v = int((cfg or {}).get("timeout") or 0)
    except Exception:
        v = 0
    if v > 0:
        return v
    return 300 if is_local(cfg) else default_remote

def _short(text: str, limit: int = 60) -> str:
    t = " ".join(str(text or "").split())
    return t if len(t) <= limit else t[: limit - 1] + "…"


def tool_schema(lite: bool = False) -> list:
    """모델에게 줄 OpenAI function 도구 목록(실제 실행되는 도구만).

    lite=True 면 설명을 짧게 잘라 프롬프트 처리 시간을 줄인다(로컬 소형 모델용).
    """
    out = []
    try:
        from . import tools_extra
        for t in tools_extra.TOOLS:
            props, req = {}, []
            for a in t.get("args") or []:
                name, default, desc = (list(a) + ["", "", ""])[:3]
                d = _short(desc, 40) if lite else desc
                props[name] = {"type": "string", "description": d + ((" (기본 %s)" % default) if default else "")}
            desc = "%s — %s" % (t.get("desc", ""), t.get("cmd", ""))
            out.append({"type": "function", "function": {
                "name": t["name"], "description": _short(desc, 70) if lite else desc,
                "parameters": {"type": "object", "properties": props, "required": req}}})
    except Exception:
        pass
    try:  # 파일 IO·터미널·파이썬·pip·git (앱의 DevTools 와 같은 이름)
        from . import devtools
        out.extend(devtools.schema())
    except Exception:
        pass
    out.extend(mcp_schema())
    if lite:
        # 로컬 소형 모델은 도구 목록만으로도 프롬프트가 무거워진다 → 핵심 도구만 남긴다
        keep = {"sys_pwd", "sys_ls", "sys_cat", "read_file", "write_file", "edit_file",
                "run_command", "run_python", "pip_install", "git_status", "list_workers",
                "dispatch_orders", "create_task", "complete_task", "list_tasks",
                "talk_to_agent", "meeting", "sys_date"}
        slim = []
        for t in out:
            fn = t.get("function") or {}
            if fn.get("name") in keep:
                slim.append(t)
        if slim:
            out = slim
    return out


async def run_tool_async(name: str, args: dict) -> str:
    """원본 오피스 도구(MCP)를 실제로 실행한다. 그 외는 기존 동기 실행기로."""
    mcp = MCP_REF
    if mcp is not None and name in getattr(mcp, "tools", {}):
        res = await mcp.call(name, args or {})
        if res.get("ok"):
            return json.dumps(res.get("result"), ensure_ascii=False)[:4000]
        return "실행 실패: %s" % res.get("error")
    return _run_tool(name, args)


def _run_tool(name: str, args: dict) -> str:
    """도구를 실제로 실행하고 모델에게 돌려줄 텍스트를 만든다."""
    try:
        from . import devtools
        if name in devtools.NAMES:
            return devtools.run(name, args or {})
    except Exception as exc:
        return "실행 실패(%s): %s: %s" % (name, type(exc).__name__, exc)
    try:
        from . import tools_extra
        for t in tools_extra.TOOLS:
            if t["name"] == name:
                cmd = t["cmd"]
                for a in t.get("args") or []:
                    key, default = a[0], (a[1] if len(a) > 1 else "")
                    val = str(args.get(key) or default)
                    cmd = cmd.replace("{%s}" % key, __import__("shlex").quote(val))
                import subprocess
                p = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=40)
                out = (p.stdout or "") + (p.stderr or "")
                return "명령: %s\n종료 코드: %d\n출력:\n%s" % (cmd, p.returncode, out[-4000:] or "(출력 없음)")
    except Exception as exc:
        return "실행 실패(%s): %s: %s" % (name, type(exc).__name__, exc)
    return "알 수 없는 도구입니다: %s" % name


def tool_activity(name: str, args: dict) -> str:
    """말풍선에 띄울 사람 말 진행 문구(원본의 activity 문구 자리)."""
    a = args or {}
    def pick(*keys):
        for k in keys:
            v = a.get(k)
            if isinstance(v, str) and v.strip():
                return v.strip()
        return ""
    path = pick("path", "file", "filepath", "target")
    short = path.replace("\\", "/").split("/")[-1] if path else ""
    cmd = pick("cmd", "command")
    n = name or "도구"
    # 어떤 도구든 이름표에 빈 문구가 뜨지 않게: 알려진 이름이 없으면 사람 말로 만든다
    if n in ("run_command", "run_python", "npm_install", "node_run", "pip_install"):
        return "작업 실행 중" + (": " + cmd[:28] if cmd else "")
    if n in ("git_status", "git_add_commit", "git_log", "git_push"):
        return "깃 확인 중"
    if n in ("dispatch_orders", "create_task", "complete_task", "list_tasks"):
        return "업무 정리 중"
    if n in ("talk_to_agent", "meeting"):
        return "동료와 상의 중"
    if n in ("sys_cat", "read_file") or n.endswith("_read"):
        return "파일 읽는 중" + (": " + short if short else "")
    if n in ("write_file", "append_file", "sys_write") or n.endswith("_write"):
        return "파일 작성 중" + (": " + short if short else "")
    if n in ("sys_ls", "list_dir", "find_grep", "list_catalog", "list_characters"):
        return "목록 확인 중" + (": " + short if short else "")
    if n in ("run_command", "sys_pwd", "sys_date", "term_run", "py_run", "py_file"):
        return "명령 실행 중" + (": " + cmd[:40] if cmd else "")
    if n.startswith("git_"):
        return "깃 확인 중" + (": " + cmd[:32] if cmd else "")
    if n.startswith("pip_") or n.startswith("py_install"):
        return "패키지 설치 중" + (": " + pick("name", "pkg") if pick("name", "pkg") else "")
    if n in ("http_get", "web_search", "fetch_url"):
        return "인터넷 확인 중" + (": " + pick("url")[:40] if pick("url") else "")
    if n == "dispatch_orders":
        return "업무 배정 중"
    if n == "complete_task":
        return "완료 보고 중"
    if n in ("list_tasks", "list_workers"):
        return "업무 현황 확인 중"
    if n in ("move_to_desk", "move_to_coffee", "use_furniture"):
        return "자리 이동 중"
    return TOOL_KO.get(n, n) + " 실행 중"


async def chat_with_tools(messages: list, cfg: dict | None = None, max_steps: int = MAX_STEPS,
                          on_event=None, lite: bool | None = None) -> dict:
    """모델이 tool_calls 를 돌려주면 실제 실행 후 되돌려 다시 묻는다(최대 max_steps)."""
    cfg = cfg or load()
    if lite is None:
        lite = prompt_mode(cfg) == "lite"
    timeout_s = call_timeout(cfg)
    base, model, key = cfg.get("base_url", ""), cfg.get("model", ""), cfg.get("api_key", "")
    if not base:
        return {"ok": False, "error": "base_url 이 비어 있습니다"}
    if not model:
        return {"ok": False, "error": "모델명이 비어 있습니다"}
    url = _url(base, "/chat/completions")
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = "Bearer " + key
    tools = tool_schema(lite=bool(lite))
    convo = normalize_messages(messages)
    steps = []
    for _ in range(max(1, min(int(cfg.get("max_steps") or max_steps), MAX_STEPS))):
        body = {"model": model, "messages": convo,
                "temperature": float(cfg.get("temperature", 0.7)),
                "max_tokens": int(cfg.get("max_tokens", 1024))}
        if tools:
            body["tools"] = tools
            body["tool_choice"] = "auto"
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=timeout_s)) as s:
                async with s.post(url, headers=headers, json=body) as r:
                    text = await r.text()
                    if r.status >= 400:
                        err = _err(text, r.status)
                        res = {"ok": False, "status": r.status, "url": url, "error": err}
                        if _needs_alternation_fallback(res):
                            # LM Studio 처럼 역할 교대를 강제하는 서버: 도구 없이 정리된 대화로 다시 시도
                            plain = normalize_messages(convo)
                            tail = "위 도구 실행 결과를 바탕으로 한국어로 이어서 답해 주세요."
                            # 마지막이 user 면 이어 붙인다(역할이 겹치면 다시 400 이 난다)
                            if plain and plain[-1]["role"] == "user":
                                plain[-1]["content"] += "\n\n" + tail
                            else:
                                plain.append({"role": "user", "content": tail})
                            body2 = {"model": model, "messages": plain,
                                     "temperature": float(cfg.get("temperature", 0.7)),
                                     "max_tokens": int(cfg.get("max_tokens", 1024))}
                            async with s.post(url, headers=headers, json=body2) as r2:
                                t2 = await r2.text()
                                if r2.status >= 400:
                                    return {"ok": False, "status": r2.status, "url": url,
                                            "error": _err(t2, r2.status)}
                                j2 = json.loads(t2)
                            ch2 = (j2.get("choices") or [{}])[0]
                            return {"ok": True, "reply": (ch2.get("message") or {}).get("content")
                                    or ch2.get("text") or _summarize(steps),
                                    "steps": steps, "model": j2.get("model", model),
                                    "fallback": "no-tools"}
                        return res
                    j = json.loads(text)
        except Exception as exc:
            return {"ok": False, "url": url, "error": "%s: %s" % (type(exc).__name__, exc)}
        choice = (j.get("choices") or [{}])[0]
        msg = choice.get("message") or {}
        calls = msg.get("tool_calls") or []
        content = msg.get("content") or ""
        if not calls:
            return {"ok": True, "reply": content, "steps": steps, "model": j.get("model", model)}
        convo.append({"role": "assistant", "content": msg.get("content"),
                      "tool_calls": calls})
        for call in calls:
            fn = call.get("function") or {}
            name = fn.get("name") or ""
            try:
                args = json.loads(fn.get("arguments") or "{}")
            except Exception:
                args = {}
            argv = args if isinstance(args, dict) else {}
            if on_event:
                try:
                    await on_event("tool_start", {"tool": name, "args": argv})
                except Exception:
                    pass
            out = await run_tool_async(name, argv)
            if on_event:
                try:
                    await on_event("tool_done", {"tool": name, "ok": True})
                except Exception:
                    pass
            steps.append({"tool": name, "input": args, "output": out[:1200]})
            convo.append({"role": "tool", "tool_call_id": call.get("id") or name,
                          "name": name, "content": out[:4000]})
    return {"ok": True, "reply": _summarize(steps), "steps": steps, "model": model}


TOOL_KO = {
    "sys_pwd": "현재 경로 확인", "sys_ls": "파일 목록 확인", "sys_cat": "파일 내용 확인",
    "run_command": "명령 실행", "list_workers": "직원 목록 확인", "list_tasks": "업무 목록 확인",
    "dispatch_orders": "업무 배정", "create_task": "업무 생성", "complete_task": "업무 완료 처리",
    "git_status": "깃 상태 확인",
}


def _between(s: str, a: str, b: str) -> str:
    i = s.find(a)
    if i < 0:
        return ""
    i += len(a)
    j = s.find(b, i)
    return s[i:j].strip() if j >= 0 else ""


def _assignee(dres: str) -> str:
    who = _between(dres, "—", "(")
    k = who.find("없어 ")
    if k >= 0:
        who = who[k + 3:].strip()
    return who


def dispatch_guidance() -> str:
    """배정 지시서를 아주 상세하게 쓰도록 시스템 프롬프트에 붙이는 안내."""
    return DISPATCH_SPEC


def _summarize(steps: list) -> str:
    """도구 이름·출력 원문은 절대 노출하지 않고 사람 말로 정리한다."""
    if not steps:
        return "요청은 확인했지만 아직 실행한 작업이 없습니다. 어떤 일부터 할지 한 줄로 알려주시면 바로 시작합니다."
    dispatch = None
    names: list[str] = []
    for s in steps:
        out = s.get("output") or ""
        if dispatch is None and "배정 완료" in out:
            dispatch = out
        ko = TOOL_KO.get(s.get("tool") or "")
        if ko and ko not in names:
            names.append(ko)
    if dispatch:
        who = _assignee(dispatch) or "담당 직원"
        num = _between(dispatch, "#", ")")
        msg = "요청하신 작업을 %s에게 업무%s로 배정했습니다. 지시서에 목표·산출물·완료 기준을 담아 전달했고 지금 실행 중입니다." % (
            who, (" #" + num) if num else "")
        if "직접 진행" in dispatch:
            msg += " 다른 직원이 없어 직접 진행합니다."
        return msg + " 끝나면 결과물이 project 폴더에 저장되고, 하단 📁 결과물에서 바로 확인할 수 있습니다."
    did = ", ".join(names[:3]) if names else "도구"
    return "%s 등 %d단계를 실제로 실행해 상황을 확인했습니다. 확인한 내용을 바탕으로 다음 작업을 이어가겠습니다. 더 구체적으로 시킬 일이 있으면 한 줄로 알려주세요." % (did, len(steps))


def _err(text: str, status: int) -> str:
    try:
        j = json.loads(text)
        e = j.get("error")
        m = e.get("message") if isinstance(e, dict) else (e or j.get("message"))
    except Exception:
        m = None
    return "HTTP %d · %s" % (status, m or text[:400])


# 업무 배정 지시서 규격: 모델이 이 형식으로 아주 상세하게 쓰도록 강제한다
DISPATCH_SPEC = """[지시서 작성 규격 — 반드시 모두 채운다]
1. 목표: 무엇을 왜 만드는지 2~3문장.
2. 결과물: 파일 경로와 형식(project/<번호>-<제목>/index.html 등)을 명시.
3. 세부 단계: 번호를 붙여 5~10단계. 각 단계는 실행 가능한 동작(무엇을 읽고, 쓰고, 실행할지).
4. 사용할 도구: 필요한 도구 이름을 단계마다 적는다(write_file, run_command, py_run, git_status …).
5. 완료 조건(검증): 화면에 보여야 하는 요소, 통과해야 하는 명령, 기대 출력.
6. 제약: 하지 말아야 할 것(예: 실제 결제 금지, 외부 전송 금지).
7. 보고 형식: 완료 시 [완료 보고]에 만든 파일·검증 결과·남은 일을 적는다."""
