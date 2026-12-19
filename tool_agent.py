"""
tool_agent.py -- AI 직원이 도구 50개를 실제로 "사용"하게 만드는 실행 엔진
=====================================================================
한 번의 대화 턴은 이렇게 흘러갑니다.

  1) 규칙 기반 계획   : 한국어 문장 → 도구 (모델이 없어도 100% 동작)
  2) 도구 실행        : World.call() 로 사무실 상태를 진짜로 바꿈
  3) 모델 라운드      : 무료 로컬 모델이 JSON 으로 도구를 더 부르거나 최종 답변
  4) 결과 요약        : 도구가 없으면 결과 문장을 그대로, 있으면 모델이 자연어로

모델이 도구 호출 형식을 못 맞춰도, 모델이 아예 꺼져 있어도 도구는 실행됩니다.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

import ai_client
import tools

MAX_STEPS = 2


# --------------------------------------------------------------------------
@dataclass
class Turn:
    reply: str = ""
    source: str = "offline"
    calls: list = field(default_factory=list)
    planned: list = field(default_factory=list)
    used_model: bool = False

    @property
    def tool_names(self) -> list[str]:
        return [c.tool for c in self.calls]


# --------------------------------------------------------------------------
# 프롬프트
# --------------------------------------------------------------------------
TOOL_RULES = """너는 픽셀 오피스에서 일하는 AI 직원이고, 아래 도구를 실제로 실행할 수 있다.
도구를 쓰려면 설명 없이 JSON 한 줄만 출력한다:
  {"tool": "도구이름", "args": {"인자": "값"}}
도구를 두 개 연달아 쓸 때는:
  {"tools": [{"tool": "이름", "args": {}}, {"tool": "이름", "args": {}}]}
도구 없이 그냥 대답할 때는:
  {"reply": "한국어 존댓말 1~3문장"}
절대 코드블록이나 다른 설명을 붙이지 않는다."""

SYSTEM_BASE = ai_client.SYSTEM_PROMPT

TEAM_RULES = """[팀 협업 규칙 — 가장 중요]
- 코드 작업(구현·수정·리팩터·테스트·배포·문서·보안 점검)은 **거의 항상 팀원에게 배정**한다.
  혼자 다 하지 않는다. 나는 조율하고, 실제 작업은 담당 직원이 한다.
- 직업마다 담당이 다르다: {guide}
- 배정은 delegate_work 도구로 한다. 예: {{"tool":"delegate_work","args":{{"task":"로그인 API 구현","priority":"높음"}}}}
- 대화·인사·잡담·의견은 배정하지 않고 내가 직접 답한다.
- 이미 내 직업이 그 일의 담당이면 내가 직접 한다."""


def build_messages(agent, user_text: str, observation: str = "", short: bool = True,
                   with_catalog: bool = True, world_ref=None) -> list[dict]:
    """도구를 이미 실행했으면 카탈로그를 빼서 프롬프트를 가볍게 만든다(로컬 모델 속도)."""
    sys = SYSTEM_BASE
    try:
        import team as _team
        sys += "\n\n" + TEAM_RULES.format(guide=_team.role_guide())
        sys += f"\n[팀 구성] {_team.team_summary(world_ref)}" if world_ref is not None else ""
    except Exception:
        pass
    if with_catalog:
        sys += (f"\n\n{TOOL_RULES}\n\n[사용 가능한 도구 {tools.count()}개]\n"
                f"{tools.catalog(short=short)}")
    sys += (f"\n\n너의 이름은 {agent.name}, 직책은 {agent.role}이다. "
            f"성격: {agent.persona}. 지금 상태: {agent.state_label()}.")
    msgs = [{"role": "system", "content": sys}]
    hist = [h for h in getattr(agent, "history", []) if h[0] in ("user", "assistant")][-8:]
    if hist and hist[-1][0] == "user" and hist[-1][1] == user_text:
        hist = hist[:-1]                      # 방금 추가된 내 메시지는 중복 방지
    for role, content in hist:
        msgs.append({"role": role, "content": content})
    msgs.append({"role": "user", "content": user_text})
    if observation:
        extra = ("필요하면 도구를 더 써도 된다." if with_catalog else "")
        msgs.append({"role": "user",
                     "content": f"[방금 실행한 도구 결과]\n{observation}\n"
                                f"이 결과를 한국어 존댓말 1~2문장으로 자연스럽게 전달해. {extra}"})
    return msgs


# --------------------------------------------------------------------------
# 모델 출력 파싱 (관대하게)
# --------------------------------------------------------------------------
def _first_json(text: str) -> dict | None:
    if not text:
        return None
    t = text.strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t, flags=re.S)
    start = t.find("{")
    while start != -1:
        depth = 0
        in_str = False
        esc = False
        for i in range(start, len(t)):
            ch = t[i]
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
                continue
            if ch == '"':
                in_str = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    blob = t[start:i + 1]
                    for attempt in (blob, blob.replace("'", '"')):
                        try:
                            obj = json.loads(attempt)
                            if isinstance(obj, dict):
                                return obj
                        except Exception:
                            pass
                    break
        start = t.find("{", start + 1)
    return None


def _call_from_obj(obj: dict) -> tuple[str, dict] | None:
    for key in ("tool", "name", "function", "action", "도구"):
        if key in obj:
            name = obj[key]
            if isinstance(name, dict):           # {"function": {"name": ...}}
                name = name.get("name", "")
            args = (obj.get("args") or obj.get("arguments") or obj.get("parameters")
                    or obj.get("params") or {})
            if isinstance(args, str):
                try:
                    args = json.loads(args)
                except Exception:
                    args = {}
            if isinstance(name, str) and name.strip():
                return name.strip(), args if isinstance(args, dict) else {}
    return None


def xml_tool_calls(raw: str) -> list[tuple[str, dict]]:
    """모델이 <도구이름>...</도구이름> 형태로 보낸 호출을 인식한다."""
    names = {t.name for t in tools.all_tools()} if hasattr(tools, "all_tools") else set()
    out: list[tuple[str, dict]] = []
    for m in re.finditer(r"<\s*([a-zA-Z_][\w]*)\s*>([\s\S]*?)<\s*/\s*\1\s*>", raw or ""):
        name = m.group(1).lower()
        if names and name not in names:
            continue
        inner = (m.group(2) or "").strip()
        args = None
        try:
            parsed = json.loads(inner)
            if isinstance(parsed, dict):
                args = parsed
        except Exception:
            args = None
        if args is None:
            args = {"goal": re.sub(r"<[^>]+>", "", inner).strip()[:600]}
        out.append((name, args))
    for m in re.finditer(r"<\s*([a-zA-Z_][\w]*)\s*/>", raw or ""):
        name = m.group(1).lower()
        if not names or name in names:
            out.append((name, {}))
    return out


def strip_tool_markup(text: str) -> str:
    """채팅에 보이는 글에서 도구 호출 흔적을 제거한다."""
    names = {t.name for t in tools.all_tools()} if hasattr(tools, "all_tools") else set()
    t = text or ""
    t = re.sub(r"<\s*([a-zA-Z_][\w]*)\s*>([\s\S]*?)<\s*/\s*\1\s*>",
               lambda m: "" if (not names or m.group(1).lower() in names) else m.group(0), t)
    t = re.sub(r"<\s*/?(?:tool|tools|function|tool_call|invoke|parameter)[^>]*>", "", t, flags=re.I)
    t = re.sub(r'\{\s*"(?:tool|name)"\s*:[\s\S]*$', "", t)
    return re.sub(r"\n{3,}", "\n\n", t).strip()


def parse_reply(raw: str) -> tuple[str, list[tuple[str, dict]]]:
    """모델 출력 → ("reply"|"calls", 값)."""
    obj = _first_json(raw)
    if obj:
        for key in ("reply", "answer", "message", "say", "text", "답변"):
            if key in obj and isinstance(obj[key], str) and obj[key].strip():
                return "reply", obj[key].strip()
        if "tools" in obj and isinstance(obj["tools"], list):
            calls = [c for c in (_call_from_obj(o) for o in obj["tools"] if isinstance(o, dict)) if c]
            if calls:
                return "calls", calls
        c = _call_from_obj(obj)
        if c:
            return "calls", [c]
    return "reply", clean_text(raw)


def clean_text(raw: str) -> str:
    t = (raw or "").strip()
    t = re.sub(r"^[-*\s]*(?:[a-z_]{3,}\s*(?:결과|result)[는은]?\s*)", "", t, flags=re.I)
    t = re.sub(r"^```(?:json|text)?\s*|\s*```$", "", t, flags=re.S)
    t = re.sub(r"^(관찰|observation|assistant)\s*[:：]\s*", "", t, flags=re.I)
    t = re.sub(r"\{\s*\"?(tool|tools)\"?.*$", "", t, flags=re.S)
    t = t.replace("**", "").replace("##", "").strip()
    t = re.sub(r"\n{2,}", " ", t)
    return t[:400]


# --------------------------------------------------------------------------
# 결과 요약
# --------------------------------------------------------------------------
def observation(calls: list) -> str:
    if not calls:
        return ""
    return "\n".join(f"- {c.tool} → {'성공' if c.ok else '실패'}: {c.msg}" for c in calls)


def compose(agent, calls: list) -> str:
    if not calls:
        return "네, 알겠습니다!"
    oks = [c for c in calls if c.ok]
    fails = [c for c in calls if not c.ok]
    if not oks:
        return fails[0].msg if fails else "처리하지 못했어요."
    parts = [c.msg for c in oks]
    if fails:
        parts.append(f"(참고: {fails[0].msg})")
    text = " ".join(parts)
    return text[:260]


# --------------------------------------------------------------------------
# 한 턴 실행
# --------------------------------------------------------------------------
def run_turn(agent, user_text: str, world, ask=None, max_steps: int = MAX_STEPS,
             allow_model: bool = True) -> Turn:
    ask = ask or ai_client.ask
    turn = Turn()

    # 0) 상사면 직원 지시, 아니면 코드 작업 담당 배정 -----------------------
    auto_args = None
    auto_tool = "delegate_work"
    try:
        import team as _team
        if _team.is_boss(agent):
            auto_args = _team.auto_dispatch_args(world, agent, user_text)
            auto_tool = "dispatch_orders"
        else:
            auto_args = _team.auto_delegate_args(world, agent, user_text)
    except Exception:
        auto_args = None
    if auto_args:
        turn.calls.append(world.call(agent, auto_tool, auto_args))

    # 1) 규칙 기반 계획 + 즉시 실행 -------------------------------------
    planned = tools.plan(user_text, world, agent, limit=3)
    turn.planned = [(tl.name, args) for tl, args in planned]
    seen: set[tuple[str, str]] = set()
    batch: list[tuple] = []
    for tl, args in planned:
        key = (tl.name, json.dumps(args, sort_keys=True, ensure_ascii=False))
        if key in seen:
            continue
        seen.add(key)
        batch.append((tl, args))
    # 계획된 도구들은 **동시에** 실행 (파일/웹/명령/팀 배정 등)
    turn.calls.extend(tools.run_parallel(world, agent, batch))

    # 2) 모델 라운드 ----------------------------------------------------
    if allow_model:
        msgs = build_messages(agent, user_text, observation(turn.calls),
                              with_catalog=not turn.calls, world_ref=world)
        final = ""
        for _step in range(max_steps):
            try:
                raw, src = ask(msgs, fallback_user_text=user_text)
            except Exception:
                raw, src = "", "offline"
            if not raw:
                break                      # 모델이 없으면 더 기다리지 않는다
            if raw:
                turn.used_model = True
                turn.source = src
            kind, payload = parse_reply(raw) if raw else ("reply", "")
            if kind == "calls":
                extra = []
                more = []
                for name, args in payload[:3]:
                    key = (name, json.dumps(args, sort_keys=True, ensure_ascii=False))
                    if key in seen or name not in tools.TOOLS:
                        continue
                    seen.add(key)
                    more.append((tools.TOOLS[name], args))
                if more:
                    done = tools.run_parallel(world, agent, more)
                    turn.calls.extend(done)
                    extra.extend(done)
                if extra:
                    msgs = build_messages(agent, user_text, observation(turn.calls),
                                          with_catalog=False, world_ref=world)
                    continue
                final = compose(agent, turn.calls)
                break
            final = (payload or "").strip()
            if final:
                break
        if final:
            # 도구 이름/형식이 그대로 새어 나오면 결과 문장으로 대체
            leak = any(c.tool in final for c in turn.calls) or final.lstrip().startswith(("-", "*", "office"))
            # 도구 결과의 숫자를 빠뜨리거나 바꾸면 정확한 결과 문장을 그대로 쓴다
            if turn.calls and not leak:
                want = set(re.findall(r"\d+", " ".join(c.msg for c in turn.calls if c.ok)))
                got = set(re.findall(r"\d+", final))
                leak = bool(want - got)
            if turn.calls and all(getattr(tools.TOOLS.get(c.tool), "cat", "") == "정보" for c in turn.calls):
                leak = True       # 조회 결과는 숫자/단위가 정확해야 하므로 원문을 그대로
            turn.reply = compose(agent, turn.calls) if (leak and turn.calls) else final
        if turn.source == "offline" and turn.calls:
            # 모델이 꺼져 있으면 도구 결과를 그대로 전달 (규칙 기반 문장)
            turn.reply = compose(agent, turn.calls)
    # 3) 폴백 -----------------------------------------------------------
    if not turn.reply:
        turn.reply = compose(agent, turn.calls)
    if turn.source == "offline" and turn.calls:
        turn.source = "도구 실행 (오프라인)"
    return turn


def run_tool(world, agent, name: str, args: dict | None = None):
    """UI에서 도구 하나만 직접 실행할 때."""
    return world.call(agent, name, args or {})


def example_prompts() -> list[str]:
    return [
        "빌드 돌리고 결과 알려줘",
        "커피 한 잔 마시고 스트레칭 해",
        "'결제 버그 수정' 할 일 추가하고 나한테 배정해",
        "15시에 '스프린트 계획' 회의 잡아",
        "PR 올리고 리뷰까지 해",
        "사무실 현황 알려줘",
        "서연이 옆으로 가서 뭐 하는지 물어봐",
        "25분 집중 시작",
    ]


if __name__ == "__main__":
    print(tools.catalog(short=False))
