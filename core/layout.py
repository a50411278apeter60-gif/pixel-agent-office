"""core/layout — 원본 core/src/layout/{types,tiles,sections}.ts 대응.

원본의 타일 규약을 그대로 쓴다.
  VOID = 255, WALL = 0, FLOOR_1..FLOOR_9 = 1..9
ColorValue 는 {h,s,b,c,colorize} (hue/saturation/brightness + colorize 플래그).
"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Any


class TileType:
    VOID = 255
    WALL = 0
    FLOOR_1 = 1
    FLOOR_2 = 2
    FLOOR_3 = 3
    FLOOR_4 = 4
    FLOOR_5 = 5
    FLOOR_6 = 6
    FLOOR_7 = 7
    FLOOR_8 = 8
    FLOOR_9 = 9

    ALL = (VOID, WALL, 1, 2, 3, 4, 5, 6, 7, 8, 9)

    @staticmethod
    def is_floor(t: int) -> bool:
        return 1 <= int(t) <= 9


@dataclass
class ColorValue:
    """원본 layout/types.ts 의 ColorValue."""
    h: int = 30
    s: int = 30
    b: int = 0
    c: int = 0
    colorize: bool = True

    def clamp(self) -> "ColorValue":
        self.h = int(self.h) % 360
        self.s = max(0, min(100, int(self.s)))
        self.b = max(-50, min(50, int(self.b)))
        self.c = max(0, min(100, int(self.c)))
        return self

    def css(self) -> str:
        """h/s/b 를 CSS rgb 로. brightness 는 lightness 50 기준 오프셋."""
        import colorsys
        h = (self.h % 360) / 360.0
        s = max(0, min(100, self.s)) / 100.0
        l = max(0.0, min(1.0, 0.5 + self.b / 200.0))
        r, g, b = colorsys.hls_to_rgb(h, l, s)
        return f"rgb({int(r*255)},{int(g*255)},{int(b*255)})"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @staticmethod
    def from_dict(d: dict[str, Any] | None) -> "ColorValue":
        d = d or {}
        return ColorValue(
            h=int(d.get("h", 30)), s=int(d.get("s", 30)), b=int(d.get("b", 0)),
            c=int(d.get("c", 0)), colorize=bool(d.get("colorize", True)),
        ).clamp()


@dataclass
class PlacedFurniture:
    """원본 layout/types.ts 의 PlacedFurniture."""
    uid: str
    type: str
    col: int
    row: int
    color: ColorValue | None = None

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"uid": self.uid, "type": self.type, "col": self.col, "row": self.row}
        if self.color:
            out["color"] = self.color.to_dict()
        return out

    @staticmethod
    def from_dict(d: dict[str, Any]) -> "PlacedFurniture":
        return PlacedFurniture(
            uid=str(d.get("uid") or f"f{abs(hash((d.get('type'), d.get('col'), d.get('row')))) % 100000}"),
            type=str(d.get("type", "desk")),
            col=int(d.get("col", 0)), row=int(d.get("row", 0)),
            color=ColorValue.from_dict(d["color"]) if d.get("color") else None,
        )


@dataclass
class Area:
    """원본의 Areas (구역 라벨)."""
    id: str
    name: str
    col: int
    row: int
    w: int
    h: int
    color: str = "#6ec8dc"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Layout:
    """오피스 레이아웃. 원본은 JSON 으로 내보내고 불러온다."""
    cols: int = 24
    rows: int = 15
    tiles: list[int] = field(default_factory=list)
    furniture: list[PlacedFurniture] = field(default_factory=list)
    areas: list[Area] = field(default_factory=list)
    # 테마 색: 타일별 색(ColorValue)과 구역 타일 매핑. 원본 UI 는 이 값을 그대로 그린다.
    tile_colors: list = field(default_factory=list)
    area_tiles: list = field(default_factory=list)

    def __post_init__(self) -> None:
        n = self.cols * self.rows
        if len(self.tiles) != n:
            self.tiles = (list(self.tiles) + [TileType.VOID] * n)[:n]

    # ---- 타일 ----
    def idx(self, col: int, row: int) -> int:
        return row * self.cols + col

    def in_bounds(self, col: int, row: int) -> bool:
        return 0 <= col < self.cols and 0 <= row < self.rows

    def tile(self, col: int, row: int) -> int:
        if not self.in_bounds(col, row):
            return TileType.VOID
        return self.tiles[self.idx(col, row)]

    def set_tile(self, col: int, row: int, t: int) -> bool:
        """원본 layout/editOps/tiles.ts 의 setTile 대응."""
        if not self.in_bounds(col, row) or int(t) not in TileType.ALL:
            return False
        self.tiles[self.idx(col, row)] = int(t)
        return True

    def fill(self, t: int) -> None:
        self.tiles = [int(t)] * (self.cols * self.rows)

    # ---- 가구 ----
    def place(self, f: PlacedFurniture) -> None:
        self.furniture = [x for x in self.furniture if x.uid != f.uid] + [f]

    def remove(self, uid: str) -> bool:
        before = len(self.furniture)
        self.furniture = [x for x in self.furniture if x.uid != uid]
        return len(self.furniture) != before

    def furniture_at(self, col: int, row: int) -> PlacedFurniture | None:
        for f in self.furniture:
            if f.col == col and f.row == row:
                return f
        return None

    # ---- 직렬화 (원본 exportLayout / importLayout) ----
    def to_dict(self) -> dict[str, Any]:
        return {
            "cols": self.cols, "rows": self.rows, "tiles": list(self.tiles),
            "furniture": [f.to_dict() for f in self.furniture],
            "areas": [a.to_dict() for a in self.areas],
            "tileColors": list(self.tile_colors) or [None] * len(self.tiles),
            "areaTiles": list(self.area_tiles) or [None] * len(self.tiles),
        }

    @staticmethod
    def from_dict(d: dict[str, Any] | None) -> "Layout":
        d = d or {}
        lay = Layout(
            cols=int(d.get("cols", 24)), rows=int(d.get("rows", 15)),
            tiles=[int(x) for x in (d.get("tiles") or [])],
            furniture=[PlacedFurniture.from_dict(x) for x in (d.get("furniture") or []) if isinstance(x, dict)],
            areas=[Area(**x) for x in (d.get("areas") or []) if isinstance(x, dict) and "name" in x],
        )
        lay.tile_colors = list(d.get("tileColors") or [])
        lay.area_tiles = list(d.get("areaTiles") or [])
        if lay.tile_colors and len(lay.tile_colors) != len(lay.tiles):
            lay.tile_colors = (lay.tile_colors + [None] * len(lay.tiles))[:len(lay.tiles)]
        if lay.area_tiles and len(lay.area_tiles) != len(lay.tiles):
            lay.area_tiles = (lay.area_tiles + [None] * len(lay.tiles))[:len(lay.tiles)]
        return lay
