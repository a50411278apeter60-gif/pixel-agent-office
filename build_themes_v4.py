#!/usr/bin/env python3
"""build_themes_v4.py — 테마 에셋 '모양'까지 바꾸기.

v3는 원본 그림의 재질 색만 갈아끼워서 "색만 바뀐" 느낌이었다. v4는 실루엣과 구조를 다시 그린다.
 - 테마마다 가구 '형태 언어'를 정한다: 모서리(각/둥근), 다리(통/조개/금속/판자), 표면 구조(판자·육각·비늘·거미줄·줄무늬·기내패널),
   장식(리벳·금장식·눈·산호·구명조끼·해적 문양).
 - 책상·의자·소파·모니터·책장·화분·시계·액자·커피테이블은 모양 자체를 테마별로 다시 그린다.
 - 그 외 가구는 원본 디테일을 유지한 재질 재색칠(v3 방식)로 채운다.
"""
from __future__ import annotations

import json
import math
import pathlib
import shutil
import sys

from PIL import Image, ImageDraw

import build_themes_v3 as V3

ROOT = pathlib.Path(__file__).resolve().parent
WEB = ROOT / "web"
OUT = ROOT / "themes_v4"
CATALOG = V3.CATALOG
CAT = V3.CAT
COLS, ROWS, VOID = V3.COLS, V3.ROWS, V3.VOID
THEMES = V3.THEMES


def rgb(h):
    return V3.rgb(h)


def sh(col, k):
    return V3.shade(col, k)


# ── 모양 언어(테마별 형태 규칙) ────────────────────────────────────────────
SHAPE = {
    "onepiece": {"corner": "chamfer", "legs": "barrel", "surface": "plank", "deco": "rivet", "outline": "#4a2b12"},
    "avengers": {"corner": "chamfer", "legs": "steel", "surface": "hex", "deco": "panel", "outline": "#161b22"},
    "christmas": {"corner": "round", "legs": "wood", "surface": "stripe", "deco": "snow", "outline": "#3d1410"},
    "ironman": {"corner": "chamfer", "legs": "steel", "surface": "panel", "deco": "glow", "outline": "#1a0d0a"},
    "spiderman": {"corner": "round", "legs": "steel", "surface": "web", "deco": "web", "outline": "#120a12"},
    "ocean": {"corner": "round", "legs": "shell", "surface": "scale", "deco": "bubble", "outline": "#0b2b33"},
    "airplane": {"corner": "round", "legs": "steel", "surface": "cabin", "deco": "window", "outline": "#1b2230"},
    "office": {"corner": "square", "legs": "wood", "surface": "plain", "deco": "none", "outline": "#4a3a26"},
}


def shape_of(theme):
    return SHAPE.get(theme["key"], SHAPE["office"])


def body(d, box, col, sp, outline=None):
    """모서리 규칙(각/둥근/정사각)대로 몸통을 그리고 윤곽·하이라이트를 넣는다."""
    x0, y0, x1, y1 = box
    oc = rgb(outline) if outline else sh(col, -0.55)
    corner = sp["corner"]
    if corner == "round":
        d.rounded_rectangle(box, radius=max(2, min(x1 - x0, y1 - y0) // 3), fill=col, outline=oc)
    elif corner == "chamfer":
        k = max(1, min(3, (x1 - x0) // 5))
        d.polygon([(x0 + k, y0), (x1 - k, y0), (x1, y0 + k), (x1, y1 - k),
                   (x1 - k, y1), (x0 + k, y1), (x0, y1 - k), (x0, y0 + k)], fill=col, outline=oc)
    else:
        d.rectangle(box, fill=col, outline=oc)
    d.line([x0 + 1, y0 + 1, x1 - 1, y0 + 1], fill=sh(col, 0.28))


def surface(d, box, col, sp, scale=1):
    """표면 구조(판자/육각/비늘/거미줄/줄무늬/기내패널)를 그린다. 색이 아니라 '모양'을 만든다."""
    x0, y0, x1, y1 = box
    dk = sh(col, -0.28)
    kind = sp["surface"]
    step = max(2, int(3 * scale))
    if kind == "plain":
        return
    if kind == "plank":
        for y in range(y0 + 2, y1, step):
            d.line([x0 + 1, y, x1 - 1, y], fill=dk)
        for i, y in enumerate(range(y0 + 2, y1, step)):
            x = x0 + 2 + (i % 2) * (step + 1)
            while x < x1 - 1:
                d.point((x, y), fill=sh(col, -0.5))
                x += step * 3
    elif kind == "hex":
        s = max(3, int(4 * scale))
        for row, y in enumerate(range(y0 + 1, y1, s)):
            for x in range(x0 + 1 + (row % 2) * (s // 2), x1, s):
                d.line([x, y, x + s // 2, y], fill=dk)
                d.line([x + s // 2, y, x + s // 2, y + s // 2], fill=dk)
    elif kind == "scale":
        s = max(3, int(3 * scale))
        for y in range(y0 + 1, y1, s):
            for x in range(x0 + ((y // s) % 2) * (s // 2), x1, s):
                d.arc([x, y, x + s, y + s], 200, 340, fill=dk)
    elif kind == "web":
        cx, cy = (x0 + x1) // 2, y0 + 2
        for a in range(0, 360, 45):
            d.line([cx, cy, cx + int((x1 - x0) * math.cos(math.radians(a))),
                    cy + int((y1 - y0) * abs(math.sin(math.radians(a))))], fill=dk)
        for rr in (3, 6, 9):
            d.arc([cx - rr, cy - rr // 2, cx + rr, cy + rr], 0, 180, fill=sh(col, -0.45))
    elif kind == "stripe":
        for x in range(x0 + 1, x1, max(2, int(2 * scale))):
            d.line([x, y0 + 1, x, y1 - 1], fill=sh(col, 0.22))
    elif kind == "panel":
        d.line([x0 + 1, (y0 + y1) // 2, x1 - 1, (y0 + y1) // 2], fill=dk)
        for x in range(x0 + 3, x1 - 1, max(4, int(6 * scale))):
            d.line([x, y0 + 2, x, y1 - 2], fill=sh(col, -0.18))
    elif kind == "cabin":
        d.line([x0 + 1, y1 - 2, x1 - 1, y1 - 2], fill=dk)
        for x in range(x0 + 2, x1 - 1, max(4, int(5 * scale))):
            d.ellipse([x, y0 + 2, x + 2, y0 + 5], outline=sh(col, -0.4))


def legs(d, box, col, sp, col2=None):
    """다리 모양: 통/강철/나무/조개."""
    x0, y0, x1, y1 = box
    kind = sp["legs"]
    base = col2 or sh(col, -0.25)
    if kind == "barrel":
        for x in (x0 + 1, x1 - 4):
            d.rectangle([x, y1 - 4, x + 3, y1], fill=base, outline=sh(base, -0.45))
            d.line([x, y1 - 2, x + 3, y1 - 2], fill=sh(base, -0.35))
    elif kind == "shell":
        for x in (x0 + 1, x1 - 3):
            d.arc([x - 1, y1 - 5, x + 4, y1], 180, 360, fill=base)
    elif kind == "steel":
        for x in (x0 + 1, x1 - 3):
            d.rectangle([x, y1 - 4, x + 2, y1], fill=base, outline=sh(base, -0.4))
    else:
        for x in (x0 + 1, x1 - 3):
            d.rectangle([x, y1 - 3, x + 2, y1], fill=base)


def deco(d, box, sp, pal):
    """장식: 리벳·패널 홈·눈·발광·거품·창."""
    x0, y0, x1, y1 = box
    kind = sp["deco"]
    if kind == "rivet":
        for (x, y) in ((x0 + 1, y0 + 1), (x1 - 1, y0 + 1), (x0 + 1, y1 - 1), (x1 - 1, y1 - 1)):
            d.point((x, y), fill=rgb(pal["metal"]))
    elif kind == "snow":
        for x in range(x0 + 1, x1, 2):
            d.point((x, y0), fill=(250, 250, 250))
    elif kind == "glow":
        d.line([x0 + 2, y1 - 2, x1 - 2, y1 - 2], fill=rgb(pal["accent"]))
    elif kind == "bubble":
        for (x, y) in ((x0 + 2, y0 + 1), (x1 - 3, y0 + 2)):
            d.ellipse([x, y, x + 2, y + 2], outline=rgb(pal["accent"]))
    elif kind == "window":
        d.ellipse([x0 + 2, y0 + 1, x0 + 7, y0 + 6], outline=sh(rgb(pal["metal"]), -0.3))


# ── 테마별 가구 모양 ──────────────────────────────────────────────────────
def draw_shape(fid, w, h, pal, sp):
    W, H = 16 * w, 16 * h
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    wood, wood2 = rgb(pal["wood"]), rgb(pal["wood2"])
    fabric, metal = rgb(pal["fabric"]), rgb(pal["metal"])
    accent, leaf, paper = rgb(pal["accent"]), rgb(pal["leaf"]), rgb(pal["paper"])

    if fid in ("DESK_FRONT", "TABLE_FRONT", "SMALL_TABLE_FRONT", "SMALL_TABLE_SIDE", "TABLE_SIDE", "COFFEE_TABLE"):
        top = (0, 1, W - 1, max(6, H - 6))
        body(d, top, wood, sp)
        surface(d, (1, 2, W - 2, top[3] - 1), wood, sp)
        deco(d, top, sp, pal)
        if fid == "COFFEE_TABLE":
            body(d, (2, 2, W - 3, H - 4), sh(wood, 0.12), sp)
        legs(d, top, wood, sp, wood2)
        if fid.startswith("DESK"):
            body(d, (W - 7, 3, W - 3, 7), sh(wood, -0.12), sp)   # 서랍
            d.point((W - 5, 5), fill=metal)
    elif fid in ("WOODEN_CHAIR_SIDE", "CUSHIONED_BENCH"):
        if sp["legs"] == "barrel":                               # 원피스: 통 의자
            body(d, (2, 4, W - 3, H - 3), wood, sp)
            surface(d, (3, 5, W - 4, H - 4), wood, sp)
            for y in (6, H - 6):
                d.line([2, y, W - 3, y], fill=sh(wood, -0.45))
        else:
            body(d, (3, 1, W - 4, max(7, H // 2)), fabric, sp)   # 등받이
            surface(d, (4, 2, W - 5, max(7, H // 2) - 1), fabric, sp)
            body(d, (2, max(7, H // 2), W - 3, H - 4), sh(fabric, 0.1), sp)
        legs(d, (3, 1, W - 4, H - 2), wood2, sp, wood2)
    elif fid.startswith("SOFA"):
        body(d, (0, 2, W - 1, H - 1), fabric, sp)
        surface(d, (1, 3, W - 2, H - 3), fabric, sp)
        cushions = 2 if W >= 24 else 1
        cw = (W - 2) // cushions
        for i in range(cushions):
            x0 = 1 + i * cw
            body(d, (x0 + 1, 4, min(x0 + cw - 2, W - 2), H - 5), sh(fabric, 0.12), sp)
        d.rectangle([0, H - 3, W - 1, H - 1], fill=sh(fabric, -0.45))   # 다리 그림자
        deco(d, (1, 2, W - 2, H - 3), sp, pal)
    elif fid in ("PC_FRONT_OFF", "PC_SIDE"):
        if sp["surface"] == "scale":                              # 바다속: 원형 창 모니터
            d.ellipse([1, 1, W - 2, H - 3], fill=sh(metal, -0.2), outline=sh(metal, -0.55))
            d.ellipse([3, 3, W - 4, H - 5], fill=sh(accent, -0.35))
            d.ellipse([4, 4, W - 5, H - 6], fill=accent)
        elif sp["corner"] == "chamfer":                            # 각진 금속(아이언맨·어벤져스)
            body(d, (1, 1, W - 2, H - 5), metal, sp)
            body(d, (3, 3, W - 4, H - 7), sh(accent, -0.55), sp)
            d.rectangle([4, 4, W - 5, H - 8], fill=accent)
            d.line([W // 2, 4, W // 2, H - 8], fill=sh(accent, 0.4))
        else:                                                      # 기타: 기내/둥근 모니터
            body(d, (1, 1, W - 2, H - 5), sh(metal, -0.1), sp)
            body(d, (3, 3, W - 4, H - 7), sh(accent, -0.4), sp)
            d.rectangle([4, 4, W - 5, H - 8], fill=accent)
            for y in range(5, H - 8, 2):
                d.line([5, y, W - 6, y], fill=sh(accent, -0.25))
        d.rectangle([W // 2 - 1, H - 5, W // 2, H - 2], fill=sh(metal, -0.4))
        d.rectangle([W // 2 - 3, H - 3, W // 2 + 2, H - 2], fill=sh(metal, -0.2))
    elif fid in ("DOUBLE_BOOKSHELF", "BOOKSHELF"):
        body(d, (0, 0, W - 1, H - 1), wood, sp)
        surface(d, (1, 1, W - 2, H - 2), wood, sp)
        rows = max(2, H // 8)
        for i in range(rows):
            y0 = 2 + i * (H - 3) // rows
            y1 = y0 + (H - 3) // rows - 2
            d.rectangle([2, y0, W - 3, y1], fill=sh(wood2, -0.4))
            if sp["surface"] == "stripe":                          # 크리스마스: 선물 상자
                for k, x in enumerate(range(3, W - 4, 5)):
                    body(d, (x, y0 + 1, min(x + 4, W - 4), y1 - 1),
                         [(200, 40, 40), (250, 250, 250), (47, 133, 90)][k % 3], sp)
            elif sp["surface"] == "scale":                         # 바다속: 조개·산호
                for k, x in enumerate(range(3, W - 4, 5)):
                    d.arc([x, y0 + 1, x + 4, y1 - 1], 180, 360, fill=[(240, 180, 160), (250, 150, 90), (160, 220, 230)][k % 3])
            else:                                                  # 기본: 책
                for k, x in enumerate(range(3, W - 4, 3)):
                    d.rectangle([x, y0 + 1, min(x + 2, W - 4), y1 - 1],
                                fill=[fabric, accent, leaf, metal, paper][k % 5])
    elif fid in ("PLANT", "PLANT_2", "HANGING_PLANT"):
        pot_top = H // 2
        body(d, (W // 2 - 4, pot_top, W // 2 + 4, H - 2), sh(wood, 0.08), sp)
        surface(d, (W // 2 - 3, pot_top + 1, W // 2 + 3, H - 3), sh(wood, 0.08), sp, 0.7)
        if sp["surface"] == "stripe":                              # 크리스마스: 작은 트리
            for (y0, y1, half) in ((pot_top - 10, pot_top - 5, 5), (pot_top - 7, pot_top - 1, 6)):
                d.polygon([(W // 2, y0), (W // 2 - half, y1), (W // 2 + half, y1)], fill=(26, 104, 56))
            d.rectangle([W // 2 - 1, pot_top - 12, W // 2, pot_top - 10], fill=(250, 210, 80))
        elif sp["surface"] == "scale":                             # 바다속: 산호
            for x in (W // 2 - 3, W // 2, W // 2 + 3):
                d.line([x, pot_top - 1, x, pot_top - 7], fill=(230, 110, 140), width=2)
                d.line([x, pot_top - 4, x - 3, pot_top - 8], fill=(250, 150, 90), width=1)
        elif sp["surface"] == "plank":                             # 원피스: 야자잎
            for a in (-70, -40, 0, 40, 70):
                d.line([W // 2, pot_top - 2,
                        W // 2 + int(7 * math.sin(math.radians(a))), pot_top - 2 - int(7 * math.cos(math.radians(a)))],
                       fill=leaf, width=2)
        else:
            for (cx, cy, r) in ((W // 2 - 3, pot_top - 4, 4), (W // 2 + 3, pot_top - 5, 4), (W // 2, pot_top - 8, 4)):
                d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=leaf, outline=sh(leaf, -0.4))
    elif fid in ("LARGE_PAINTING", "SMALL_PAINTING", "SMALL_PAINTING_2"):
        body(d, (0, 0, W - 1, H - 1), metal, sp)
        d.rectangle([2, 2, W - 3, H - 3], fill=paper)
        cx, cy = W // 2, H // 2
        kind = sp["surface"]
        if kind == "plank":                                        # 해적 문양
            d.ellipse([cx - 4, cy - 5, cx + 4, cy + 3], fill=(240, 236, 220))
            d.point((cx - 2, cy - 1), fill=(30, 30, 30))
            d.point((cx + 2, cy - 1), fill=(30, 30, 30))
            d.line([cx - 6, cy + 4, cx + 6, cy + 4], fill=(196, 40, 40))
        elif kind == "web":
            for i in range(2, W - 2, 4):
                d.line([i, 2, cx, H - 3], fill=sh(accent, -0.3))
            d.ellipse([cx - 3, cy - 3, cx + 3, cy + 3], outline=fabric)
        elif kind == "stripe":                                     # 트리 그림
            d.polygon([(cx, cy - 6), (cx - 5, cy + 5), (cx + 5, cy + 5)], fill=(26, 104, 56))
            d.rectangle([cx - 1, cy + 5, cx + 1, cy + 7], fill=wood)
        elif kind == "scale":                                      # 바다 그림
            d.arc([cx - 7, cy - 2, cx + 7, cy + 9], 200, 340, fill=accent)
            d.ellipse([cx - 2, cy - 5, cx + 2, cy - 1], fill=fabric)
        elif kind == "hex" or kind == "panel":                      # 기술 도면/리액터
            d.rectangle([cx - 4, cy - 4, cx + 4, cy + 4], fill=sh(accent, -0.2))
            d.ellipse([cx - 2, cy - 2, cx + 2, cy + 2], fill=accent)
        elif kind == "cabin":
            d.rectangle([2, 2, W - 3, cy], fill=(150, 210, 245))
            d.ellipse([cx - 3, cy - 4, cx + 3, cy + 1], fill=(255, 255, 255))
        else:
            d.rectangle([2, cy, W - 3, H - 3], fill=sh(leaf, 0.2))
            d.ellipse([cx - 5, cy - 5, cx + 1, cy + 1], fill=sh(accent, 0.3))
    elif fid == "CLOCK":
        if sp["legs"] == "barrel":                                 # 원피스: 조타륜 시계
            d.ellipse([1, 1, W - 2, H - 2], outline=wood, width=2)
            for a in range(0, 360, 45):
                d.line([W // 2, H // 2,
                        W // 2 + int((W // 2 - 1) * math.cos(math.radians(a))),
                        H // 2 + int((H // 2 - 1) * math.sin(math.radians(a)))], fill=wood)
            d.ellipse([W // 2 - 3, H // 2 - 3, W // 2 + 3, H // 2 + 3], fill=paper)
        elif sp["surface"] == "stripe":                            # 크리스마스: 오너먼트
            d.ellipse([2, 2, W - 3, H - 3], fill=(200, 40, 40), outline=(140, 24, 24))
            d.rectangle([W // 2 - 1, 0, W // 2, 2], fill=(250, 210, 80))
            d.line([W // 2, H // 2, W // 2, 5], fill=(250, 250, 250))
        else:
            d.ellipse([1, 1, W - 2, H - 2], fill=paper, outline=sh(metal, -0.4), width=2)
            d.line([W // 2, H // 2, W // 2, 4], fill=(30, 30, 30))
            d.line([W // 2, H // 2, W - 5, H // 2], fill=(30, 30, 30))
    elif fid == "BIN":
        body(d, (3, 3, W - 4, H - 2), sh(metal, -0.1), sp)
        surface(d, (4, 4, W - 5, H - 3), sh(metal, -0.1), sp, 0.7)
        body(d, (2, 2, W - 3, 4), metal, sp)
    elif fid == "COFFEE":
        if sp["surface"] == "plank":
            body(d, (2, 5, W - 4, H - 3), (232, 216, 188), sp)
            d.rectangle([3, 5, W - 5, 7], fill=(110, 70, 40))
            d.arc([W - 6, 7, W - 2, H - 6], 270, 90, fill=(214, 200, 176))
        else:
            body(d, (3, 5, W - 5, H - 3), (250, 250, 250), sp)
            d.rectangle([3, 5, W - 5, 7], fill=sh(accent, -0.3))
    else:
        # 나머지 가구: 원본 디테일 유지 + 테마 재질(v3)
        return None
    return im



def detail_transfer(new_im, orig_path):
    """새 실루엣(모양)에 원본 스프라이트의 명암 디테일을 입힌다.

    모양은 테마별로 새로 그렸지만, 그대로 두면 밋밋하다. 원본 픽셀의 밝기 구조를
    곱셈 팩터로 옮겨 판금 이음매·원단 주름·하이라이트 같은 디테일을 되살린다.
    """
    try:
        orig = Image.open(orig_path).convert("RGBA")
    except Exception:
        return new_im
    if orig.size != new_im.size:
        orig = orig.resize(new_im.size, Image.NEAREST)
    src = new_im.load()
    o = orig.load()
    W, H = new_im.size
    for y in range(H):
        for x in range(W):
            r, g, b, a = src[x, y]
            if a == 0:
                continue
            orr, og, ob, oa = o[x, y]
            if oa == 0:
                continue
            l = (0.299 * orr + 0.587 * og + 0.114 * ob) / 255.0
            f = 0.74 + 0.54 * l
            src[x, y] = (min(255, int(r * f)), min(255, int(g * f)), min(255, int(b * f)), a)
    return new_im


def themed_sprite(orig_path, pal, sp):
    """원본 그림의 실루엣·디테일은 그대로 두고, 재질 색 + 테마 표면 구조만 입힌다.

    v4 초기 방식(직접 그린 도형)은 실루엣이 뭉개져 '이상한 에셋'이 됐다.
    이 방식은 원본 픽셀 알파를 마스크로 써서 판자·육각·비늘·거미줄 같은 구조만 덧칠한다.
    """
    base = V3.recolor_material(Image.open(orig_path), pal)
    W, H = base.size
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    col = tuple(int(c * 0.55) for c in rgb(pal["wood"]))
    surface(od, (0, 0, W - 1, H - 1), col, sp, 1)
    # 표면 구조를 60% 투명도로 얹고, 원본 알파로 잘라 실루엣을 유지한다
    overlay.putalpha(overlay.split()[3].point(lambda a: int(a * 0.45)))
    mask = base.split()[3]
    clipped = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    clipped.paste(overlay, (0, 0), mask)
    out = Image.alpha_composite(base, clipped)
    return out


def harmonious_floor(pal):
    """테마 바닥색을 '한 팔레트 안'에서 만든다.

    예전에는 바닥 타일 1·4·7·9 를 서로 다른 색상(빨강·초록·파랑)으로 칠해서
    방이 네 가지 원색으로 갈라져 보였다("이거 왜이래"의 원인).
    이제 테마의 나무/강조색 색상(hue)을 기준으로 밝기만 조금씩 달리한 톤 4개를 쓴다.
    """
    import colorsys
    def hsv(hexstr):
        r, g, b = [c / 255.0 for c in rgb(hexstr)]
        h, s, v = colorsys.rgb_to_hsv(r, g, b)
        return h * 360.0, s, v
    h, s, v = hsv(pal["wood"])
    ha, sa, va = hsv(pal["accent"])
    base_s = min(0.42, max(0.22, s * 0.9))
    base_b = max(-6, min(14, int((v - 0.5) * 40)))
    # 네 타일 모두 '같은 색상 계열'에서 밝기·채도만 달리한다(방이 원색으로 갈라지지 않게)
    variants = {
        "1": (h, base_s, base_b),
        "4": (h + 4, base_s * 0.82, base_b + 5),
        "7": (h - 5, base_s * 0.9, base_b - 3),
        "9": (h + 2, base_s * 0.66, base_b + 9),
    }
    out = {}
    for k, (hh, ss, bb) in variants.items():
        out[k] = {"h": round(hh % 360, 1), "s": round(ss * 100, 1), "b": int(bb), "c": 0}
    return out

def preview(L, name, out, th):
    T = 16
    sp = shape_of(th)
    img = Image.new("RGBA", (COLS * T, ROWS * T), (14, 14, 22, 255))
    d = ImageDraw.Draw(img)

    def tile_rgb(cv):
        if not cv:
            return (200, 194, 180)
        r, g, b = V3.colorsys.hsv_to_rgb(float(cv.get("h", 0)) / 360.0,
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
            d.rectangle([c * T, r * T, c * T + T - 1, r * T + T - 1], outline=sh(col, -0.12))
    sizes = {k: (w, h) for (k, _l, w, h) in th["extras"]}
    for f in sorted(L["furniture"], key=lambda f: (f["row"], f["col"])):
        if f["type"] in sizes:
            im = V3.draw_extra(f["type"], *sizes[f["type"]], th["pal"])
        else:
            meta = CAT.get(f["type"])
            if not meta:
                continue
            w = max(1, int(meta.get("width", 16)) // 16)
            h = max(1, int(meta.get("height", 16)) // 16)
            src_p = WEB / "assets" / meta["furniturePath"] if meta.get("furniturePath") else None
            if th["key"] == "office" or src_p is None or not src_p.is_file():
                im = None
            else:
                im = themed_sprite(src_p, th["pal"], sp)
            if im is None:
                src = WEB / "assets" / meta["furniturePath"]
                im = V3.recolor_material(Image.open(src), th["pal"]) if src.is_file() else None
            if im is None:
                continue
        img.alpha_composite(im, (f["col"] * T, f["row"] * T))
    img = img.resize((img.width * 3, img.height * 3), Image.NEAREST)
    ImageDraw.Draw(img).text((10, 8), name, fill=(255, 244, 210))
    img.save(out)


def main():
    OUT.mkdir(exist_ok=True)
    print("%-10s 모양재작성 재색칠 팩 미리보기")
    for th in THEMES:
        folder = OUT / th["key"]
        if folder.exists():
            shutil.rmtree(folder)
        (folder / "assets").mkdir(parents=True)
        th = dict(th)
        th["colors"] = harmonious_floor(th["pal"])
        L = V3.themed_layout(th)
        (folder / "layout.json").write_text(json.dumps(L, ensure_ascii=False), "utf-8")
        (folder / "theme.json").write_text(json.dumps(
            {"key": th["key"], "name": th["name"], "desc": th["desc"], "palette": th["pal"],
             "motif": th["motif"], "shape": shape_of(th), "areas": [a[0] for a in th["areas"]]},
            ensure_ascii=False, indent=2), "utf-8")
        sp = shape_of(th)
        drawn = recol = 0
        for c in CATALOG:
            w = max(1, int(c.get("width", 16)) // 16)
            h = max(1, int(c.get("height", 16)) // 16)
            if th["key"] == "office":
                continue                                  # 기본 사무실은 원본 그림을 그대로 쓴다
            src_p = WEB / "assets" / c["furniturePath"] if c.get("furniturePath") else None
            if src_p is not None and src_p.is_file():
                im = themed_sprite(src_p, th["pal"], sp)  # 원본 실루엣 유지 + 테마 재질/표면
                drawn += 1
            else:
                im = draw_shape(c["id"], w, h, th["pal"], sp)
            if im is None:
                im = Image.new("RGBA", (16 * w, 16 * h), rgb(th["pal"]["metal"]))
            dd = folder / "assets" / c["id"]
            dd.mkdir(parents=True, exist_ok=True)
            im.save(dd / (c["id"] + ".png"))
            (dd / "manifest.json").write_text(json.dumps(
                {"id": c["id"], "name": th["name"] + " " + (c.get("name") or c["id"]),
                 "width": c.get("width", 16), "height": c.get("height", 16)}, ensure_ascii=False), "utf-8")
        for (key, label, w, h) in th["extras"]:
            dd = folder / "assets" / key
            dd.mkdir(parents=True, exist_ok=True)
            V3.draw_extra(key, w, h, th["pal"]).save(dd / (key + ".png"))
            (dd / "manifest.json").write_text(json.dumps(
                {"id": key, "name": label, "width": w, "height": h}, ensure_ascii=False), "utf-8")
        pv = folder / "preview.png"
        preview(L, th["name"], pv, th)
        ncol = len(Image.open(pv).convert("RGB").getcolors(999999) or [])
        (folder / "README.txt").write_text(
            "%s — %s\n\n"
            "1) assets 폴더를 [외부 에셋]에서 가져오기 → 가구 '모양'과 색이 이 테마로 전부 바뀝니다.\n"
            "2) 하단 [🎨 레이아웃]에서 이 테마를 눌러 적용 → 즉시 새로고침됩니다.\n"
            "모양 규칙: 모서리=%s · 다리=%s · 표면=%s · 장식=%s\n"
            % (th["name"], th["desc"], sp["corner"], sp["legs"], sp["surface"], sp["deco"]), "utf-8")
        print("%-10s %6d %6d %4d %6d" % (th["name"], drawn, recol,
                                         len(list((folder / "assets").glob("*/manifest.json"))), ncol))
    print("생성:", OUT)


if __name__ == "__main__":
    sys.exit(main())
