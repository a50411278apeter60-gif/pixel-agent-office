"""ui_settings — 사이드바 설정·레이아웃·좌석·프로필을 재시작 후에도 유지한다.

원본 UI(webview-ui)는 값을 바꿀 때마다 set* 메시지를 보내고, 접속할 때 settingsLoaded 로 값을 받는다.
서버가 그 메시지를 저장하지 않으면 앱을 껐다 켤 때마다 설정이 기본값으로 돌아간다.
(안드로이드 앱의 UiSettings.java 와 같은 규칙·같은 파일 이름을 쓴다)
"""
from __future__ import annotations

import json
from pathlib import Path

import os as _os

DATA = Path(_os.environ.get("PAO_DATA") or (Path(__file__).resolve().parent.parent / "data"))
DATA.mkdir(parents=True, exist_ok=True)
SETTINGS_FILE = DATA / "ui_settings.json"
LAYOUT_FILE = DATA / "ui_layout.json"
SEATS_FILE = DATA / "ui_seats.json"
PROFILES_FILE = DATA / "ui_profiles.json"

# 값이 그대로 settingsLoaded 로 나가는 키
PLAIN_KEYS = (
    "soundEnabled", "sound", "agentLabel", "permissionMode",
    "watchAllSessions", "ghostHeadlessAgents", "showAreas",
    "showHostDirectories", "uploadDirectory",
)

HANDLED = {
    "setSoundEnabled", "setSound", "setAgentLabel", "setPermissionMode",
    "setWatchAllSessions", "setGhostHeadlessAgents", "setShowAreas",
    "setShowHostDirectories", "setUploadDirectory", "setHooksEnabled",
    "setLastSeenVersion", "setDiscordInvite", "setUsageBridgeEnabled",
    "setOfficeMcpEnabled", "saveCardOrder", "saveAreaMappings",
    "saveLayout", "saveAgentSeats", "saveCharacterProfiles",
}


def _load() -> dict:
    try:
        return json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save(obj: dict) -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    SETTINGS_FILE.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")


def handles(msg_type: str) -> bool:
    return msg_type in HANDLED


def apply(payload: dict) -> bool:
    """UI 가 보낸 설정 변경을 저장한다. 처리했으면 True."""
    t = payload.get("type")
    if t not in HANDLED:
        return False
    cur = _load()

    if t == "saveLayout":
        if payload.get("layout") is not None:
            LAYOUT_FILE.write_text(json.dumps(payload["layout"], ensure_ascii=False), encoding="utf-8")
        return True
    if t == "saveAgentSeats":
        if payload.get("seats") is not None:
            SEATS_FILE.write_text(json.dumps(payload["seats"], ensure_ascii=False), encoding="utf-8")
        return True
    if t == "saveCharacterProfiles":
        PROFILES_FILE.write_text(json.dumps(
            {"profiles": payload.get("profiles"), "items": payload.get("items")},
            ensure_ascii=False), encoding="utf-8")
        return True

    field = {
        "setSoundEnabled": ("soundEnabled", "enabled"),
        "setSound": ("sound", "sound"),
        "setAgentLabel": ("agentLabel", "agentLabel"),
        "setPermissionMode": ("permissionMode", "mode"),
        "setWatchAllSessions": ("watchAllSessions", "enabled"),
        "setGhostHeadlessAgents": ("ghostHeadlessAgents", "enabled"),
        "setShowAreas": ("showAreas", "enabled"),
        "setShowHostDirectories": ("showHostDirectories", "enabled"),
        "setUploadDirectory": ("uploadDirectory", "path"),
    }.get(t)
    if field:
        key, src = field
        if src in payload:
            cur[key] = payload[src]
    else:
        cur["x:" + t] = {k: v for k, v in payload.items() if k != "type"}
    _save(cur)
    return True


def settings_loaded() -> dict | None:
    """접속 때 보낼 settingsLoaded(저장값이 없으면 None)."""
    cur = _load()
    out = {"type": "settingsLoaded"}
    n = 0
    for k in PLAIN_KEYS:
        if k in cur:
            out[k] = cur[k]
            n += 1
    last = (cur.get("x:setLastSeenVersion") or {}).get("version")
    if last is not None:
        out["lastSeenVersion"] = last
        n += 1
    return out if n else None


def extra_loaded() -> list[dict]:
    """카드 순서·영역 매핑 복원 메시지."""
    cur = _load()
    out = []
    co = (cur.get("x:saveCardOrder") or {}).get("order")
    if co is not None:
        out.append({"type": "cardOrderLoaded", "order": co})
    am = (cur.get("x:saveAreaMappings") or {}).get("mappings")
    if am is not None:
        out.append({"type": "areaMappingsLoaded", "mappings": am})
    return out


def saved_layout() -> dict | None:
    try:
        return json.loads(LAYOUT_FILE.read_text(encoding="utf-8"))
    except Exception:
        return None


def saved_seats() -> dict | None:
    try:
        return json.loads(SEATS_FILE.read_text(encoding="utf-8"))
    except Exception:
        return None


def saved_profiles() -> dict | None:
    try:
        return json.loads(PROFILES_FILE.read_text(encoding="utf-8"))
    except Exception:
        return None
