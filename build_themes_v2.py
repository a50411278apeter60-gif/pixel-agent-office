#!/usr/bin/env python3
"""build_themes_v2.py — 테마 사무실 v2: '느낌'이 나도록 다시 만든다.

v1의 문제: 기본 사무실 배치에 바닥 색만 살짝 바꿔서 테마가 구분되지 않았다.
v2는 세 가지를 동시에 바꾼다.
  1) 바닥·벽 색을 테마별로 강하게(채도·명도·대비를 크게) 주고, 방마다 패턴 타일을 다르게 쓴다.
  2) 기본 가구 스프라이트(책상·의자·모니터·소파·책장…)를 테마 색으로 다시 칠한 팩을 만든다.
     같은 id 를 쓰므로 팩을 가져오면 사무실 가구 전체가 그 테마 색으로 바뀐다.
  3) 테마 전용 소품(트리·아크 리액터·수족관·해적 통·밀짚모자…)을 레이아웃에 실제로 배치한다.
"""
from __future__ import annotations

import colorsys
import json
import pathlib
import shutil
import sys

from PIL import Image, ImageDraw, ImageEnhance

ROOT = pathlib.Path(__file__).resolve().parent
WEB = ROOT / "web"
OUT = ROOT / "themes_v2"
CATALOG = json.loads((WEB / "assets" / "furniture-catalog.json").read_text("utf-8"))
CAT = {c["id"]: c for c in CATALOG}
DEFAULT = json.loads((WEB / "assets" / "default-layout-1.json").read_text("utf-8"))
COLS, ROWS, VOID = 21, 22, 255


def C(h, s, b, c=0):
    return {"h": h, "s": s, "b": b, "c": c}


# ── 테마 정의 ──────────────────────────────────────────────────────────────
THEMES = [
    {
        "key": "onepiece", "name": "원피스",
        "desc": "밀짚모자 해적단의 갑판 사무실: 나무 판자 바닥, 바다색 벽, 통·돛·밀짚모자 소품",
        "tint": {"hue": 28, "sat": 1.25, "val": 1.05},
        "tiles": {1: 1, 4: 4, 7: 7, 9: 9},
        "colors": {"1": C(30, 58, 14, 10), "4": C(200, 45, 4, 16), "7": C(24, 50, 8, 8), "9": C(45, 60, 18, 12)},
        "areas": [("갑판", "#c98a3a"), ("선실", "#2f7fa8")],
        "extras": [("barrel", "통", 1, 1), ("strawhat", "밀짚모자", 1, 1), ("wheel", "조타륜", 2, 2),
                   ("wanted", "수배서", 1, 1), ("sail", "돛", 3, 2)],
        "spots": [("barrel", 18, 20), ("strawhat", 6, 20), ("wheel", 12, 17), ("wanted", 4, 9), ("sail", 8, 9)],
        "looks": {"shirt": "#c0392b", "hair": "#2b1b12", "accessory": "hat"},
    },
    {
        "key": "avengers", "name": "어벤져스",
        "desc": "어벤져스 타워 브리핑룸: 강철 회청색 바닥, 붉은 포인트, 방패·묠니르 진열",
        "tint": {"hue": 208, "sat": 0.75, "val": 0.95},
        "tiles": {1: 1, 4: 4, 7: 7, 9: 9},
        "colors": {"1": C(212, 30, -14, 22), "4": C(205, 42, -18, 26), "7": C(20, 20, -12, 18), "9": C(220, 34, -10, 20)},
        "areas": [("브리핑룸", "#2b6cb0"), ("라운지", "#b03a3a")],
        "extras": [("shield", "캡틴 방패", 1, 1), ("mjolnir", "묠니르", 1, 1), ("arc_case", "아크 리액터", 1, 1)],
        "spots": [("shield", 4, 9), ("mjolnir", 6, 9), ("arc_case", 16, 20)],
        "looks": {"shirt": "#c0392b", "hair": "#1b1b1f", "accessory": "cap"},
    },
    {
        "key": "christmas", "name": "크리스마스",
        "desc": "크리스마스 오피스: 짙은 초록·빨강 바닥, 트리·선물·벽난로·리스 소품",
        "tint": {"hue": 145, "sat": 1.1, "val": 0.98},
        "tiles": {1: 1, 4: 4, 7: 7, 9: 9},
        "colors": {"1": C(145, 48, 2, 18), "4": C(0, 52, 6, 22), "7": C(140, 40, 6, 14), "9": C(350, 46, 10, 20)},
        "areas": [("사무실", "#2f855a"), ("라운지", "#c0392b")],
        "extras": [("xmas_tree", "크리스마스트리", 1, 2), ("gift_box", "선물 상자", 1, 1),
                   ("wreath", "리스", 1, 1), ("fireplace", "벽난로", 2, 1)],
        "spots": [("xmas_tree", 2, 10), ("gift_box", 4, 10), ("wreath", 9, 9), ("fireplace", 13, 9)],
        "looks": {"shirt": "#c0392b", "hair": "#6b3f1d", "accessory": "santa"},
    },
    {
        "key": "ironman", "name": "아이언맨",
        "desc": "말리부 작업실: 검붉은 금속 바닥, 금색 조명, 아크 리액터·홀로그램·헬멧",
        "tint": {"hue": 8, "sat": 1.35, "val": 0.92},
        "tiles": {1: 1, 4: 4, 7: 7, 9: 9},
        "colors": {"1": C(8, 46, -12, 24), "4": C(44, 62, 4, 26), "7": C(20, 42, -8, 20), "9": C(0, 50, -6, 22)},
        "areas": [("작업실", "#b7791f"), ("라운지", "#c53030")],
        "extras": [("arc_reactor", "아크 리액터", 1, 1), ("iron_helmet", "아이언맨 헬멧", 1, 1),
                   ("hologram", "홀로그램 패널", 2, 1)],
        "spots": [("arc_reactor", 3, 9), ("iron_helmet", 17, 9), ("hologram", 12, 16)],
        "looks": {"shirt": "#b7791f", "hair": "#1a1a1a", "accessory": "glasses"},
    },
    {
        "key": "spiderman", "name": "스파이더맨",
        "desc": "뉴욕 히어로 오피스: 빨강·파랑 대비 바닥, 거미줄 벽화·스카이라인 창·마스크",
        "tint": {"hue": 222, "sat": 1.3, "val": 0.95},
        "tiles": {1: 1, 4: 4, 7: 7, 9: 9},
        "colors": {"1": C(222, 44, -10, 22), "4": C(0, 50, -2, 24), "7": C(210, 38, -2, 18), "9": C(232, 46, -12, 26)},
        "areas": [("사무실", "#2b6cb0"), ("라운지", "#c53030")],
        "extras": [("web_wall", "거미줄 벽화", 2, 1), ("skyline", "스카이라인 창", 3, 1),
                   ("spider_mask", "스파이더 마스크", 1, 1)],
        "spots": [("web_wall", 8, 9), ("skyline", 14, 9), ("spider_mask", 18, 20)],
        "looks": {"shirt": "#c53030", "hair": "#20232a", "accessory": "mask"},
    },
    {
        "key": "ocean", "name": "바다속 호텔",
        "desc": "유리 돔 리조트: 청록 물빛 바닥, 산호·조개 의자·수족관·거품 조명",
        "tint": {"hue": 188, "sat": 1.15, "val": 1.06},
        "tiles": {1: 1, 4: 4, 7: 7, 9: 9},
        "colors": {"1": C(190, 42, 6, 16), "4": C(200, 52, 0, 22), "7": C(178, 38, 10, 14), "9": C(205, 46, 2, 18)},
        "areas": [("리조트", "#2c7a7b"), ("라운지", "#38a169")],
        "extras": [("aquarium", "수족관", 3, 1), ("coral", "산호", 1, 1), ("shell_chair", "조개 의자", 1, 1),
                   ("bubble_lamp", "거품 조명", 1, 1)],
        "spots": [("aquarium", 12, 9), ("coral", 2, 9), ("shell_chair", 6, 20), ("bubble_lamp", 19, 20)],
        "looks": {"shirt": "#38a169", "hair": "#0f3d4a", "accessory": "none"},
    },
    {
        "key": "airplane", "name": "비행기",
        "desc": "기내 오피스: 남색 카펫 통로, 회색 캐빈, 기내 창·카트·구명조끼함",
        "tint": {"hue": 212, "sat": 0.85, "val": 1.0},
        "tiles": {1: 1, 4: 4, 7: 7, 9: 9},
        "colors": {"1": C(214, 34, 0, 16), "4": C(205, 28, -6, 14), "7": C(220, 26, 4, 12), "9": C(210, 30, -2, 16)},
        "areas": [("객실", "#4a5568"), ("라운지", "#2b6cb0")],
        "extras": [("plane_window", "기내 창", 1, 1), ("trolley", "기내 카트", 1, 1), ("lifevest", "구명조끼함", 1, 1)],
        "spots": [("plane_window", 4, 9), ("plane_window", 9, 9), ("trolley", 14, 20), ("lifevest", 17, 9)],
        "looks": {"shirt": "#2b6cb0", "hair": "#1b1b1f", "accessory": "scarf"},
    },
    {
        "key": "office", "name": "일반 사무실",
        "desc": "따뜻한 우드 바닥과 베이지 벽, 초록 화분이 있는 기본 오피스",
        "tint": {"hue": 34, "sat": 1.0, "val": 1.0},
        "tiles": {1: 1, 4: 4, 7: 7, 9: 9},
        "colors": {"1": C(35, 34, 14, 8), "4": C(30, 26, 6, 10), "7": C(200, 16, 6, 8), "9": C(45, 36, 10, 10)},
        "areas": [("오픈 오피스", "#4a90d9"), ("라운지", "#d98a4a")],
        "extras": [],
        "spots": [],
        "looks": {"shirt": "#4a90d9", "hair": "#3b2a1e", "accessory": "none"},
    },
]


# ── 스프라이트 다시 칠하기 ─────────────────────────────────────────────────
def recolor(img: Image.Image, hue: float, sat: float, val: float) -> Image.Image:
    """색조를 테마 쪽으로 돌리고 채도·밝기를 조절한다(알파 유지)."""
    img = img.convert("RGBA")
    r, g, b, a = img.split()
    hsv = Image.merge("RGB", (r, g, b)).convert("HSV")
    h, s, v = hsv.split()
    h = h.point(lambda x: int((x + hue * 255 / 360.0) % 255))
    s = s.point(lambda x: max(0, min(255, int(x * sat))))
    v = v.point(lambda x: max(0, min(255, int(x * val))))
    out = Image.merge("HSV", (h, s, v)).convert("RGB")
    out.putalpha(a)
    return out


def build_sprite_pack(theme: dict, folder: pathlib.Path) -> int:
    """기본 가구 36종을 테마 색으로 다시 칠해 같은 id 의 팩으로 만든다."""
    t = theme["tint"]
    n = 0
    for c in CATALOG:
        src = WEB / "assets" / c["furniturePath"]
        if not src.is_file():
            continue
        try:
            im = Image.open(src)
        except Exception:
            continue
        out = recolor(im, t["hue"], t["sat"], t["val"])
        d = folder / "assets" / c["id"]
        d.mkdir(parents=True, exist_ok=True)
        out.save(d / (c["id"] + ".png"))
        (d / "manifest.json").write_text(json.dumps(
            {"id": c["id"], "name": theme["name"] + " " + (c.get("name") or c["id"]),
             "width": c.get("width", 16), "height": c.get("height", 16)}, ensure_ascii=False), "utf-8")
        n += 1
    return n


# ── 테마 소품 그리기 ──────────────────────────────────────────────────────
def draw_item(key: str, w: int, h: int) -> Image.Image:
    W, H = 16 * w, 16 * h
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)

    def rect(x0, y0, x1, y1, fill, outline=None):
        d.rectangle([x0, y0, x1, y1], fill=fill, outline=outline)

    if key == "barrel":
        rect(3, 3, 12, 14, (150, 100, 52), (96, 62, 30))
        for y in (5, 9, 13):
            rect(3, y, 12, y, (110, 110, 118))
        rect(3, 3, 12, 4, (176, 124, 66))
    elif key == "strawhat":
        d.ellipse([0, 7, 15, 14], fill=(232, 196, 96), outline=(178, 142, 52))
        d.ellipse([4, 2, 11, 9], fill=(240, 208, 112), outline=(178, 142, 52))
        rect(4, 8, 11, 9, (196, 40, 40))
    elif key == "wheel":
        d.ellipse([1, 1, 30, 30], outline=(140, 96, 48), width=3)
        d.ellipse([12, 12, 19, 19], fill=(160, 112, 56))
        for a in range(0, 360, 45):
            import math
            x = 16 + int(13 * math.cos(math.radians(a)))
            y = 16 + int(13 * math.sin(math.radians(a)))
            d.line([16, 16, x, y], fill=(140, 96, 48), width=2)
    elif key == "wanted":
        rect(1, 2, 14, 15, (226, 208, 168), (150, 132, 96))
        rect(3, 4, 12, 9, (200, 176, 140))
        for y in (10, 12, 14):
            rect(3, y, 12, y, (120, 96, 64))
    elif key == "sail":
        rect(0, 0, 47, 31, (250, 248, 240), (200, 196, 180))
        d.ellipse([14, 6, 34, 26], outline=(196, 40, 40), width=3)
        rect(23, 4, 25, 28, (196, 40, 40))
    elif key == "xmas_tree":
        rect(6, 26, 9, 31, (120, 84, 44))
        for (y0, y1, half) in ((6, 14, 7), (11, 21, 6), (17, 27, 5)):
            d.polygon([(8, y0), (8 - half, y1), (8 + half, y1)], fill=(26, 104, 56))
        for (cx, cy) in ((5, 15), (11, 13), (7, 21), (4, 23), (12, 22)):
            rect(cx, cy, cx + 1, cy + 1, (250, 210, 80))
        rect(7, 2, 8, 4, (250, 210, 80))
    elif key == "gift_box":
        rect(2, 6, 13, 15, (200, 40, 40), (140, 24, 24))
        rect(2, 6, 13, 8, (240, 240, 240))
        rect(7, 6, 8, 15, (250, 210, 80))
    elif key == "wreath":
        d.ellipse([1, 1, 14, 14], outline=(26, 104, 56), width=3)
        for (cx, cy) in ((4, 3), (11, 4), (3, 11), (11, 11), (8, 13)):
            rect(cx, cy, cx + 1, cy + 1, (200, 40, 40))
    elif key == "fireplace":
        rect(0, 4, 31, 15, (96, 62, 40), (60, 38, 24))
        rect(4, 7, 27, 15, (24, 20, 20))
        for x in range(6, 26, 3):
            d.polygon([(x, 15), (x + 2, 9), (x + 4, 15)], fill=(240, 140, 40))
        rect(0, 2, 31, 4, (150, 150, 150))
    elif key == "shield":
        for i in range(7):
            r = 7 - i
            col = [(178, 34, 52), (246, 248, 250), (44, 82, 160)][i % 3]
            d.ellipse([8 - r, 8 - r, 8 + r, 8 + r], fill=col)
    elif key == "mjolnir":
        rect(4, 2, 11, 7, (150, 156, 166), (96, 100, 108))
        rect(7, 7, 8, 14, (120, 84, 44), (78, 54, 28))
    elif key == "arc_case":
        rect(2, 3, 13, 14, (40, 44, 52), (20, 22, 28))
        d.ellipse([5, 6, 10, 11], fill=(120, 230, 255), outline=(60, 160, 200))
    elif key == "arc_reactor":
        d.ellipse([1, 1, 14, 14], fill=(190, 244, 255), outline=(80, 180, 220))
        d.ellipse([4, 4, 11, 11], fill=(255, 255, 255))
    elif key == "iron_helmet":
        rect(3, 3, 12, 13, (178, 34, 34), (120, 20, 20))
        rect(5, 6, 6, 8, (250, 210, 80))
        rect(9, 6, 10, 8, (250, 210, 80))
    elif key == "hologram":
        for i in range(5):
            y = 3 + i * 2
            d.line([1, y, 30 - i * 2, y], fill=(90, 200, 255))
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
    else:
        rect(1, 1, W - 2, H - 2, (200, 200, 200), (120, 120, 120))
    return im


# ── 레이아웃 ──────────────────────────────────────────────────────────────
def themed_layout(theme: dict) -> dict:
    L = json.loads(json.dumps(DEFAULT))
    cols = L["cols"]
    pal = theme["colors"]
    L["tiles"] = [theme["tiles"].get(t, t) if t not in (0, VOID) else t for t in L["tiles"]]
    L["tileColors"] = [dict(pal[str(t)]) if str(t) in pal else None for t in L["tiles"]]
    L["areas"] = [{"label": a[0], "color": a[1]} for a in theme["areas"]]
    if not L.get("areaTiles") or len(L["areaTiles"]) != len(L["tiles"]):
        L["areaTiles"] = [None] * len(L["tiles"])
    # 소품 배치(자유 칸에만)
    occ = set()
    for f in L["furniture"]:
        m = CAT.get(f["type"])
        if not m:
            continue
        for rr in range(f["row"], f["row"] + int(m.get("footprintH", 1))):
            for cc in range(f["col"], f["col"] + int(m.get("footprintW", 1))):
                occ.add((cc, rr))
    seq = len(L["furniture"])
    for (key, c, r) in theme.get("spots", []):
        size = {k: (w, h) for (k, _lbl, w, h) in theme["extras"]}.get(key, (1, 1))
        w, h = size
        cells = [(cc, rr) for rr in range(r, r + h) for cc in range(c, c + w)]
        if any(cc < 0 or cc >= cols or rr < 0 or rr >= ROWS for cc, rr in cells):
            continue
        if any(L["tiles"][rr * cols + cc] == VOID for cc, rr in cells):
            continue
        if any(x in occ for x in cells):
            continue
        seq += 1
        L["furniture"].append({"uid": "x%03d-%s" % (seq, key), "type": key, "col": c, "row": r})
        occ.update(cells)
    return L


def render_preview(L: dict, name: str, out: pathlib.Path, theme: dict, scale: int = 3) -> None:
    T = 16
    img = Image.new("RGBA", (COLS * T, ROWS * T), (16, 16, 26, 255))
    d = ImageDraw.Draw(img)

    def tile_rgb(cv):
        if not cv:
            return (200, 194, 180)
        h = float(cv.get("h", 0)) / 360.0
        s = max(0.0, min(1.0, float(cv.get("s", 20)) / 100.0))
        v = max(0.0, min(1.0, (50 + float(cv.get("b", 0)) / 2) / 100.0))
        r, g, b = colorsys.hsv_to_rgb(h, s, v)
        return int(r * 255), int(g * 255), int(b * 255)

    for r in range(ROWS):
        for c in range(COLS):
            i = r * COLS + c
            t = L["tiles"][i]
            if t == VOID:
                continue
            x, y = c * T, r * T
            col = tile_rgb(L["tileColors"][i])
            d.rectangle([x, y, x + T - 1, y + T - 1], fill=col)
            d.rectangle([x, y, x + T - 1, y + T - 1], outline=(max(0, col[0] - 16), max(0, col[1] - 16), max(0, col[2] - 16)))
    t = theme["tint"]
    for f in sorted(L["furniture"], key=lambda f: (f["row"], f["col"])):
        if f["type"] in ("barrel", "strawhat", "wheel", "wanted", "sail", "xmas_tree", "gift_box", "wreath",
                         "fireplace", "shield", "mjolnir", "arc_case", "arc_reactor", "iron_helmet", "hologram",
                         "web_wall", "skyline", "spider_mask", "aquarium", "coral", "shell_chair", "bubble_lamp",
                         "plane_window", "trolley", "lifevest"):
            w = {k: ww for (k, _l, ww, _h) in theme["extras"]}.get(f["type"], 1)
            h = {k: hh for (k, _l, _ww, hh) in theme["extras"]}.get(f["type"], 1)
            sp = draw_item(f["type"], w, h)
        else:
            meta = CAT.get(f["type"])
            if not meta:
                continue
            p = WEB / "assets" / meta["furniturePath"]
            if not p.is_file():
                continue
            sp = recolor(Image.open(p), t["hue"], t["sat"], t["val"])
        img.alpha_composite(sp, (f["col"] * T, f["row"] * T))
    img = img.resize((img.width * scale, img.height * scale), Image.NEAREST)
    ImageDraw.Draw(img).text((10, 8), name, fill=(255, 244, 210))
    img.save(out)


def main() -> int:
    OUT.mkdir(exist_ok=True)
    print("%-10s 가구 소품 팩 미리보기색" % "테마")
    for th in THEMES:
        folder = OUT / th["key"]
        if folder.exists():
            shutil.rmtree(folder)
        folder.mkdir(parents=True)
        L = themed_layout(th)
        (folder / "layout.json").write_text(json.dumps(L, ensure_ascii=False), "utf-8")
        (folder / "theme.json").write_text(json.dumps(
            {"key": th["key"], "name": th["name"], "desc": th["desc"],
             "tint": th["tint"], "areas": [a[0] for a in th["areas"]]}, ensure_ascii=False, indent=2), "utf-8")
        packs = build_sprite_pack(th, folder)
        extras = 0
        for (key, label, w, h) in th["extras"]:
            d = folder / "assets" / key
            d.mkdir(parents=True, exist_ok=True)
            draw_item(key, w, h).save(d / (key + ".png"))
            (d / "manifest.json").write_text(json.dumps(
                {"id": key, "name": label, "width": w, "height": h}, ensure_ascii=False), "utf-8")
            extras += 1
        pv = folder / "preview.png"
        render_preview(L, th["name"], pv, th)
        colors = len(Image.open(pv).convert("RGB").getcolors(999999) or [])
        (folder / "README.txt").write_text(
            "%s — %s\n\n"
            "적용 순서\n"
            "1) assets 폴더를 [외부 에셋]에서 가져오기 → 기본 가구까지 테마 색으로 바뀝니다(같은 id 팩).\n"
            "2) layout.json 을 가져오거나, [AI·직원 → 레이아웃] 탭에서 이 레이아웃을 골라 적용하세요.\n"
            "3) preview.png 는 실제 스프라이트로 합성한 미리보기입니다.\n"
            % (th["name"], th["desc"]), "utf-8")
        print("%-10s %4d %4d %4d %6d" % (th["name"], len(L["furniture"]) - extras, extras, packs, colors))
    print("생성:", OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
