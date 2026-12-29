"""agent_graph — LangGraph 스타일의 상태 그래프로 에이전트 한 턴을 실행한다.

LangGraph/LangChain 과 같은 '노드 + 조건부 엣지' 구조를 그대로 따르되,
외부 패키지 없이 순수 파이썬으로 구현해 안드로이드(오프라인)에서도 동작한다.
(langgraph 가 설치돼 있으면 같은 상태/노드 정의를 그대로 넘길 수 있는 형태로 둔다.)

그래프
    START → route ─┬→ model ⇄ tools (최대 max_steps 회)
                   └→ model → verify ─┬→ model   (근거 없는 주장이면 다시 시킨다)
                                      └→ final

핵심 개선
  · 도구 호출 상한을 80회까지 (기본 80, 설정으로 조절)
  · verify 노드: 모델이 "파일을 만들었다"고 말했는데 실제 쓰기 도구 기록이 없으면
    그 주장을 사실로 인정하지 않고 다시 실행을 요구한다(환각 차단)
"""
from __future__ import annotations

import re
from typing import Any, Callable

MAX_TOOL_CALLS = 80
MAX_VERIFY_RETRIES = 2

# 파일을 실제로 만드는 도구 이름
WRITE_TOOLS = {
    "write_file", "edit_file", "file_write", "save_file", "create_file",
    "deliverables_save", "append_file", "make_dir", "mkdir",
}
# 파일을 만드는 도구가 함께 돌아야 하는 '실행' 도구(코드 생성 후 저장 흐름)
EXEC_TOOLS = {"run_command", "run_python", "pip_install", "npm_install", "node_run"}

CLAIM_RE = re.compile(
    r"(만들었|만들어\s*놨|만들어\s*두|저장했|저장해\s*놨|작성했|작성해\s*놨|생성했|생성해\s*놨|"
    r"추가했|추가해\s*놨|수정했|수정해\s*놨|고쳤|완성했|배포했|실행했|커밋했|설치했)"
)
FILE_HINT_RE = re.compile(r"(파일|폴더|디렉터리|project/|\.html|\.css|\.js|\.py|\.md|\.json|README)", re.I)
NEGATIVE_RE = re.compile(r"(못\s*했|못했|실패|안\s*됐|안됐|아직|없습니다|없어요|안\s*했|안했|불가)")


def _tool_name(step: dict) -> str:
    return str(step.get("tool") or step.get("name") or "")


def executed_tools(steps: list[dict]) -> set[str]:
    return {_tool_name(s) for s in steps or []}


def unverified_claims(reply: str, steps: list[dict]) -> list[str]:
    """답변이 '했다'고 주장하지만 실제 도구 기록이 없는 항목을 돌려준다."""
    text = str(reply or "")
    if not text or NEGATIVE_RE.search(text):
        return []
    if not CLAIM_RE.search(text):
        return []
    done = executed_tools(steps)
    missing = []
    if FILE_HINT_RE.search(text) and not (done & WRITE_TOOLS):
        missing.append("파일 쓰기")
    if re.search(r"(실행했|돌렸|커밋했|설치했|배포했)", text) and not (done & EXEC_TOOLS):
        missing.append("명령 실행")
    if not done and not missing:
        missing.append("도구 실행")
    return missing


def honest_reply(reply: str, missing: list[str]) -> str:
    """근거 없는 주장을 사실처럼 남기지 않도록 문장을 정직하게 바꾼다."""
    what = ", ".join(missing)
    note = "다만 %s 기록이 실제로는 남지 않았습니다. 아직 처리되지 않았으니 이어서 진행할게요." % what
    body = CLAIM_RE.sub("하려고 했", str(reply or "").strip())
    return (body + "\n\n" + note).strip()


async def run_agent_graph(
    messages: list[dict],
    cfg: dict,
    *,
    max_steps: int = MAX_TOOL_CALLS,
    chat_with_tools: Callable[..., Any] | None = None,
    on_event=None,
    lite: bool | None = None,
) -> dict:
    """route → model ⇄ tools → verify → final 을 실행한다."""
    from . import ai_config

    caller = chat_with_tools or ai_config.chat_with_tools
    steps_limit = max(1, min(int(cfg.get("max_steps") or max_steps), MAX_TOOL_CALLS))

    convo = list(messages)
    all_steps: list[dict] = []
    tries = 0

    # ── node: model ⇄ tools (도구 호출 상한까지 반복)
    while True:
        res = await caller(convo, cfg, max_steps=steps_limit, on_event=on_event, lite=lite)
        if not res.get("ok"):
            return res
        all_steps.extend(res.get("steps") or [])
        reply = str(res.get("reply") or "")

        # ── node: verify — 근거 없는 주장 차단
        missing = unverified_claims(reply, all_steps)
        if not missing:
            return {"ok": True, "reply": reply, "steps": all_steps, "model": res.get("model"),
                    "graph": {"nodes": ["route", "model", "tools", "verify", "final"], "retries": tries}}
        if tries >= MAX_VERIFY_RETRIES:
            return {"ok": True, "reply": honest_reply(reply, missing), "steps": all_steps,
                    "model": res.get("model"),
                    "graph": {"nodes": ["route", "model", "tools", "verify", "final"],
                              "retries": tries, "unverified": missing}}

        tries += 1
        convo = list(convo) + [
            {"role": "assistant", "content": reply},
            {"role": "user", "content": (
                "방금 답변에 실제로 하지 않은 일이 섞여 있습니다(%s 기록 없음). "
                "지금 도구를 실제로 호출해 처리하고, 처리한 것만 말해 주세요. "
                "도구로 할 수 없는 일이면 솔직히 못 한다고 적어 주세요." % ", ".join(missing))},
        ]
