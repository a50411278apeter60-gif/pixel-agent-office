"""core/furniture — 원본 core/src/furniture/{interactive,pieceRules}.ts 대응.

가구 매니페스트의 optional `interactive` 블록과, 모든 판독기가 공유하는 단일 검증기.
agentUse: workstation(일하는 자리) | rest(쉬는 자리)
label.lines: [{text, when}] — when 은 아래 조건 어휘 중 하나
panel: 클릭 시 오피스가 여는 패널 (terminal)
"""
from __future__ import annotations

from typing import Any

FURNITURE_CONDITIONS = ("always", "agent-working", "agent-resting", "agent-absent", "has-task")
AGENT_USE = ("workstation", "rest")


def _validate_interactive(raw: Any) -> dict[str, Any] | None:
    """유효하지 않은 블록은 통째로 버리고 None (원본과 같은 동작)."""
    if not isinstance(raw, dict):
        return None
    out: dict[str, Any] = {}
    use = raw.get("agentUse")
    if use in AGENT_USE:
        out["agentUse"] = use
    label = raw.get("label")
    if isinstance(label, dict) and label.get("name"):
        lines = []
        for ln in label.get("lines") or []:
            if not isinstance(ln, dict) or not ln.get("text"):
                continue
            when = ln.get("when", "always")
            if when not in FURNITURE_CONDITIONS:
                continue  # 잘못된 조건은 드롭
            lines.append({"text": str(ln["text"]), "when": when})
        out["label"] = {"name": str(label["name"]), "lines": lines}
    panel = raw.get("panel")
    if panel in ("terminal",):
        out["panel"] = panel
    states = raw.get("states")
    if isinstance(states, dict):
        clean = {k: v for k, v in states.items() if k in FURNITURE_CONDITIONS}
        if clean:
            out["states"] = clean
    return out or None


# 가구 카탈로그 (원본의 번들 가구에 해당)
FURNITURE: dict[str, dict[str, Any]] = {
    "desk": {"name": "책상", "w": 2, "h": 1, "interactive": {
        "agentUse": "workstation", "panel": "terminal",
        "label": {"name": "작업 책상", "lines": [{"text": "코딩 중", "when": "agent-working"},
                                                {"text": "비어 있음", "when": "agent-absent"}]}}},
    "chair": {"name": "의자", "w": 1, "h": 1, "interactive": {"agentUse": "workstation"}},
    "monitor": {"name": "모니터", "w": 1, "h": 1, "interactive": {"agentUse": "workstation", "panel": "terminal"}},
    "coffee": {"name": "커피 머신", "w": 1, "h": 2, "interactive": {
        "label": {"name": "커피", "lines": [{"text": "쉬는 중", "when": "agent-resting"}]}}},
    "sofa": {"name": "소파", "w": 2, "h": 1, "interactive": {"agentUse": "rest",
        "label": {"name": "휴게실", "lines": [{"text": "쉬는 중", "when": "agent-resting"}]}}},
    "whiteboard": {"name": "화이트보드", "w": 2, "h": 1, "interactive": {
        "label": {"name": "보드", "lines": [{"text": "업무 있음", "when": "has-task"}]}}},
    "printer": {"name": "프린터", "w": 1, "h": 1},
    "cooler": {"name": "정수기", "w": 1, "h": 1},
    "plant": {"name": "화분", "w": 1, "h": 1},
    "bookshelf": {"name": "책장", "w": 2, "h": 1},
}


def validate_furniture(manifest: dict[str, Any]) -> dict[str, Any]:
    """원본과 동일: interactive 블록을 검증·정규화해 실어 보낸다."""
    out = dict(manifest or {})
    inter = _validate_interactive(out.get("interactive"))
    if inter:
        out["interactive"] = inter
    else:
        out.pop("interactive", None)
    return out


def catalog() -> list[dict[str, Any]]:
    return [validate_furniture({"type": k, **v}) for k, v in FURNITURE.items()]


def label_for(piece_type: str, facts: dict[str, Any] | None = None) -> str | None:
    """원본 라벨 규칙: 조건에 맞는 첫 줄을 쓴다."""
    facts = facts or {}
    piece = FURNITURE.get(piece_type)
    if not piece:
        return None
    inter = piece.get("interactive") or {}
    label = inter.get("label")
    if not label:
        return None
    for ln in label.get("lines", []):
        when = ln.get("when", "always")
        if when == "always":
            return f'{label["name"]} · {ln["text"]}'
        if when == "agent-working" and facts.get("working"):
            return f'{label["name"]} · {ln["text"]}'
        if when == "agent-resting" and facts.get("resting"):
            return f'{label["name"]} · {ln["text"]}'
        if when == "agent-absent" and not facts.get("present"):
            return f'{label["name"]} · {ln["text"]}'
        if when == "has-task" and facts.get("has_task"):
            return f'{label["name"]} · {ln["text"]}'
    return label.get("name")
