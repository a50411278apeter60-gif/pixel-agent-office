#!/usr/bin/env python3
"""build_themes_v3.py — 테마 에셋 '전면 재작성'.

v2는 기존 그림의 색조만 돌려서 사무실과 구분이 안 됐다. v3는 가구를 처음부터 다시 그린다.
 - 테마마다 재질 팔레트(나무·천·금속·강조색)와 문양(plank/panel/stripe/web/scale/plain)을 정한다.
 - 책상·의자·모니터·책장·소파·화분·액자·시계·커피 등 23종을 그 팔레트로 직접 그린다.
   (예: 원피스=판자 결+금속 리벳, 스파이더맨=거미줄 문양 천, 크리스마스=줄무늬 천,
    바다속=비늘 문양, 아이언맨=금속 패널+주황 발광, 비행기=기내 패널)
 - 테마 전용 소품도 새로 그린다(원피스: 보물상자·닻·해적기·통·밀짚모자·조타륜·수배서·돛).
 - 바닥은 방마다 두 가지 톤을 엇갈아 깔아 판자·체크 느낌을 준다.
"""
from __future__ import annotations

import colorsys
import json
import pathlib
import shutil
import sys

from PIL import Image, ImageDraw

ROOT = pathlib.Path(__file__).resolve().parent
WEB = ROOT / "web"
OUT = ROOT / "themes_v3"
CATALOG = json.loads((WEB / "assets" / "furniture-catalog.json").read_text("utf-8"))
CAT = {c["id"]: c for c in CATALOG}
DEFAULT = json.loads((WEB / "assets" / "default-layout-1.json").read_text("utf-8"))
COLS, ROWS, VOID = 21, 22, 255


def C(h, s, b, c=0):
    return {"h": h, "s": s, "b": b, "c": c}


def rgb(hexstr):
    hexstr = hexstr.lstrip("#")
    return tuple(int(hexstr[i:i + 2], 16) for i in (0, 2, 4))


def shade(col, k):
    """k>0 밝게, k<0 어둡게."""
    if k >= 0:
        return tuple(min(255, int(c + (255 - c) * k)) for c in col)
    return tuple(max(0, int(c * (1 + k))) for c in col)


# ── 테마 팔레트 ───────────────────────────────────────────────────────────
THEMES = [
    {"key": "onepiece", "name": "원피스",
     "desc": "밀짚모자 해적선 갑판 사무실: 판자 바닥·리벳 금속·해적기·보물상자·닻",
     "pal": {"wood": "#8a5a2b", "wood2": "#6b421d", "fabric": "#c0392b", "metal": "#c9a227",
             "accent": "#2e86ab", "leaf": "#2f7d4f", "paper": "#e8d9b0"},
     "motif": "plank",
     "colors": {"1": C(28, 62, 10, 12), "4": C(24, 58, 6, 14), "7": C(200, 46, 2, 16), "9": C(45, 58, 16, 14)},
     "areas": [("갑판", "#b5762e"), ("선실", "#2e86ab")],
     "extras": [("barrel", "통", 1, 1), ("strawhat", "밀짚모자", 1, 1), ("wheel", "조타륜", 2, 2),
                ("wanted", "수배서", 1, 1), ("sail", "돛", 3, 2), ("chest", "보물상자", 2, 1),
                ("anchor", "닻", 1, 1), ("jolly_roger", "해적기", 1, 1)],
     "spots": [("barrel", 18, 20), ("strawhat", 6, 20), ("wheel", 12, 17), ("wanted", 4, 9),
               ("sail", 8, 9), ("chest", 15, 9), ("anchor", 2, 20), ("jolly_roger", 19, 9)]},
    {"key": "avengers", "name": "어벤져스",
     "desc": "어벤져스 타워 브리핑룸: 강철 패널·붉은 천·방패 진열",
     "pal": {"wood": "#3b4553", "wood2": "#2a323d", "fabric": "#2b6cb0", "metal": "#c3cad4",
             "accent": "#e53e3e", "leaf": "#3f7a56", "paper": "#dfe6ef"},
     "motif": "panel",
     "colors": {"1": C(212, 34, -16, 26), "4": C(205, 46, -20, 30), "7": C(220, 30, -14, 22), "9": C(0, 40, -10, 26)},
     "areas": [("브리핑룸", "#2b6cb0"), ("라운지", "#b03a3a")],
     "extras": [("shield", "캡틴 방패", 1, 1), ("mjolnir", "묠니르", 1, 1), ("arc_case", "아크 리액터", 1, 1)],
     "spots": [("shield", 4, 9), ("mjolnir", 6, 9), ("arc_case", 16, 20)]},
    {"key": "christmas", "name": "크리스마스",
     "desc": "크리스마스 오피스: 짙은 나무·줄무늬 천·트리·벽난로·리스",
     "pal": {"wood": "#7b3f2e", "wood2": "#5a2b1e", "fabric": "#c0392b", "metal": "#e6e6e6",
             "accent": "#2f855a", "leaf": "#1a6b38", "paper": "#f3e7cf"},
     "motif": "stripe",
     "colors": {"1": C(145, 52, 0, 20), "4": C(0, 56, 4, 24), "7": C(140, 44, 4, 16), "9": C(350, 50, 8, 22)},
     "areas": [("사무실", "#2f855a"), ("라운지", "#c0392b")],
     "extras": [("xmas_tree", "크리스마스트리", 1, 2), ("gift_box", "선물 상자", 1, 1),
                ("wreath", "리스", 1, 1), ("fireplace", "벽난로", 2, 1)],
     "spots": [("xmas_tree", 2, 10), ("gift_box", 4, 10), ("wreath", 9, 9), ("fireplace", 13, 9)]},
    {"key": "ironman", "name": "아이언맨",
     "desc": "말리부 작업실: 검붉은 금속 패널·금장식·주황 발광",
     "pal": {"wood": "#4a2b22", "wood2": "#331b16", "fabric": "#b7791f", "metal": "#d4af37",
             "accent": "#ff5a3c", "leaf": "#4f7a45", "paper": "#f0d9a8"},
     "motif": "panel",
     "colors": {"1": C(8, 50, -14, 28), "4": C(44, 66, 2, 30), "7": C(20, 46, -10, 24), "9": C(0, 54, -8, 26)},
     "areas": [("작업실", "#b7791f"), ("라운지", "#c53030")],
     "extras": [("arc_reactor", "아크 리액터", 1, 1), ("iron_helmet", "아이언맨 헬멧", 1, 1),
                ("hologram", "홀로그램 패널", 2, 1)],
     "spots": [("arc_reactor", 3, 9), ("iron_helmet", 17, 9), ("hologram", 12, 16)]},
    {"key": "spiderman", "name": "스파이더맨",
     "desc": "뉴욕 히어로 오피스: 거미줄 문양 천·빨강/파랑 대비·스카이라인 창",
     "pal": {"wood": "#2b3a55", "wood2": "#1d2940", "fabric": "#c53030", "metal": "#a0aec0",
             "accent": "#2b6cb0", "leaf": "#3a7a5a", "paper": "#e6ecf5"},
     "motif": "web",
     "colors": {"1": C(224, 48, -12, 26), "4": C(0, 56, -2, 28), "7": C(212, 42, -4, 22), "9": C(234, 50, -14, 30)},
     "areas": [("사무실", "#2b6cb0"), ("라운지", "#c53030")],
     "extras": [("web_wall", "거미줄 벽화", 2, 1), ("skyline", "스카이라인 창", 3, 1),
                ("spider_mask", "스파이더 마스크", 1, 1)],
     "spots": [("web_wall", 8, 9), ("skyline", 14, 9), ("spider_mask", 18, 20)]},
    {"key": "ocean", "name": "바다속 호텔",
     "desc": "유리 돔 리조트: 비늘 문양·청록 물빛·수족관·산호",
     "pal": {"wood": "#2c7a7b", "wood2": "#1d5a5b", "fabric": "#38a169", "metal": "#a0e7e5",
             "accent": "#63b3ed", "leaf": "#2f9e6f", "paper": "#dff5f2"},
     "motif": "scale",
     "colors": {"1": C(190, 46, 4, 18), "4": C(200, 56, -2, 24), "7": C(178, 42, 8, 16), "9": C(205, 50, 0, 20)},
     "areas": [("리조트", "#2c7a7b"), ("라운지", "#38a169")],
     "extras": [("aquarium", "수족관", 3, 1), ("coral", "산호", 1, 1), ("shell_chair", "조개 의자", 1, 1),
                ("bubble_lamp", "거품 조명", 1, 1)],
     "spots": [("aquarium", 12, 9), ("coral", 2, 9), ("shell_chair", 6, 20), ("bubble_lamp", 19, 20)]},
    {"key": "airplane", "name": "비행기",
     "desc": "기내 오피스: 회색 기내 패널·남색 천·기내 창·카트",
     "pal": {"wood": "#4a5568", "wood2": "#333c4a", "fabric": "#2b6cb0", "metal": "#cbd5e0",
             "accent": "#e2e8f0", "leaf": "#4f7a6a", "paper": "#eef2f7"},
     "motif": "panel",
     "colors": {"1": C(214, 36, -2, 18), "4": C(205, 30, -8, 16), "7": C(220, 28, 2, 14), "9": C(210, 32, -4, 18)},
     "areas": [("객실", "#4a5568"), ("라운지", "#2b6cb0")],
     "extras": [("plane_window", "기내 창", 1, 1), ("trolley", "기내 카트", 1, 1), ("lifevest", "구명조끼함", 1, 1)],
     "spots": [("plane_window", 4, 9), ("plane_window", 9, 9), ("trolley", 14, 20), ("lifevest", 17, 9)]},
    {"key": "office", "name": "일반 사무실",
     "desc": "따뜻한 우드 바닥과 베이지 벽의 기본 오피스",
     "pal": {"wood": "#b07a46", "wood2": "#8a5c33", "fabric": "#4a90d9", "metal": "#b8b8b8",
             "accent": "#6fa36f", "leaf": "#3f7a4a", "paper": "#f2ead6"},
     "motif": "plain",
     "colors": {"1": C(35, 36, 14, 8), "4": C(30, 28, 6, 10), "7": C(200, 18, 6, 8), "9": C(45, 38, 10, 10)},
     "areas": [("오픈 오피스", "#4a90d9"), ("라운지", "#d98a4a")],
     "extras": [], "spots": []},
]

MOTIF_TILE = {"plank": 6, "panel": 8, "stripe": 4, "web": 6, "scale": 4, "plain": 8}


# ── 공통 그리기 도구 ──────────────────────────────────────────────────────
def motif_fill(d, box, col, motif, step=None, vertical=False):
    """천/판자에 테마 문양을 얹는다."""
    x0, y0, x1, y1 = box
    step = step or MOTIF_TILE.get(motif, 8)
    if motif == "plain":
        return
    dk = shade(col, -0.22)
    if motif == "stripe":
        for x in range(x0, x1 + 1, step):
            d.line([x, y0, x, y1], fill=dk)
    elif motif == "plank":
        for y in range(y0, y1 + 1, step):
            d.line([x0, y, x1, y], fill=dk)
        for x in range(x0, x1 + 1, step * 2):
            d.line([x, y0, x, y1], fill=shade(col, -0.12))
    elif motif == "panel":
        for x in range(x0, x1 + 1, step):
            d.line([x, y0, x, y1], fill=dk)
        d.line([x0, (y0 + y1) // 2, x1, (y0 + y1) // 2], fill=shade(col, -0.14))
    elif motif == "web":
        for i in range(x0, x1 + 1, step):
            d.line([i, y0, i + step // 2, y1], fill=dk)
            d.line([i + step // 2, y0, i, y1], fill=dk)
    elif motif == "scale":
        for y in range(y0, y1 + 1, step):
            for x in range(x0 + ((y // step) % 2) * (step // 2), x1 + 1, step):
                d.arc([x, y, x + step, y + step], 200, 340, fill=dk)


def wood_box(d, box, pal, motif="plank", trim=True):
    col = rgb(pal["wood"])
    x0, y0, x1, y1 = box
    d.rectangle(box, fill=col, outline=rgb(pal["wood2"]))
    motif_fill(d, (x0 + 1, y0 + 1, x1 - 1, y1 - 1), col, motif)
    if trim:
        d.line([x0, y0, x1, y0], fill=shade(col, 0.25))


def fabric_box(d, box, pal, motif):
    col = rgb(pal["fabric"])
    x0, y0, x1, y1 = box
    d.rectangle(box, fill=col, outline=shade(col, -0.35))
    motif_fill(d, (x0 + 1, y0 + 1, x1 - 1, y1 - 1), col, motif)
    d.line([x0 + 1, y0 + 1, x1 - 1, y0 + 1], fill=shade(col, 0.28))


def metal_box(d, box, pal, rivets=True):
    col = rgb(pal["metal"])
    d.rectangle(box, fill=col, outline=shade(col, -0.4))
    if rivets:
        x0, y0, x1, y1 = box
        for (x, y) in ((x0 + 1, y0 + 1), (x1 - 1, y0 + 1), (x0 + 1, y1 - 1), (x1 - 1, y1 - 1)):
            d.point((x, y), fill=shade(col, -0.45))


def screen(d, box, pal):
    """모니터 화면: 테마 강조색 발광."""
    glow = rgb(pal["accent"])
    d.rectangle(box, fill=shade(glow, -0.55), outline=(20, 20, 24))
    inner = (box[0] + 1, box[1] + 1, box[2] - 1, box[3] - 1)
    d.rectangle(inner, fill=glow)
    for y in range(inner[1] + 1, inner[3], 2):
        d.line([inner[0] + 1, y, inner[2] - 1, y], fill=shade(glow, -0.35))



def recolor_material(img: Image.Image, pal: dict) -> Image.Image:
    """원본 스프라이트의 음영·외곽선은 그대로 두고 '재질 색'만 테마 팔레트로 바꾼다.

    픽셀의 색상(hue)·채도로 재질을 추정해(나무/금속/천/잎/강조) 해당 테마 색으로 옮기고,
    원래 밝기(l)를 유지해 하이라이트·그림자·윤곽이 살아 있게 한다. → 디테일은 원본 그대로, 색은 테마.
    """
    img = img.convert("RGBA")
    px = img.load()
    W, H = img.size
    mats = {
        "wood": rgb(pal["wood"]), "metal": rgb(pal["metal"]), "fabric": rgb(pal["fabric"]),
        "leaf": rgb(pal["leaf"]), "accent": rgb(pal["accent"]), "paper": rgb(pal["paper"]),
    }
    for y in range(H):
        for x in range(W):
            r, g, b, a = px[x, y]
            if a == 0:
                continue
            h, s, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
            hd = h * 360.0
            if s < 0.14:
                mat = "metal" if v > 0.25 else "wood"
            elif 15 <= hd < 55:
                mat = "wood"
            elif 55 <= hd < 170:
                mat = "leaf"
            elif 170 <= hd < 265:
                mat = "fabric"
            elif v > 0.82 and s < 0.3:
                mat = "paper"
            else:
                mat = "accent"
            base = mats[mat]
            k = 0.42 + 1.15 * v          # 원래 밝기 유지
            out = [min(255, int(c * k)) for c in base]
            if v > 0.86:                 # 하이라이트는 살짝 밝게
                out = [min(255, int(c + (255 - c) * 0.35)) for c in out]
            if v < 0.18:                 # 외곽선은 어둡게 유지
                out = [int(c * 0.55) for c in out]
            px[x, y] = (out[0], out[1], out[2], a)
    return img


# ── 가구 그리기(전면 재작성) ─────────────────────────────────────────────
def draw_furniture(fid, w, h, pal, motif):
    W, H = 16 * w, 16 * h
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    wood, wood2 = rgb(pal["wood"]), rgb(pal["wood2"])
    metal, fabric = rgb(pal["metal"]), rgb(pal["fabric"])
    accent, leaf = rgb(pal["accent"]), rgb(pal["leaf"])

    if fid in ("DESK_FRONT", "TABLE_FRONT", "SMALL_TABLE_FRONT", "SMALL_TABLE_SIDE", "COFFEE_TABLE", "TABLE_SIDE"):
        wood_box(d, (0, 0, W - 1, H - 1), pal, "plank")
        d.rectangle([0, 0, W - 1, max(2, H // 3)], fill=shade(wood, 0.18))
        motif_fill(d, (0, 0, W - 1, max(2, H // 3)), shade(wood, 0.18), motif, 6)
        d.rectangle([1, H - 3, W - 2, H - 2], fill=wood2)
        if fid.startswith("DESK"):
            d.rectangle([W - 6, 2, W - 2, 6], fill=shade(wood2, -0.1))  # 서랍
            d.point((W - 4, 4), fill=metal)
    elif fid in ("WOODEN_CHAIR_SIDE", "CUSHIONED_BENCH"):
        wood_box(d, (2, 6, W - 3, H - 3), pal, "plank", trim=False)
        fabric_box(d, (2, 1, W - 3, 7), pal, motif)
        d.line([3, H - 3, 3, H - 1], fill=wood2)
        d.line([W - 4, H - 3, W - 4, H - 1], fill=wood2)
    elif fid in ("SOFA_FRONT", "SOFA_BACK", "SOFA_SIDE"):
        fabric_box(d, (0, 2, W - 1, H - 1), pal, motif)
        d.rectangle([0, 0, W - 1, max(3, H // 3)], fill=shade(fabric, 0.16))
        motif_fill(d, (0, 0, W - 1, max(3, H // 3)), shade(fabric, 0.16), motif, 6)
        d.line([1, 1, W - 2, 1], fill=shade(fabric, 0.35))
        d.rectangle([0, H - 2, W - 1, H - 1], fill=shade(fabric, -0.4))
    elif fid in ("PC_FRONT_OFF", "PC_SIDE"):
        metal_box(d, (1, 1, W - 2, H - 4), pal)
        screen(d, (3, 3, W - 4, H - 6), pal)
        d.rectangle([W // 2 - 1, H - 4, W // 2, H - 1], fill=shade(metal, -0.3))
        d.rectangle([W // 2 - 3, H - 2, W // 2 + 2, H - 1], fill=shade(metal, -0.15))
    elif fid in ("DOUBLE_BOOKSHELF", "BOOKSHELF"):
        wood_box(d, (0, 0, W - 1, H - 1), pal, "plank")
        rows = max(2, H // 8)
        for i in range(rows):
            y0 = 2 + i * (H - 3) // rows
            y1 = y0 + (H - 3) // rows - 2
            d.rectangle([2, y0, W - 3, y1], fill=shade(wood2, -0.35))
            x = 3
            k = 0
            while x < W - 4:
                bw = 2 + (k % 2)
                col = [fabric, accent, leaf, metal][k % 4]
                d.rectangle([x, y0 + 1, min(x + bw - 1, W - 4), y1 - 1], fill=col)
                x += bw + 1
                k += 1
    elif fid in ("PLANT", "PLANT_2", "HANGING_PLANT"):
        pot_top = H // 2
        d.polygon([(W // 2 - 4, pot_top), (W // 2 + 4, pot_top), (W // 2 + 3, H - 2), (W // 2 - 3, H - 2)],
                  fill=shade(wood, 0.1), outline=wood2)
        for (cx, cy, r) in ((W // 2 - 3, pot_top - 4, 4), (W // 2 + 3, pot_top - 5, 4), (W // 2, pot_top - 8, 4)):
            d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=leaf, outline=shade(leaf, -0.35))
        d.ellipse([W // 2 - 2, pot_top - 6, W // 2 + 2, pot_top - 2], fill=shade(leaf, 0.25))
    elif fid in ("LARGE_PAINTING", "SMALL_PAINTING", "SMALL_PAINTING_2"):
        d.rectangle([0, 0, W - 1, H - 1], fill=rgb(pal["metal"]), outline=shade(metal, -0.45))
        inner = (2, 2, W - 3, H - 3)
        d.rectangle(inner, fill=rgb(pal["paper"]))
        cx, cy = W // 2, H // 2
        if motif == "plank":      # 원피스: 해적 깃발 문양
            d.ellipse([cx - 4, cy - 5, cx + 4, cy + 3], fill=(240, 236, 220))
            d.point((cx - 2, cy - 1), fill=(30, 30, 30))
            d.point((cx + 2, cy - 1), fill=(30, 30, 30))
            d.line([cx - 2, cy + 2, cx + 2, cy + 2], fill=(30, 30, 30))
            d.line([cx - 6, cy + 4, cx + 6, cy + 4], fill=(196, 40, 40))
        elif motif == "web":
            for i in range(inner[0], inner[2] + 1, 4):
                d.line([i, inner[1], cx, inner[3]], fill=shade(accent, -0.3))
            d.ellipse([cx - 3, cy - 3, cx + 3, cy + 3], outline=fabric)
        elif motif == "stripe":
            d.polygon([(cx, cy - 6), (cx - 5, cy + 5), (cx + 5, cy + 5)], fill=leaf)
            d.rectangle([cx - 1, cy + 5, cx + 1, cy + 7], fill=wood)
        elif motif == "scale":
            d.arc([cx - 6, cy - 2, cx + 6, cy + 8], 200, 340, fill=accent)
            d.ellipse([cx - 2, cy - 4, cx + 2, cy], fill=fabric)
        elif motif == "panel":
            d.rectangle([cx - 4, cy - 4, cx + 4, cy + 4], fill=shade(accent, -0.2))
            d.ellipse([cx - 2, cy - 2, cx + 2, cy + 2], fill=accent)
        else:
            d.rectangle([inner[0], cy, inner[2], inner[3]], fill=shade(leaf, 0.2))
            d.ellipse([cx - 5, cy - 5, cx + 1, cy + 1], fill=shade(accent, 0.3))
    elif fid == "CLOCK":
        d.ellipse([1, 1, W - 2, H - 2], fill=rgb(pal["paper"]), outline=shade(metal, -0.4), width=2)
        d.line([W // 2, H // 2, W // 2, 4], fill=(30, 30, 30))
        d.line([W // 2, H // 2, W - 5, H // 2], fill=(30, 30, 30))
        d.point((W // 2, H // 2), fill=fabric)
    elif fid == "BIN":
        d.polygon([(3, 3), (W - 4, 3), (W - 5, H - 2), (4, H - 2)], fill=shade(metal, -0.15), outline=shade(metal, -0.5))
        d.rectangle([2, 2, W - 3, 4], fill=metal)
        for y in range(5, H - 2, 3):
            d.line([5, y, W - 6, y], fill=shade(metal, -0.3))
    elif fid == "COFFEE":
        d.rectangle([3, 5, W - 5, H - 3], fill=(250, 250, 250), outline=(200, 200, 205))
        d.rectangle([3, 5, W - 5, 7], fill=(120, 80, 50))
        d.arc([W - 6, 7, W - 2, H - 6], 270, 90, fill=(220, 220, 225))
    else:
        wood_box(d, (0, 0, W - 1, H - 1), pal, motif)
    return im


# ── 테마 소품 ─────────────────────────────────────────────────────────────
def draw_extra(key, w, h, pal):
    W, H = 16 * w, 16 * h
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    wood, wood2 = rgb(pal["wood"]), rgb(pal["wood2"])
    metal, fabric, accent = rgb(pal["metal"]), rgb(pal["fabric"]), rgb(pal["accent"])
    gold = (201, 162, 39)
    if key == "barrel":
        d.rectangle([3, 3, 12, 14], fill=wood, outline=wood2)
        for y in (5, 9, 13):
            d.line([3, y, 12, y], fill=(110, 110, 118))
        d.line([5, 3, 5, 14], fill=shade(wood, 0.2))
    elif key == "strawhat":
        d.ellipse([0, 7, 15, 14], fill=(232, 196, 96), outline=(178, 142, 52))
        d.ellipse([4, 2, 11, 9], fill=(240, 208, 112), outline=(178, 142, 52))
        d.rectangle([4, 8, 11, 9], fill=(196, 40, 40))
    elif key == "wheel":
        d.ellipse([1, 1, 30, 30], outline=wood, width=3)
        d.ellipse([12, 12, 19, 19], fill=shade(wood, 0.2))
        import math
        for a in range(0, 360, 45):
            d.line([16, 16, 16 + int(13 * math.cos(math.radians(a))), 16 + int(13 * math.sin(math.radians(a)))],
                   fill=wood, width=2)
    elif key == "wanted":
        d.rectangle([1, 2, 14, 15], fill=(226, 208, 168), outline=(150, 132, 96))
        d.rectangle([3, 4, 12, 9], fill=(200, 176, 140))
        for y in (10, 12, 14):
            d.line([3, y, 12, y], fill=(120, 96, 64))
    elif key == "sail":
        d.rectangle([0, 0, 47, 31], fill=(250, 248, 240), outline=(200, 196, 180))
        d.ellipse([14, 6, 34, 26], outline=(196, 40, 40), width=3)
        d.rectangle([23, 4, 25, 28], fill=(196, 40, 40))
    elif key == "chest":
        d.rectangle([1, 6, 30, 14], fill=wood, outline=wood2)
        d.arc([1, 1, 30, 14], 180, 360, fill=shade(wood, 0.15), width=5)
        for x in (4, 14, 24):
            d.line([x, 5, x, 14], fill=gold)
        d.rectangle([14, 8, 17, 11], fill=gold)
    elif key == "anchor":
        d.line([8, 2, 8, 14], fill=(120, 128, 140), width=2)
        d.ellipse([5, 1, 11, 5], outline=(120, 128, 140), width=2)
        d.arc([2, 7, 14, 15], 0, 180, fill=(120, 128, 140), width=2)
        d.line([4, 6, 12, 6], fill=(120, 128, 140), width=2)
    elif key == "jolly_roger":
        d.rectangle([1, 2, 14, 14], fill=(30, 30, 34), outline=(60, 60, 66))
        d.ellipse([5, 4, 11, 10], fill=(240, 236, 220))
        d.point((6, 6), fill=(30, 30, 30))
        d.point((9, 6), fill=(30, 30, 30))
        d.line([6, 8, 9, 8], fill=(30, 30, 30))
        d.line([2, 11, 13, 11], fill=(240, 236, 220))
    elif key == "xmas_tree":
        d.rectangle([6, 26, 9, 31], fill=(120, 84, 44))
        for (y0, y1, half) in ((6, 14, 7), (11, 21, 6), (17, 27, 5)):
            d.polygon([(8, y0), (8 - half, y1), (8 + half, y1)], fill=(26, 104, 56))
        for (cx, cy) in ((5, 15), (11, 13), (7, 21), (4, 23), (12, 22)):
            d.rectangle([cx, cy, cx + 1, cy + 1], fill=(250, 210, 80))
        d.rectangle([7, 2, 8, 4], fill=(250, 210, 80))
    elif key == "gift_box":
        d.rectangle([2, 6, 13, 15], fill=(200, 40, 40), outline=(140, 24, 24))
        d.rectangle([2, 6, 13, 8], fill=(240, 240, 240))
        d.rectangle([7, 6, 8, 15], fill=(250, 210, 80))
    elif key == "wreath":
        d.ellipse([1, 1, 14, 14], outline=(26, 104, 56), width=3)
        for (cx, cy) in ((4, 3), (11, 4), (3, 11), (11, 11), (8, 13)):
            d.rectangle([cx, cy, cx + 1, cy + 1], fill=(200, 40, 40))
    elif key == "fireplace":
        d.rectangle([0, 4, 31, 15], fill=(96, 62, 40), outline=(60, 38, 24))
        d.rectangle([4, 7, 27, 15], fill=(24, 20, 20))
        for x in range(6, 26, 3):
            d.polygon([(x, 15), (x + 2, 9), (x + 4, 15)], fill=(240, 140, 40))
        d.rectangle([0, 2, 31, 4], fill=(150, 150, 150))
    elif key == "shield":
        for i in range(7):
            r = 7 - i
            d.ellipse([8 - r, 8 - r, 8 + r, 8 + r], fill=[(178, 34, 52), (246, 248, 250), (44, 82, 160)][i % 3])
    elif key == "mjolnir":
        d.rectangle([4, 2, 11, 7], fill=(150, 156, 166), outline=(96, 100, 108))
        d.rectangle([7, 7, 8, 14], fill=(120, 84, 44))
    elif key == "arc_case":
        d.rectangle([2, 3, 13, 14], fill=(40, 44, 52), outline=(20, 22, 28))
        d.ellipse([5, 6, 10, 11], fill=(120, 230, 255), outline=(60, 160, 200))
    elif key == "arc_reactor":
        d.ellipse([1, 1, 14, 14], fill=(190, 244, 255), outline=(80, 180, 220))
        d.ellipse([4, 4, 11, 11], fill=(255, 255, 255))
    elif key == "iron_helmet":
        d.rectangle([3, 3, 12, 13], fill=(178, 34, 34), outline=(120, 20, 20))
        d.rectangle([5, 6, 6, 8], fill=(250, 210, 80))
        d.rectangle([9, 6, 10, 8], fill=(250, 210, 80))
    elif key == "hologram":
        for i in range(5):
            y = 3 + i * 2
            d.line([1, y, 30 - i * 2, y], fill=(90, 200, 255))
        d.rectangle([0, 0, 31, 1], fill=(60, 150, 210))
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
        d.rectangle([0, 0, 47, 15], fill=(28, 36, 60))
        for x in range(0, 48, 6):
            hgt = 6 + (x % 5)
            d.rectangle([x + 1, 15 - hgt, x + 5, 15], fill=(60, 76, 110))
            for wy in range(15 - hgt + 2, 14, 3):
                d.rectangle([x + 2, wy, x + 3, wy + 1], fill=(250, 220, 120))
    elif key == "aquarium":
        d.rectangle([0, 2, 47, 14], fill=(30, 90, 130), outline=(20, 60, 90))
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
        d.rectangle([7, 8, 8, 15], fill=(120, 160, 190))
        d.ellipse([2, 1, 13, 10], fill=(160, 230, 255), outline=(90, 170, 210))
    elif key == "plane_window":
        d.ellipse([1, 2, 14, 13], fill=(150, 210, 245), outline=(120, 130, 150), width=2)
        d.ellipse([5, 6, 9, 10], fill=(255, 255, 255))
    elif key == "trolley":
        d.rectangle([2, 5, 13, 12], fill=(200, 206, 214), outline=(140, 146, 156))
        d.rectangle([2, 5, 13, 7], fill=(120, 160, 200))
        d.ellipse([3, 12, 5, 14], fill=(60, 60, 60))
        d.ellipse([10, 12, 12, 14], fill=(60, 60, 60))
    elif key == "lifevest":
        d.rectangle([1, 4, 14, 12], fill=(250, 180, 40), outline=(190, 130, 20))
        d.rectangle([4, 4, 5, 12], fill=(250, 250, 250))
        d.rectangle([10, 4, 11, 12], fill=(250, 250, 250))
    else:
        d.rectangle([1, 1, W - 2, H - 2], fill=accent, outline=shade(accent, -0.4))
    return im


# ── 레이아웃(방마다 두 톤 엇갈기) ─────────────────────────────────────────
def themed_layout(th):
    L = json.loads(json.dumps(DEFAULT))
    cols = L["cols"]
    pal = th["colors"]
    out_tiles, out_cols, area_tiles = [], [], []
    for i, t in enumerate(L["tiles"]):
        if t in (0, VOID):
            out_tiles.append(t); out_cols.append(None); area_tiles.append(None); continue
        base = pal[str(t)] if str(t) in pal else None
        if base is None:
            out_tiles.append(t); out_cols.append(None); area_tiles.append(None); continue
        r, c = divmod(i, cols)
        cv = dict(base)
        # 판자·체크 느낌: 두 칸 주기로 밝기를 살짝 바꾼다
        if (r + c) % 2 == 0:
            cv["b"] = int(cv.get("b", 0)) + 4
            cv["s"] = int(cv.get("s", 0)) + 4
        out_tiles.append(t); out_cols.append(cv)
        area_tiles.append(0 if c < cols // 2 else 1)
    L["tiles"], L["tileColors"], L["areaTiles"] = out_tiles, out_cols, area_tiles
    L["areas"] = [{"label": a[0], "color": a[1]} for a in th["areas"]]
    occ = set()
    for f in L["furniture"]:
        m = CAT.get(f["type"])
        if not m:
            continue
        for rr in range(f["row"], f["row"] + int(m.get("footprintH", 1))):
            for cc in range(f["col"], f["col"] + int(m.get("footprintW", 1))):
                occ.add((cc, rr))
    seq = len(L["furniture"])
    sizes = {k: (w, h) for (k, _l, w, h) in th["extras"]}
    for (key, c, r) in th["spots"]:
        w, h = sizes.get(key, (1, 1))
        cells = [(cc, rr) for rr in range(r, r + h) for cc in range(c, c + w)]
        if any(cc < 0 or cc >= cols or rr < 0 or rr >= ROWS for cc, rr in cells):
            continue
        if any(L["tiles"][rr * cols + cc] == VOID or x in occ for cc, rr in cells for x in [(cc, rr)]):
            continue
        seq += 1
        L["furniture"].append({"uid": "x%03d-%s" % (seq, key), "type": key, "col": c, "row": r})
        occ.update(cells)
    return L


def render_preview(L, name, out, th):
    T = 16
    img = Image.new("RGBA", (COLS * T, ROWS * T), (14, 14, 22, 255))
    d = ImageDraw.Draw(img)

    def tile_rgb(cv):
        if not cv:
            return (200, 194, 180)
        r, g, b = colorsys.hsv_to_rgb(float(cv.get("h", 0)) / 360.0,
                                      max(0.0, min(1.0, float(cv.get("s", 20)) / 100.0)),
                                      max(0.0, min(1.0, (50 + float(cv.get("b", 0)) / 2) / 100.0)))
        return int(r * 255), int(g * 255), int(b * 255)

    for r in range(ROWS):
        for c in range(COLS):
            i = r * COLS + c
            if L["tiles"][i] == VOID:
                continue
            col = tile_rgb(L["tileColors"][i])
            d.rectangle([c * T, r * T, c * T + T - 1, r * T + T - 1], fill=col)
            d.rectangle([c * T, r * T, c * T + T - 1, r * T + T - 1], outline=shade(col, -0.12))
    sizes = {k: (w, h) for (k, _l, w, h) in th["extras"]}
    for f in sorted(L["furniture"], key=lambda f: (f["row"], f["col"])):
        if f["type"] in sizes:
            sp = draw_extra(f["type"], *sizes[f["type"]], th["pal"])
        else:
            meta = CAT.get(f["type"])
            if not meta:
                continue
            w = max(1, int(meta.get("width", 16)) // 16)
            h = max(1, int(meta.get("height", 16)) // 16)
            src = WEB / "assets" / meta["furniturePath"] if meta.get("furniturePath") else None
            sp = recolor_material(Image.open(src), th["pal"]) if src is not None and src.is_file() \
                else draw_furniture(f["type"], w, h, th["pal"], th["motif"])
        img.alpha_composite(sp, (f["col"] * T, f["row"] * T))
    img = img.resize((img.width * 3, img.height * 3), Image.NEAREST)
    ImageDraw.Draw(img).text((10, 8), name, fill=(255, 244, 210))
    img.save(out)


def main():
    OUT.mkdir(exist_ok=True)
    print("%-10s 가구 소품 팩 미리보기")
    for th in THEMES:
        folder = OUT / th["key"]
        if folder.exists():
            shutil.rmtree(folder)
        (folder / "assets").mkdir(parents=True)
        L = themed_layout(th)
        (folder / "layout.json").write_text(json.dumps(L, ensure_ascii=False), "utf-8")
        (folder / "theme.json").write_text(json.dumps(
            {"key": th["key"], "name": th["name"], "desc": th["desc"], "palette": th["pal"],
             "motif": th["motif"], "areas": [a[0] for a in th["areas"]]}, ensure_ascii=False, indent=2), "utf-8")
        # 가구 전면 재작성(같은 id → 가져오면 사무실 전체가 이 그림으로 바뀐다)
        n = 0
        for c in CATALOG:
            w = max(1, int(c.get("width", 16)) // 16)
            h = max(1, int(c.get("height", 16)) // 16)
            src = WEB / "assets" / c["furniturePath"] if c.get("furniturePath") else None
            if src is not None and src.is_file():
                im = recolor_material(Image.open(src), th["pal"])   # 원본 디테일 + 테마 재질
            else:
                im = draw_furniture(c["id"], w, h, th["pal"], th["motif"])
            dd = folder / "assets" / c["id"]
            dd.mkdir(parents=True, exist_ok=True)
            im.save(dd / (c["id"] + ".png"))
            (dd / "manifest.json").write_text(json.dumps(
                {"id": c["id"], "name": th["name"] + " " + (c.get("name") or c["id"]),
                 "width": c.get("width", 16), "height": c.get("height", 16)}, ensure_ascii=False), "utf-8")
            n += 1
        for (key, label, w, h) in th["extras"]:
            dd = folder / "assets" / key
            dd.mkdir(parents=True, exist_ok=True)
            draw_extra(key, w, h, th["pal"]).save(dd / (key + ".png"))
            (dd / "manifest.json").write_text(json.dumps(
                {"id": key, "name": label, "width": w, "height": h}, ensure_ascii=False), "utf-8")
        pv = folder / "preview.png"
        render_preview(L, th["name"], pv, th)
        colors = len(Image.open(pv).convert("RGB").getcolors(999999) or [])
        (folder / "README.txt").write_text(
            "%s — %s\n\n"
            "1) assets 폴더를 [외부 에셋]에서 가져오기 → 사무실 가구 그림이 이 테마 그림으로 전부 바뀝니다.\n"
            "2) 하단 [🎨 레이아웃]에서 이 테마를 눌러 적용 → 즉시 새로고침됩니다.\n"
            % (th["name"], th["desc"]), "utf-8")
        print("%-10s %4d %4d %4d %6d" % (th["name"], len(L["furniture"]) - len(th["extras"]),
                                         len(th["extras"]), n, colors))
    print("생성:", OUT)


if __name__ == "__main__":
    sys.exit(main())
