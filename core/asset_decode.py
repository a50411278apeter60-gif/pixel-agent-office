"""core/asset_decode — 원본 core/src/assets/pngDecoder.ts 의 파이썬 이식.

PNG 를 SpriteData 로 디코드한다. 인코딩 규약은 원본과 동일:
  ''            = 투명
  '#RRGGBB'     = 불투명
  '#RRGGBBAA'   = 반투명
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from PIL import Image

FLOOR_TILE_SIZE = 16
WALL_PIECE_WIDTH = 16
WALL_PIECE_HEIGHT = 32
WALL_GRID_COLS = 4
WALL_BITMASK_COUNT = 16
CARPET_TILE_SIZE = 16
CARPET_GRID_COLS = 4
CARPET_CASES = 16
PET_FRAME_H = 32
PET_FRAME_W_SMALL = 16
PET_FRAME_W_LARGE = 32


def rgba_to_hex(r: int, g: int, b: int, a: int) -> str:
    if a == 0:
        return ""
    if a == 255:
        return "#%02X%02X%02X" % (r, g, b)
    return "#%02X%02X%02X%02X" % (r, g, b, a)


def _open(path: Path) -> Image.Image:
    return Image.open(path).convert("RGBA")


def png_to_sprite_data(path: Path, width: int | None = None, height: int | None = None):
    """PNG → 2D hex 배열. width/height 를 주면 그 크기로 자른다."""
    im = _open(path)
    w = width or im.width
    h = height or im.height
    px = im.load()
    out = []
    for r in range(h):
        row = []
        for c in range(w):
            if c < im.width and r < im.height:
                row.append(rgba_to_hex(*px[c, r]))
            else:
                row.append("")
        out.append(row)
    return out


def _grid_sprites(im: Image.Image, count: int, piece_w: int, piece_h: int, cols: int):
    px = im.load()
    sprites = []
    for idx in range(count):
        ox = (idx % cols) * piece_w
        oy = (idx // cols) * piece_h
        sprite = []
        for r in range(piece_h):
            row = []
            for c in range(piece_w):
                x, y = ox + c, oy + r
                if x < im.width and y < im.height:
                    row.append(rgba_to_hex(*px[x, y]))
                else:
                    row.append("")
            sprite.append(row)
        sprites.append(sprite)
    return sprites


def parse_wall_png(path: Path):
    """wall_*.png (4×4 그리드, 조각 16×32) → 16개 비트마스크 스프라이트."""
    return _grid_sprites(_open(path), WALL_BITMASK_COUNT, WALL_PIECE_WIDTH, WALL_PIECE_HEIGHT, WALL_GRID_COLS)


def parse_carpet_png(path: Path):
    """carpet_*.png (4×4 그리드, 조각 16×16) → 16개 marching-squares 스프라이트."""
    return _grid_sprites(_open(path), CARPET_CASES, CARPET_TILE_SIZE, CARPET_TILE_SIZE, CARPET_GRID_COLS)


def _sorted_pngs(folder: Path, pattern: str):
    if not folder.is_dir():
        return []
    rx = re.compile(pattern, re.I)
    items = []
    for p in folder.iterdir():
        m = rx.match(p.name)
        if m:
            items.append((int(m.group(1)), p))
    return [p for _, p in sorted(items, key=lambda x: x[0])]


def decode_floors(assets_dir: Path):
    return [png_to_sprite_data(p, FLOOR_TILE_SIZE, FLOOR_TILE_SIZE)
            for p in _sorted_pngs(assets_dir / "floors", r"^floor_(\d+)\.png$")]


def decode_walls(assets_dir: Path):
    return [parse_wall_png(p) for p in _sorted_pngs(assets_dir / "walls", r"^wall_(\d+)\.png$")]


def decode_carpets(assets_dir: Path):
    return [parse_carpet_png(p) for p in _sorted_pngs(assets_dir / "carpets", r"^carpet_(\d+)\.png$")]


def decode_furniture(assets_dir: Path, catalog):
    """카탈로그의 furniturePath PNG 를 전부 디코드한다."""
    sprites = {}
    for entry in catalog:
        rel = entry.get("furniturePath")
        if not rel:
            continue
        p = assets_dir / rel
        if not p.is_file():
            continue
        try:
            sprites[entry["id"]] = png_to_sprite_data(p, int(entry.get("width") or 0) or None,
                                                      int(entry.get("height") or 0) or None)
        except Exception:
            continue
    return sprites


def decode_pets(assets_dir: Path):
    """pets/<name>/*.png → (frames, names). 원본 PET 96×96 레이아웃."""
    pets_dir = assets_dir / "pets"
    frames, names = [], []
    if not pets_dir.is_dir():
        return frames, names
    for sub in sorted([d for d in pets_dir.iterdir() if d.is_dir()]):
        pngs = sorted(sub.glob("*.png"))
        if not pngs:
            continue
        im = _open(pngs[0])
        walk_down = _grid_sprites(im, 3, PET_FRAME_W_SMALL, PET_FRAME_H, 6)
        idle_down = _grid_sprites_off(im, 3, PET_FRAME_W_SMALL, PET_FRAME_H, 3, 0)
        walk_up = _grid_sprites_off(im, 3, PET_FRAME_W_SMALL, PET_FRAME_H, 6, PET_FRAME_H)
        idle_up = _grid_sprites_off(im, 3, PET_FRAME_W_SMALL, PET_FRAME_H, 3, PET_FRAME_H)
        walk_right = _grid_sprites_off(im, 3, PET_FRAME_W_LARGE, PET_FRAME_H, 3, PET_FRAME_H * 2)
        frames.append({"walkDown": walk_down, "idleDown": idle_down, "walkUp": walk_up,
                       "idleUp": idle_up, "walkRight": walk_right})
        names.append(sub.name)
    return frames, names


def _grid_sprites_off(im: Image.Image, count: int, piece_w: int, piece_h: int, cols: int, y_off: int):
    px = im.load()
    sprites = []
    for idx in range(count):
        ox = (idx % cols) * piece_w
        oy = y_off + (idx // cols) * piece_h
        sprite = []
        for r in range(piece_h):
            row = []
            for c in range(piece_w):
                x, y = ox + c, oy + r
                if x < im.width and y < im.height:
                    row.append(rgba_to_hex(*px[x, y]))
                else:
                    row.append("")
            sprite.append(row)
        sprites.append(sprite)
    return sprites
