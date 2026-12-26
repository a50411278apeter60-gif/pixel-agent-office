#!/usr/bin/env python3
"""build_theme_packs.py — 7가지 테마의 '완벽한 사무실' 레이아웃 + 텍스쳐 팩 생성기.

산출물(themes_out/<테마>/):
  layout.json          오피스 레이아웃(21×22, 타일·가구·구역·타일색)
  theme.json           테마 메타(이름·색·설명)
  characters.json      테마 캐릭터 룩(이름/역할 유지, 옷·머리 색만 변경)
  assets/<id>/manifest.json + <id>.png   테마 전용 가구 텍스쳐(임포트용)
  preview.png          실제 가구 스프라이트로 합성한 미리보기
  README.txt           넣는 방법
"""
from __future__ import annotations

import colorsys
import json
import math
import pathlib
import random
import sys

from PIL import Image, ImageDraw

ROOT = pathlib.Path(__file__).resolve().parent
WEB = ROOT / "web"
CATALOG = json.loads((WEB / "assets" / "furniture-catalog.json").read_text("utf-8"))
CAT = {c["id"]: c for c in CATALOG}
OUT = ROOT / "themes_out"
COLS, ROWS = 21, 22
VOID, WALL = 255, 0


# ── 색 유틸 ────────────────────────────────────────────────────────────────
def hsv_to_rgb(h: float, s: float, v: float) -> tuple[int, int, int]:
    r, g, b = colorsys.hsv_to_rgb((h % 360) / 360.0, max(0.0, min(1.0, s)), max(0.0, min(1.0, v)))
    return int(r * 255), int(g * 255), int(b * 255)


def tile_color_rgb(cv: dict | None) -> tuple[int, int, int]:
    """ColorValue{h,s,b,c} → RGB (b는 밝기 -100..100, c는 대비)."""
    if not cv:
        return (208, 200, 186)
    h = float(cv.get("h", 0))
    s = max(0.0, min(100.0, float(cv.get("s", 20)))) / 100.0
    b = max(-100.0, min(100.0, float(cv.get("b", 0))))
    c = max(-100.0, min(100.0, float(cv.get("c", 0))))
    v = max(0.0, min(1.0, (50.0 + b / 2.0) / 100.0))
    r, g, bl = hsv_to_rgb(h, s, v)
    if c:  # 대비: 중간값 기준으로 밀거나 당긴다
        k = 1.0 + (c / 100.0)
        r = int(max(0, min(255, 128 + (r - 128) * k)))
        g = int(max(0, min(255, 128 + (g - 128) * k)))
        bl = int(max(0, min(255, 128 + (bl - 128) * k)))
    return r, g, bl


# ── 레이아웃 빌더 ─────────────────────────────────────────────────────────
class Layout:
    def __init__(self, floor_tile: int = 1):
        self.tiles = [VOID] * (COLS * ROWS)
        self.colors: list[dict | None] = [None] * (COLS * ROWS)
        self.furniture: list[dict] = []
        self.areas: list[dict] = []
        self._used: set[tuple[int, int]] = set()
        self._seq = 0
        self.floor_tile = floor_tile

    # 방(바닥) 채우기 — 벽은 테두리
    def room(self, c0: int, r0: int, c1: int, r1: int, tile: int, color: dict | None) -> None:
        for r in range(r0, r1 + 1):
            for c in range(c0, c1 + 1):
                if 0 <= c < COLS and 0 <= r < ROWS:
                    i = r * COLS + c
                    self.tiles[i] = tile
                    self.colors[i] = dict(color) if color else None

    def wall(self, c0: int, r0: int, c1: int, r1: int) -> None:
        for r in range(r0, r1 + 1):
            for c in range(c0, c1 + 1):
                if 0 <= c < COLS and 0 <= r < ROWS:
                    i = r * COLS + c
                    self.tiles[i] = WALL
                    self.colors[i] = None
                    self._used.add((c, r))

    def area(self, label: str, color: str) -> None:
        self.areas.append({"label": label, "color": color})

    def free(self, c: int, r: int, w: int, h: int) -> bool:
        for rr in range(r, r + h):
            for cc in range(c, c + w):
                if not (0 <= cc < COLS and 0 <= rr < ROWS):
                    return False
                if self.tiles[rr * COLS + cc] in (VOID, WALL):
                    return False
                if (cc, rr) in self._used:
                    return False
        return True

    def put(self, type_id: str, c: int, r: int, flip: bool = False) -> bool:
        meta = CAT.get(type_id)
        if meta is None:
            return False
        w = int(meta.get("footprintW") or 1)
        h = int(meta.get("footprintH") or 1)
        if not self.free(c, r, w, h):
            return False
        for rr in range(r, r + h):
            for cc in range(c, c + w):
                self._used.add((cc, rr))
        self._seq += 1
        self.furniture.append({"uid": "t%03d-%s" % (self._seq, type_id.lower().replace("_", "")[:6]),
                               "type": type_id, "col": c, "row": r})
        return True

    def to_dict(self) -> dict:
        return {
            "version": 1,
            "cols": COLS, "rows": ROWS, "layoutRevision": 1,
            "tiles": self.tiles,
            "tileColors": self.colors,
            "furniture": self.furniture,
            "areas": self.areas,
            "areaTiles": [],
        }


def workstation(L: Layout, c: int, r: int) -> None:
    """책상+PC+의자 한 자리(좌석이 실제로 생기는 배치)."""
    L.put("DESK_FRONT", c, r)
    L.put("PC_FRONT_OFF", c, r - 1)          # 책상 위 모니터
    L.put("WOODEN_CHAIR_SIDE", c, r + 1)     # 앉는 의자


def base_office(L: Layout, pal: dict) -> None:
    """모든 테마 공통 골격: 사무 공간·회의실·탕비실·라운지·접수."""
    floor = pal["floor"]
    L.wall(0, 0, COLS - 1, 0)
    L.wall(0, ROWS - 1, COLS - 1, ROWS - 1)
    L.wall(0, 0, 0, ROWS - 1)
    L.wall(COLS - 1, 0, COLS - 1, ROWS - 1)

    # 1) 오픈 오피스(좌) — 8자리 워크스테이션
    L.room(1, 1, 9, 8, pal.get("floor_a", 1), floor)
    for c in (2, 6):
        for r in (3, 6):
            workstation(L, c, r)

    # 2) 회의실(우) — 긴 탁자 + 의자 + 벽면 그림
    L.room(11, 1, 19, 7, pal.get("floor_b", 4), pal.get("floor_b_color", floor))
    for c in (13, 15, 17):
        L.put("TABLE_FRONT", c, 4)
    for c in (13, 15, 17):
        L.put("WOODEN_CHAIR_SIDE", c, 3)
        L.put("WOODEN_CHAIR_SIDE", c, 5)
    L.put("LARGE_PAINTING", 14, 1)
    L.put("PLANT", 18, 1)
    L.put("CLOCK", 12, 1)
    L.area("회의실", pal["area_meeting"])

    # 3) 탕비실(좌하) — 커피·정수기 자리·테이블
    L.room(1, 10, 6, 15, pal.get("floor_c", 7), pal.get("floor_c_color", floor))
    L.put("SMALL_TABLE_FRONT", 2, 11)
    L.put("COFFEE", 2, 12)
    L.put("BIN", 5, 11)
    L.put("PLANT_2", 5, 14)
    L.area("탕비실", pal["area_kitchen"])

    # 4) 라운지(중앙하) — 소파·커피테이블·책장
    L.room(7, 10, 14, 15, pal.get("floor_d", 9), pal.get("floor_d_color", floor))
    L.put("SOFA_BACK", 8, 11)
    L.put("SOFA_SIDE", 7, 12)
    L.put("COFFEE_TABLE", 10, 13)
    L.put("SOFA_FRONT", 11, 15)
    L.put("DOUBLE_BOOKSHELF", 13, 11)
    L.put("PLANT", 7, 14)
    L.area("라운지", pal["area_lounge"])

    # 5) 아래쪽 오픈 오피스(우하) — 4자리 + 복합기 자리
    L.room(15, 9, 19, 15, pal.get("floor_a", 1), floor)
    for r in (10, 13):
        workstation(L, 16, r)
    L.put("DOUBLE_BOOKSHELF", 18, 14)
    L.put("BIN", 18, 12)

    # 6) 아래 띠: 복도 + 접수 데스크
    L.room(1, 17, 19, 20, pal.get("floor_a", 1), floor)
    L.put("DESK_FRONT", 3, 18)
    L.put("WOODEN_CHAIR_SIDE", 3, 19)
    L.put("PLANT", 1, 17)
    L.put("CUSHIONED_BENCH", 8, 18)
    L.put("SMALL_PAINTING", 12, 17)
    L.put("PLANT_2", 17, 17)
    L.put("BIN", 19, 20)
    L.area("접수", pal["area_reception"])



# ── 원본 오피스를 그대로 쓰고 테마만 입힌다 ───────────────────────────────
DEFAULT_LAYOUT = json.loads((WEB / "assets" / "default-layout-1.json").read_text("utf-8"))


def theme_layout(th: dict) -> dict:
    """원본(검증된) 사무실 배치를 복사해 바닥 색·구역·장식만 테마에 맞게 바꾼다."""
    L = json.loads(json.dumps(DEFAULT_LAYOUT))
    pal = th["pal"]
    group = {1: pal.get("floor"), 4: pal.get("floor_b_color", pal.get("floor")),
             7: pal.get("floor_c_color", pal.get("floor")), 9: pal.get("floor_d_color", pal.get("floor"))}
    L["tileColors"] = [dict(group[t]) if t in group and group[t] else None for t in L["tiles"]]
    L["areas"] = [{"label": "오픈 오피스", "color": pal.get("area_office", "#4a90d9")},
                  {"label": "라운지", "color": pal.get("area_lounge", "#d98a4a")}]
    if not L.get("areaTiles") or len(L["areaTiles"]) != len(L["tiles"]):
        L["areaTiles"] = [None] * len(L["tiles"])
    occ = set()
    for f in L["furniture"]:
        m = CAT.get(f["type"])
        if not m:
            continue
        for rr in range(f["row"], f["row"] + int(m["footprintH"])):
            for cc in range(f["col"], f["col"] + int(m["footprintW"])):
                occ.add((cc, rr))
    seq = len(L["furniture"])
    placed = 0
    for (tid, c, r) in th.get("decor", []):
        m = CAT.get(tid)
        if not m:
            continue
        w, h = int(m["footprintW"]), int(m["footprintH"])
        cells = [(cc, rr) for rr in range(r, r + h) for cc in range(c, c + w)]
        if any(cc < 0 or cc >= L["cols"] or rr < 0 or rr >= L["rows"]
               or L["tiles"][rr * L["cols"] + cc] == VOID for cc, rr in cells):
            continue
        if any(x in occ for x in cells):
            continue
        seq += 1
        L["furniture"].append({"uid": "t%03d-%s" % (seq, tid.lower().replace("_", "")[:6]),
                               "type": tid, "col": c, "row": r})
        occ.update(cells)
        placed += 1
    L["_decor_placed"] = placed
    return L


# ── 테마 정의 ─────────────────────────────────────────────────────────────
def C(h, s, b, c=0):
    return {"h": h, "s": s, "b": b, "c": c}


THEMES = [
    {
        "key": "office", "name": "일반 사무실",
        "desc": "따뜻한 우드 바닥과 베이지 벽, 초록 화분이 있는 기본 오피스",
        "pal": {
            "floor": C(35, 28, 16), "floor_b_color": C(30, 20, 8), "floor_c_color": C(200, 12, 6),
            "floor_d_color": C(45, 30, 10),
            "area_office": "#4a90d9", "area_meeting": "#4a90d9", "area_kitchen": "#d98a4a",
            "area_lounge": "#63b37a", "area_reception": "#9b7ad9",
        },
        "decor": [("PLANT", 11, 10), ("PLANT_2", 18, 10), ("SMALL_PAINTING_2", 6, 9), ("CLOCK", 12, 9), ("CUSHIONED_BENCH", 15, 15)],
        "looks": {"shirt": "#4a90d9", "hair": "#3b2a1e", "accessory": "none"},
        "items": [("plant_big", "큰 화분", 1, 1), ("whiteboard", "화이트보드", 2, 1)],
    },
    {
        "key": "avengers", "name": "어벤져스",
        "desc": "어벤져스 타워 브리핑룸: 강철 바닥, 팀 엠블럼, 방패와 묠니르 진열",
        "pal": {
            "floor": C(210, 10, -6, 12), "floor_b_color": C(205, 18, -12, 18),
            "floor_c_color": C(20, 12, -8), "floor_d_color": C(215, 16, -4, 8),
            "area_office": "#2b6cb0", "area_meeting": "#2b6cb0", "area_kitchen": "#8a6d3b",
            "area_lounge": "#b03a3a", "area_reception": "#2f855a",
        },
        "decor": [("LARGE_PAINTING", 3, 9), ("LARGE_PAINTING", 15, 9), ("HANGING_PLANT", 11, 9), ("PLANT", 1, 19), ("PLANT_2", 19, 19)],
        "looks": {"shirt": "#c0392b", "hair": "#1b1b1f", "accessory": "cap"},
        "items": [("shield", "캡틴 방패", 1, 1), ("mjolnir", "묠니르", 1, 1), ("arc_case", "아크 리액터", 1, 1)],
    },
    {
        "key": "christmas", "name": "크리스마스",
        "desc": "크리스마스트리와 선물, 벽난로, 빨강·초록 리본으로 꾸민 오피스",
        "pal": {
            "floor": C(150, 14, 6), "floor_b_color": C(0, 26, 4), "floor_c_color": C(140, 18, 2),
            "floor_d_color": C(350, 22, 8),
            "area_office": "#c0392b", "area_meeting": "#c0392b", "area_kitchen": "#2f855a",
            "area_lounge": "#e0a800", "area_reception": "#b03a3a",
        },
        "decor": [("PLANT_2", 2, 10), ("PLANT", 17, 10), ("SMALL_PAINTING", 8, 9), ("SMALL_PAINTING_2", 16, 9), ("CUSHIONED_BENCH", 6, 16), ("BIN", 19, 20)],
        "looks": {"shirt": "#c0392b", "hair": "#6b3f1d", "accessory": "santa"},
        "items": [("xmas_tree", "크리스마스트리", 1, 2), ("gift_box", "선물 상자", 1, 1),
                  ("wreath", "리스", 1, 1), ("fireplace", "벽난로", 2, 1)],
    },
    {
        "key": "ironman", "name": "아이언맨",
        "desc": "말리부 저택 작업실: 붉은 금속 패널, 아크 리액터 조명, 홀로그램 데스크",
        "pal": {
            "floor": C(8, 30, -10, 16), "floor_b_color": C(45, 55, 2, 20),
            "floor_c_color": C(20, 40, -6), "floor_d_color": C(0, 35, -4, 12),
            "area_office": "#b7791f", "area_meeting": "#b7791f", "area_kitchen": "#9c4221",
            "area_lounge": "#c53030", "area_reception": "#b7791f",
        },
        "decor": [("LARGE_PAINTING", 5, 9), ("CLOCK", 13, 9), ("SMALL_TABLE_SIDE", 12, 13), ("PLANT", 1, 19), ("BIN", 19, 20)],
        "looks": {"shirt": "#b7791f", "hair": "#1a1a1a", "accessory": "glasses"},
        "items": [("arc_reactor", "아크 리액터", 1, 1), ("iron_helmet", "아이언맨 헬멧", 1, 1),
                  ("hologram", "홀로그램 패널", 2, 1)],
    },
    {
        "key": "spiderman", "name": "스파이더맨",
        "desc": "뉴욕 스카이라인 뷰, 거미줄 벽화, 파란 조명의 히어로 오피스",
        "pal": {
            "floor": C(220, 24, -8, 14), "floor_b_color": C(0, 40, -4, 16),
            "floor_c_color": C(210, 20, -2), "floor_d_color": C(230, 28, -10, 18),
            "area_office": "#2b6cb0", "area_meeting": "#2b6cb0", "area_kitchen": "#2c5282",
            "area_lounge": "#c53030", "area_reception": "#2b6cb0",
        },
        "decor": [("LARGE_PAINTING", 9, 9), ("SMALL_PAINTING_2", 17, 9), ("HANGING_PLANT", 1, 9), ("PLANT_2", 18, 10), ("CUSHIONED_BENCH", 4, 16)],
        "looks": {"shirt": "#c53030", "hair": "#20232a", "accessory": "mask"},
        "items": [("web_wall", "거미줄 벽화", 2, 1), ("spider_mask", "스파이더 마스크", 1, 1),
                  ("skyline", "스카이라인 창", 3, 1)],
    },
    {
        "key": "ocean", "name": "바다속 호텔",
        "desc": "유리 돔 리조트: 물결 바닥, 산호·조개 소파, 푸른 조명과 수족관",
        "pal": {
            "floor": C(190, 26, 4, 10), "floor_b_color": C(200, 34, -2, 16),
            "floor_c_color": C(180, 22, 8), "floor_d_color": C(205, 30, 0, 12),
            "area_office": "#2c7a7b", "area_meeting": "#2c7a7b", "area_kitchen": "#2b6cb0",
            "area_lounge": "#38a169", "area_reception": "#4299e1",
        },
        "decor": [("PLANT", 3, 10), ("PLANT_2", 16, 10), ("HANGING_PLANT", 8, 9), ("CUSHIONED_BENCH", 12, 16), ("BIN", 19, 20)],
        "looks": {"shirt": "#38a169", "hair": "#0f3d4a", "accessory": "none"},
        "items": [("aquarium", "수족관", 3, 1), ("coral", "산호", 1, 1), ("shell_chair", "조개 의자", 1, 1),
                  ("bubble_lamp", "거품 조명", 1, 1)],
    },
    {
        "key": "airplane", "name": "비행기",
        "desc": "기내 오피스: 창가 좌석, 카펫 통로, 구명조끼함과 기내 카트",
        "pal": {
            "floor": C(210, 14, 2, 8), "floor_b_color": C(205, 18, -4, 10),
            "floor_c_color": C(215, 12, 4), "floor_d_color": C(210, 16, -2, 10),
            "area_office": "#4a5568", "area_meeting": "#4a5568", "area_kitchen": "#718096",
            "area_lounge": "#2b6cb0", "area_reception": "#4a5568",
        },
        "decor": [("SMALL_PAINTING", 4, 9), ("SMALL_PAINTING_2", 12, 9), ("CLOCK", 18, 9), ("CUSHIONED_BENCH", 9, 15), ("PLANT", 1, 19)],
        "looks": {"shirt": "#2b6cb0", "hair": "#1b1b1f", "accessory": "scarf"},
        "items": [("plane_window", "기내 창", 1, 1), ("trolley", "기내 카트", 1, 1),
                  ("lifevest", "구명조끼함", 1, 1)],
    },
]


# ── 테마 전용 텍스쳐(가구 PNG) ────────────────────────────────────────────
def px(size: int = 16) -> Image.Image:
    return Image.new("RGBA", (size, size), (0, 0, 0, 0))


def draw_item(key: str, w: int, h: int) -> Image.Image:
    """테마 전용 가구 픽셀아트(16px 격자). 너무 복잡하지 않게, 알아보게."""
    W, H = 16 * w, 16 * h
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)

    def rect(x0, y0, x1, y1, fill, outline=None):
        d.rectangle([x0, y0, x1, y1], fill=fill, outline=outline)

    if key == "plant_big":
        rect(5, 9, 10, 15, (150, 111, 51), (96, 70, 32))
        for cx, cy, r in ((4, 6, 4), (8, 4, 5), (11, 7, 4), (8, 9, 4)):
            d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(58, 140, 78), outline=(38, 100, 56))
    elif key == "whiteboard":
        rect(0, 2, 31, 12, (246, 248, 250), (180, 186, 196))
        for i, y in enumerate((5, 7, 9)):
            d.line([3, y, 22 - i * 4, y], fill=(120, 140, 190))
        rect(0, 12, 31, 13, (170, 176, 186))
    elif key == "shield":
        for i in range(7):
            r = 7 - i
            col = [(178, 34, 52), (246, 248, 250), (44, 82, 160)][i % 3]
            d.ellipse([8 - r, 8 - r, 8 + r, 8 + r], fill=col)
        d.ellipse([6, 6, 10, 10], fill=(246, 248, 250))
    elif key == "mjolnir":
        rect(4, 2, 11, 7, (150, 156, 166), (96, 100, 108))
        rect(7, 7, 8, 14, (120, 84, 44), (78, 54, 28))
    elif key == "arc_case":
        rect(2, 3, 13, 14, (40, 44, 52), (20, 22, 28))
        d.ellipse([5, 6, 10, 11], fill=(120, 230, 255), outline=(60, 160, 200))
        d.ellipse([7, 8, 8, 9], fill=(255, 255, 255))
    elif key == "xmas_tree":
        rect(6, 14, 9, 15, (120, 84, 44))
        for i, (y0, y1, half) in enumerate(((4, 8, 6), (7, 11, 5), (10, 14, 4))):
            d.polygon([(8, y0), (8 - half, y1), (8 + half, y1)], fill=(34, 110, 60))
        for (cx, cy) in ((6, 9), (10, 8), (8, 12), (5, 12), (11, 12)):
            rect(cx, cy, cx + 1, cy + 1, (250, 210, 80))
        rect(7, 1, 8, 2, (250, 210, 80))
    elif key == "gift_box":
        rect(3, 6, 12, 14, (200, 40, 40), (140, 24, 24))
        rect(3, 6, 12, 8, (240, 240, 240))
        rect(7, 6, 8, 14, (250, 210, 80))
        d.arc([4, 2, 8, 6], 200, 340, fill=(250, 210, 80))
        d.arc([8, 2, 12, 6], 200, 340, fill=(250, 210, 80))
    elif key == "wreath":
        d.ellipse([1, 1, 14, 14], outline=(34, 110, 60), width=3)
        for (cx, cy) in ((4, 3), (11, 4), (3, 11), (11, 11), (8, 13)):
            rect(cx, cy, cx + 1, cy + 1, (200, 40, 40))
        rect(7, 7, 8, 8, (250, 210, 80))
    elif key == "fireplace":
        rect(0, 6, 31, 15, (110, 74, 48), (70, 46, 28))
        rect(4, 9, 27, 15, (30, 26, 26))
        for x in range(6, 26, 3):
            d.polygon([(x, 15), (x + 2, 10), (x + 4, 15)], fill=(240, 140, 40))
        rect(0, 4, 31, 6, (150, 150, 150))
    elif key == "arc_reactor":
        d.ellipse([1, 1, 14, 14], fill=(180, 240, 255), outline=(80, 180, 220))
        d.ellipse([4, 4, 11, 11], fill=(255, 255, 255))
        d.ellipse([6, 6, 9, 9], fill=(120, 200, 255))
    elif key == "iron_helmet":
        rect(3, 3, 12, 13, (178, 34, 34), (120, 20, 20))
        rect(5, 6, 6, 8, (250, 210, 80))
        rect(9, 6, 10, 8, (250, 210, 80))
        rect(6, 10, 9, 11, (250, 210, 80))
    elif key == "hologram":
        for i in range(5):
            y = 3 + i * 2
            d.line([1, y, 30 - i * 2, y], fill=(90, 200, 255, 200))
        rect(0, 0, 31, 1, (60, 150, 210))
    elif key == "web_wall":
        for i in range(0, 32, 6):
            d.line([i, 0, 16, 15], fill=(230, 236, 245))
            d.line([i, 15, 16, 0], fill=(230, 236, 245))
        for r in (4, 8, 12):
            d.ellipse([16 - r, 8 - r, 16 + r, 8 + r], outline=(200, 210, 225))
    elif key == "spider_mask":
        d.ellipse([1, 1, 14, 14], fill=(190, 30, 45), outline=(120, 16, 26))
        d.ellipse([4, 5, 7, 9], fill=(250, 250, 250))
        d.ellipse([9, 5, 12, 9], fill=(250, 250, 250))
        for i in range(3):
            d.line([8, 1 + i * 2, 8, 4], fill=(60, 60, 60))
    elif key == "skyline":
        rect(0, 0, 47, 15, (28, 36, 60))
        for x in range(0, 48, 6):
            hgt = 6 + (x % 5)
            rect(x + 1, 15 - hgt, x + 5, 15, (60, 76, 110))
            for wy in range(15 - hgt + 2, 14, 3):
                rect(x + 2, wy, x + 3, wy + 1, (250, 220, 120))
    elif key == "aquarium":
        rect(0, 2, 47, 14, (30, 90, 130), (20, 60, 90))
        for x in range(2, 46, 5):
            d.ellipse([x, 6 + (x % 4), x + 3, 10 + (x % 4)], fill=(240, 180, 60))
        for x in range(3, 44, 7):
            d.line([x, 13, x + 1, 10], fill=(60, 160, 90))
    elif key == "coral":
        for (x, col) in ((3, (230, 90, 120)), (8, (250, 150, 90)), (12, (200, 80, 160))):
            d.line([x, 15, x, 8], fill=col, width=2)
            d.line([x, 10, x - 3, 6], fill=col, width=2)
            d.line([x, 11, x + 3, 7], fill=col, width=2)
    elif key == "shell_chair":
        d.ellipse([1, 3, 14, 14], fill=(250, 226, 200), outline=(200, 170, 140))
        for i in range(4):
            d.arc([2 + i, 4 + i, 13 - i, 13 - i], 200, 340, fill=(210, 180, 150))
    elif key == "bubble_lamp":
        rect(7, 8, 8, 15, (120, 160, 190))
        d.ellipse([2, 1, 13, 10], fill=(160, 230, 255), outline=(90, 170, 210))
    elif key == "plane_window":
        d.ellipse([1, 2, 14, 13], fill=(150, 210, 245), outline=(120, 130, 150), width=2)
        d.ellipse([5, 6, 9, 10], fill=(255, 255, 255))
    elif key == "trolley":
        rect(2, 5, 13, 12, (200, 206, 214), (140, 146, 156))
        rect(2, 5, 13, 7, (120, 160, 200))
        d.ellipse([3, 12, 5, 14], fill=(60, 60, 60))
        d.ellipse([10, 12, 12, 14], fill=(60, 60, 60))
    elif key == "lifevest":
        rect(1, 4, 14, 12, (250, 180, 40), (190, 130, 20))
        rect(4, 4, 5, 12, (250, 250, 250))
        rect(10, 4, 11, 12, (250, 250, 250))
    else:  # 알 수 없는 키 — 체크무늬 상자
        rect(1, 1, W - 2, H - 2, (200, 200, 200), (120, 120, 120))
    return im


# ── 미리보기 렌더 ─────────────────────────────────────────────────────────
def sprite_path(type_id: str) -> pathlib.Path | None:
    meta = CAT.get(type_id)
    if not meta:
        return None
    p = WEB / "assets" / meta["furniturePath"]
    return p if p.exists() else None


def render_preview(layout: dict, theme_name: str, out: pathlib.Path, scale: int = 3) -> None:
    T = 16
    img = Image.new("RGBA", (COLS * T, ROWS * T), (18, 18, 28, 255))
    d = ImageDraw.Draw(img)
    for r in range(ROWS):
        for c in range(COLS):
            i = r * COLS + c
            t = layout["tiles"][i]
            x, y = c * T, r * T
            if t == VOID:
                continue
            if t == WALL:
                d.rectangle([x, y, x + T - 1, y + T - 1], fill=(58, 58, 74))
                d.rectangle([x, y + T - 4, x + T - 1, y + T - 1], fill=(44, 44, 58))
            else:
                col = tile_color_rgb(layout["tileColors"][i])
                d.rectangle([x, y, x + T - 1, y + T - 1], fill=col)
                d.rectangle([x, y, x + T - 1, y + T - 1], outline=(max(0, col[0] - 14), max(0, col[1] - 14), max(0, col[2] - 14)))
    for f in sorted(layout["furniture"], key=lambda f: (f["row"], f["col"])):
        sp = sprite_path(f["type"])
        if sp is None:
            continue
        try:
            s = Image.open(sp).convert("RGBA")
        except Exception:
            continue
        img.alpha_composite(s, (f["col"] * T, f["row"] * T))
    img = img.resize((img.width * scale, img.height * scale), Image.NEAREST)
    d2 = ImageDraw.Draw(img)
    d2.text((8, 6), theme_name, fill=(255, 240, 200))
    img.save(out)


# ── 캐릭터 룩 ─────────────────────────────────────────────────────────────
def themed_profiles(look: dict) -> list[dict]:
    src = json.loads((ROOT / "data" / "character_profiles.json").read_text("utf-8"))
    profiles = src if isinstance(src, list) else src.get("profiles", [])
    out = []
    for p in profiles:
        q = dict(p)
        # 원본 룩 필드가 있으면 테마 색으로 바꾼다(없으면 그대로)
        for k_src, k_dst in (("shirt", "shirt"), ("hair", "hair"), ("skin", "skin")):
            if k_dst in q and k_src in look:
                q[k_dst] = look[k_src]
        if "accessory" in q and look.get("accessory"):
            q["accessory"] = look["accessory"]
        q.setdefault("theme", look.get("theme", ""))
        out.append(q)
    return out


# ── 메인 ──────────────────────────────────────────────────────────────────
def main() -> int:
    OUT.mkdir(exist_ok=True)
    summary = []
    for th in THEMES:
        layout = theme_layout(th)
        layout.pop("_decor_placed", None)
        folder = OUT / th["key"]
        (folder / "assets").mkdir(parents=True, exist_ok=True)
        (folder / "layout.json").write_text(json.dumps(layout, ensure_ascii=False), "utf-8")
        (folder / "theme.json").write_text(json.dumps(
            {"key": th["key"], "name": th["name"], "desc": th["desc"],
             "areas": [a["label"] for a in layout["areas"]],
             "furniture": len(layout["furniture"])}, ensure_ascii=False, indent=2), "utf-8")
        (folder / "characters.json").write_text(json.dumps(
            themed_profiles({**th["looks"], "theme": th["key"]}), ensure_ascii=False, indent=2), "utf-8")
        # 테마 전용 가구 PNG + manifest
        for (key, label, w, h) in th["items"]:
            d = folder / "assets" / key
            d.mkdir(parents=True, exist_ok=True)
            draw_item(key, w, h).save(d / (key + ".png"))
            (d / "manifest.json").write_text(json.dumps(
                {"id": key, "name": label, "width": w, "height": h}, ensure_ascii=False), "utf-8")
        render_preview(layout, th["name"], folder / "preview.png")
        (folder / "README.txt").write_text(
            "%s — %s\n\n"
            "1) 이 폴더의 assets 폴더를 앱의 [외부 에셋]에서 가져오면 테마 가구가 추가됩니다.\n"
            "2) layout.json 을 [외부 에셋]에서 가져오면 사무실 배치가 이 테마로 바뀝니다.\n"
            "3) characters.json 은 캐릭터 룩(옷/머리/액세서리) 값입니다. 설정의 캐릭터 편집기에서 같은 값으로 맞출 수 있습니다.\n"
            "4) preview.png 는 실제 가구 스프라이트로 합성한 미리보기입니다.\n"
            % (th["name"], th["desc"]), "utf-8")
        summary.append((th["name"], len(layout["furniture"]), len(layout["areas"]),
                        sum(1 for t in layout["tiles"] if t not in (VOID, WALL))))
    print("%-12s 가구  구역  바닥칸" % "테마")
    for name, f, a, fl in summary:
        print("%-12s %4d  %4d  %5d" % (name, f, a, fl))
    print("생성 위치:", OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
