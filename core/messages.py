"""core/messages — 원본 core/src/messages.ts 의 프로토콜.

원본은 {type: '...'} 판별 유니온을 쓴다. 여기서도 같은 이름을 그대로 쓴다.
서버→클라이언트: existingAgents, agentCreated, agentStatus, agentToolStart, agentToolDone,
  agentSelected, agentMessageShow, layoutLoaded, furnitureLoaded, characterProfilesLoaded,
  exportLayout, agentClosed, agentLabelUpdated, areaMappingsLoaded
클라이언트→서버: agentSelected, agentStatus, agentToolStart, agentToolDone, setTile, placeFurniture,
  removeFurniture, importLayout, exportLayout, addAgent, closeAgent, agentCharacterEdit
"""
from __future__ import annotations

from typing import Any

# ---- 서버 → 클라이언트 ----
SERVER_TYPES = (
    "existingAgents", "agentCreated", "agentStatus", "agentToolStart", "agentToolDone",
    "agentSelected", "agentMessageShow", "layoutLoaded", "furnitureLoaded",
    "characterProfilesLoaded", "exportLayout", "agentClosed", "agentLabelUpdated",
    "areaMappingsLoaded", "agentSeated", "agentContextUsage", "error",
)

# ---- 클라이언트 → 서버 ----
CLIENT_TYPES = (
    "agentSelected", "agentStatus", "agentToolStart", "agentToolDone", "setTile",
    "placeFurniture", "removeFurniture", "importLayout", "exportLayout", "addAgent",
    "closeAgent", "agentCharacterEdit", "requestLayout", "ask",
)


class Msg(dict):
    """원본의 판별 유니온 메시지. dict 이므로 JSON 으로 바로 나간다."""

    def __init__(self, type: str, **fields: Any) -> None:  # noqa: A002 - 원본 필드명 유지
        super().__init__(type=type, **fields)

    @property
    def type(self) -> str:
        return str(self.get("type"))


def server_message(type: str, **fields: Any) -> Msg:  # noqa: A002
    if type not in SERVER_TYPES:
        raise ValueError(f"unknown server message type: {type}")
    return Msg(type, **fields)


def client_message(type: str, **fields: Any) -> Msg:  # noqa: A002
    if type not in CLIENT_TYPES:
        raise ValueError(f"unknown client message type: {type}")
    return Msg(type, **fields)
