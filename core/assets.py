"""core/assets — 원본 에셋(레이아웃·캐릭터 프로필·가구 카탈로그·좌석) 로더.

원본은 server/src/assetLoader.ts 가 PNG/JSON 을 디코드해 webview 로 보낸다.
여기서는 (1) 기본 레이아웃 JSON, (2) 기본 캐스트 프로필(defaultCharacterProfiles),
(3) 가구 카탈로그, (4) 가구에서 유도한 좌석(seats) 을 읽는다.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import os as _os

_BUNDLE = Path(_os.environ.get("PAO_BUNDLE") or Path(__file__).resolve().parent.parent)
ROOT = Path(_os.environ.get("PAO_ROOT") or Path(__file__).resolve().parent.parent)
DATA = Path(_os.environ.get("PAO_DATA") or (ROOT / "data"))
WEB_ASSETS = _BUNDLE / "web" / "assets"

SEAT_TYPES = ("DESK_FRONT", "DESK_SIDE", "PC_FRONT_OFF", "PC_SIDE", "CHAIR")


def _read(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def load_layout() -> dict:
    lay = _read(DATA / "layout.json") or _read(WEB_ASSETS / "default-layout-1.json") or {}
    return lay


def load_profiles() -> list:
    return _read(DATA / "character_profiles.json") or []


def load_catalog() -> list:
    cat = _read(WEB_ASSETS / "furniture-catalog.json") or []
    if isinstance(cat, dict):
        cat = cat.get("furniture") or cat.get("items") or []
    return cat


def derive_seats(layout: dict) -> list:
    seats = []
    for f in (layout.get("furniture") or []):
        t = str(f.get("type", ""))
        if not any(t.startswith(s) for s in SEAT_TYPES):
            continue
        seats.append({"id": f.get("uid") or (t + "-" + str(f.get("col")) + "-" + str(f.get("row"))),
                      "col": int(f.get("col", 0)), "row": int(f.get("row", 0)), "type": t})
    return seats
