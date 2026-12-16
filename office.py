"""
office.py -- 사무실 타일맵, 가구, 길찾기(A*), 픽셀 렌더링 + 디테일 효과
(창밖 하늘/시계/조명/먼지/커피 김/그림자 등은 전부 코드로 그립니다)
"""

from __future__ import annotations

import datetime
import heapq
import math
import random

import pygame

TILE = 16
COLS, ROWS = 24, 15
WORLD_W, WORLD_H = COLS * TILE, ROWS * TILE  # 384 x 240

FLOOR, WALL, BLOCK = 0, 1, 2

# ---- 팔레트 ----
C_WALL_TOP = (74, 84, 108)
C_WALL_FACE = (52, 60, 80)
C_WALL_TRIM = (40, 46, 62)
C_FLOOR_A = (206, 186, 152)
C_FLOOR_B = (198, 178, 144)
C_FLOOR_LINE = (180, 160, 130)
C_DESK = (176, 122, 74)
C_DESK_TOP = (198, 146, 92)
C_DESK_LEG = (120, 82, 48)
C_MONITOR = (44, 48, 62)
C_SCREEN = (86, 200, 214)
C_CHAIR = (70, 78, 96)
C_PLANT = (86, 168, 96)
C_PLANT_D = (58, 126, 72)
C_POT = (168, 108, 84)
C_COFFEE = (92, 96, 112)
C_RUG = (120, 148, 168)
C_RUG_D = (100, 128, 150)
C_BOARD = (238, 240, 244)
C_SERVER = (58, 62, 78)
C_LED = (120, 240, 140)
C_WOOD = (140, 96, 62)


class Prop:
    def __init__(self, kind, x, y, w=1, h=1, solid=True, sit=None, tag=None):
        self.kind = kind
        self.x, self.y, self.w, self.h = x, y, w, h
        self.solid = solid
        self.sit = sit
        self.tag = tag
        self.tiles = [(x + i, y + j) for i in range(w) for j in range(h)]

    def rect(self):
        return pygame.Rect(self.x * TILE, self.y * TILE, self.w * TILE, self.h * TILE)

    def draw(self, surf: pygame.Surface, t: float):
        px, py = self.x * TILE, self.y * TILE
        w, h = self.w * TILE, self.h * TILE
        k = self.kind

        if k == "desk":
            pygame.draw.rect(surf, (0, 0, 0, 40), (px + 1, py + h - 1, w, 3))
            pygame.draw.rect(surf, C_DESK, (px, py + 4, w, h - 6))
            pygame.draw.rect(surf, C_DESK_TOP, (px, py + 2, w, 6))
            pygame.draw.line(surf, (216, 168, 110), (px, py + 2), (px + w - 1, py + 2))
            pygame.draw.rect(surf, C_DESK_LEG, (px + 2, py + h - 4, 3, 4))
            pygame.draw.rect(surf, C_DESK_LEG, (px + w - 5, py + h - 4, 3, 4))
            # 모니터
            mx = px + w // 2 - 6
            pygame.draw.rect(surf, C_MONITOR, (mx, py - 6, 12, 9))
            pygame.draw.rect(surf, C_SCREEN, (mx + 1, py - 5, 10, 6))
            # 코드 스크롤(스캔라인)
            for i in range(3):
                yy = py - 5 + int((t * 6 + i * 2) % 6)
                col = (200, 250, 255) if i == 0 else (150, 220, 235)
                pygame.draw.rect(surf, col, (mx + 2, yy, 4 + (i % 2) * 3, 1))
            pygame.draw.rect(surf, C_MONITOR, (mx + 4, py + 3, 4, 2))
            # 키보드 / 서류 / 머그컵
            pygame.draw.rect(surf, (222, 224, 230), (mx - 3, py + 5, 18, 3))
            pygame.draw.rect(surf, (240, 240, 246), (px + 3, py + 6, 5, 4))
            pygame.draw.line(surf, (170, 176, 190), (px + 4, py + 7), (px + 6, py + 7))
            pygame.draw.rect(surf, (232, 120, 96), (px + w - 8, py + 3, 4, 4))
            pygame.draw.rect(surf, (255, 220, 200), (px + w - 7, py + 2, 2, 1))
            if self.tag == "hiring":
                pygame.draw.rect(surf, (250, 236, 150), (px + 4, py - 3, 10, 7))
                pygame.draw.rect(surf, (180, 140, 60), (px + 4, py - 3, 10, 7), 1)
                pygame.draw.rect(surf, (120, 90, 40), (px + 6, py - 1, 6, 1))
                pygame.draw.rect(surf, (120, 90, 40), (px + 6, py + 1, 4, 1))

        elif k == "chair":
            pygame.draw.ellipse(surf, (0, 0, 0, 35), (px + 3, py + 10, 10, 4))
            pygame.draw.rect(surf, C_CHAIR, (px + 4, py + 4, 8, 7))
            pygame.draw.rect(surf, (92, 102, 124), (px + 5, py + 5, 6, 4))
            pygame.draw.rect(surf, (54, 60, 76), (px + 7, py + 11, 2, 2))

        elif k == "plant":
            sway = int(math.sin(t * 1.4 + self.x) * 1)
            pygame.draw.rect(surf, C_POT, (px + 4, py + 9, 8, 6))
            pygame.draw.rect(surf, (196, 132, 104), (px + 4, py + 9, 8, 1))
            pygame.draw.rect(surf, C_PLANT_D, (px + 3 + sway, py + 2, 10, 8))
            pygame.draw.rect(surf, C_PLANT, (px + 5 + sway, py, 6, 8))
            pygame.draw.rect(surf, C_PLANT, (px + 2 + sway, py + 4, 5, 5))
            pygame.draw.rect(surf, (140, 210, 150), (px + 6 + sway, py + 1, 2, 2))

        elif k == "coffee":
            pygame.draw.rect(surf, C_COFFEE, (px, py, w, h))
            pygame.draw.rect(surf, (116, 122, 140), (px, py, w, 4))
            pygame.draw.rect(surf, (30, 34, 44), (px + 4, py + 7, 8, 5))
            pygame.draw.rect(surf, (232, 120, 96), (px + 5, py + 12, 6, 3))
            if int(t * 2) % 2 == 0:
                pygame.draw.rect(surf, (255, 220, 120), (px + w - 5, py + 6, 2, 2))
            pygame.draw.rect(surf, (200, 206, 220), (px + 1, py + 5, 2, 3))

        elif k == "whiteboard":
            pygame.draw.rect(surf, (196, 200, 210), (px, py + 1, w, h - 2))
            pygame.draw.rect(surf, C_BOARD, (px + 2, py + 3, w - 4, h - 6))
            pygame.draw.rect(surf, (120, 140, 200), (px + 4, py + 5, w - 12, 1))
            pygame.draw.rect(surf, (200, 120, 140), (px + 4, py + 8, w - 18, 1))
            pygame.draw.rect(surf, (120, 180, 140), (px + 4, py + 11, w - 15, 1))
            pygame.draw.circle(surf, (232, 150, 110), (px + w - 6, py + 9), 2)
            pygame.draw.rect(surf, (150, 156, 170), (px + 3, py + h - 3, 5, 2))

        elif k == "server":
            pygame.draw.rect(surf, C_SERVER, (px, py, w, h))
            for j in range(3):
                pygame.draw.rect(surf, (76, 82, 100), (px + 1, py + 2 + j * 6, w - 2, 5))
                on = (int(t * 5) + j) % 3 != 0
                pygame.draw.rect(surf, C_LED if on else (60, 80, 70), (px + w - 4, py + 3 + j * 6, 2, 2))
                pygame.draw.rect(surf, (46, 50, 64), (px + 2, py + 3 + j * 6, w - 8, 2))

        elif k == "cooler":
            pygame.draw.rect(surf, (200, 214, 228), (px + 3, py + 2, 10, 6))
            pygame.draw.rect(surf, (120, 160, 200), (px + 4, py + 3, 8, 4))
            bub = int((t * 3) % 5)
            pygame.draw.rect(surf, (200, 230, 250), (px + 6, py + 6 - bub // 2, 1, 1))
            pygame.draw.rect(surf, (168, 176, 188), (px + 4, py + 8, 8, 7))
            pygame.draw.rect(surf, (140, 150, 164), (px + 5, py + 9, 6, 2))

        elif k == "bookshelf":
            pygame.draw.rect(surf, C_WOOD, (px, py, w, h))
            pygame.draw.rect(surf, (168, 122, 80), (px, py, w, 2))
            rng = random.Random(self.x * 31)
            for i in range(w // 5):
                col = rng.choice([(196, 96, 96), (96, 140, 196), (196, 176, 96), (110, 190, 130)])
                pygame.draw.rect(surf, col, (px + 2 + i * 5, py + 3, 4, h - 6))

        elif k == "rug":
            pygame.draw.rect(surf, C_RUG, (px, py, w, h))
            pygame.draw.rect(surf, C_RUG_D, (px + 2, py + 2, w - 4, h - 4), 1)
            pygame.draw.rect(surf, (132, 160, 180), (px + 5, py + 5, w - 10, h - 10), 1)

        elif k == "table":
            pygame.draw.rect(surf, (0, 0, 0, 40), (px + 2, py + h - 2, w - 4, 3))
            pygame.draw.rect(surf, (166, 116, 74), (px, py, w, h))
            pygame.draw.rect(surf, (192, 140, 92), (px, py, w, 4))
            # 회의 서류/노트북
            pygame.draw.rect(surf, (238, 238, 244), (px + 6, py + 8, 10, 8))
            pygame.draw.rect(surf, (200, 204, 214), (px + 7, py + 9, 8, 1))
            pygame.draw.rect(surf, (200, 204, 214), (px + 7, py + 11, 6, 1))
            pygame.draw.rect(surf, (60, 66, 84), (px + w - 24, py + 6, 12, 8))
            pygame.draw.rect(surf, (86, 200, 214), (px + w - 23, py + 7, 10, 5))
            pygame.draw.rect(surf, (232, 120, 96), (px + w - 10, py + 12, 4, 4))

        elif k == "door":
            pygame.draw.rect(surf, (150, 106, 66), (px, py, w, h))
            pygame.draw.rect(surf, (186, 140, 92), (px + 1, py + 1, w - 2, h - 2))
            pygame.draw.rect(surf, (150, 106, 66), (px + w // 2, py + 1, 1, h - 2))
            pygame.draw.circle(surf, (240, 214, 140), (px + w - 4, py + h // 2), 1)

        elif k == "mat":
            pygame.draw.rect(surf, (86, 92, 108), (px + 1, py + 4, w - 2, h - 6))
            pygame.draw.rect(surf, (110, 118, 136), (px + 2, py + 5, w - 4, h - 8))

        elif k == "window":
            # 창틀 + 시간대별 하늘
            pygame.draw.rect(surf, (196, 200, 210), (px, py, w, h))
            sky = _sky_colors(t)
            inner = pygame.Rect(px + 2, py + 2, w - 4, h - 4)
            pygame.draw.rect(surf, sky[0], inner)
            pygame.draw.rect(surf, sky[1], (inner.x, inner.y + inner.h // 2, inner.w, inner.h - inner.h // 2))
            hour = datetime.datetime.now().hour
            if 6 <= hour < 19:
                # 해
                sx = inner.x + 4 + int((hour - 6) / 13 * (inner.w - 10))
                pygame.draw.circle(surf, (255, 226, 140), (sx, inner.y + 5), 3)
            else:
                # 달 + 별
                pygame.draw.circle(surf, (230, 236, 250), (inner.x + 6, inner.y + 5), 2)
                pygame.draw.circle(surf, sky[0], (inner.x + 7, inner.y + 4), 2)
                for i in range(4):
                    st = random.Random(int(t * 0.7) + i * 7)
                    pygame.draw.rect(
                        surf, (220, 230, 250),
                        (inner.x + 3 + st.randrange(inner.w - 6), inner.y + 2 + st.randrange(inner.h - 4), 1, 1),
                    )
            # 창틀 격자
            pygame.draw.line(surf, (176, 182, 196), (inner.centerx, inner.y), (inner.centerx, inner.bottom - 1))
            pygame.draw.line(surf, (176, 182, 196), (inner.x, inner.centery), (inner.right - 1, inner.centery))
            pygame.draw.rect(surf, (120, 128, 146), (px, py, w, h), 1)

        elif k == "clock":
            cx, cy = px + TILE // 2, py + TILE // 2
            pygame.draw.circle(surf, (36, 40, 54), (cx, cy), 7)
            pygame.draw.circle(surf, (240, 242, 248), (cx, cy), 6)
            now = datetime.datetime.now()
            ha = math.radians((now.hour % 12) * 30 + now.minute * 0.5 - 90)
            ma = math.radians(now.minute * 6 - 90)
            pygame.draw.line(surf, (40, 44, 60), (cx, cy), (cx + math.cos(ha) * 3.2, cy + math.sin(ha) * 3.2), 1)
            pygame.draw.line(surf, (200, 70, 70), (cx, cy), (cx + math.cos(ma) * 4.6, cy + math.sin(ma) * 4.6), 1)
            pygame.draw.rect(surf, (40, 44, 60), (cx, cy, 1, 1))

        elif k == "lamp":
            # 벽 상단 고정 조명 + 빛 번짐
            pygame.draw.rect(surf, (60, 66, 84), (px + 5, py, 6, 3))
            pygame.draw.rect(surf, (250, 232, 170), (px + 4, py + 3, 8, 3))
            pygame.draw.rect(surf, (255, 246, 210), (px + 6, py + 4, 4, 1))

        elif k == "sofa":
            pygame.draw.rect(surf, (0, 0, 0, 40), (px + 1, py + h - 2, w, 3))
            pygame.draw.rect(surf, (86, 104, 138), (px, py + 2, w, h - 4))
            pygame.draw.rect(surf, (108, 128, 166), (px, py, w, h // 2))
            pygame.draw.rect(surf, (128, 148, 186), (px + 2, py + 2, w - 4, 2))
            pygame.draw.rect(surf, (70, 86, 116), (px, py, 3, h))
            pygame.draw.rect(surf, (70, 86, 116), (px + w - 3, py, 3, h))
            pygame.draw.rect(surf, (156, 128, 96), (px + 4, py + h - 4, 2, 2))
            pygame.draw.rect(surf, (156, 128, 96), (px + w - 6, py + h - 4, 2, 2))

        elif k == "vending":
            pygame.draw.rect(surf, (0, 0, 0, 40), (px + 1, py + h - 2, w, 3))
            pygame.draw.rect(surf, (58, 66, 88), (px, py, w, h))
            pygame.draw.rect(surf, (232, 240, 248), (px + 2, py + 2, w - 4, h // 2))
            for r in range(2):
                for c in range(3):
                    col = [(226, 96, 88), (96, 168, 226), (226, 196, 96)][(r + c) % 3]
                    pygame.draw.rect(surf, col, (px + 3 + c * 4, py + 3 + r * 4, 3, 3))
            pygame.draw.rect(surf, (36, 42, 58), (px + 2, py + h // 2 + 3, w - 4, 4))
            if int(t * 2) % 2 == 0:
                pygame.draw.rect(surf, (120, 240, 180), (px + w - 5, py + h // 2 + 4, 2, 2))

        elif k == "printer":
            pygame.draw.rect(surf, (0, 0, 0, 40), (px + 1, py + h - 2, w, 3))
            pygame.draw.rect(surf, (198, 202, 212), (px, py + 3, w, h - 5))
            pygame.draw.rect(surf, (168, 172, 184), (px, py + 3, w, 2))
            pygame.draw.rect(surf, (238, 240, 246), (px + 2, py, w - 4, 4))
            pygame.draw.rect(surf, (86, 200, 214), (px + 2, py + h - 5, w - 4, 2))
            if int(t * 3) % 2 == 0:
                pygame.draw.rect(surf, (250, 250, 250), (px + w // 2 - 2, py + 1, 4, 2))

        elif k == "tv":
            pygame.draw.rect(surf, (36, 42, 58), (px, py, w, h))
            pygame.draw.rect(surf, (16, 20, 30), (px + 1, py + 1, w - 2, h - 2))
            pygame.draw.rect(surf, (46, 120, 150), (px + 2, py + 2, w - 4, h - 5))
            for i in range(3):
                yy = py + 3 + int((t * 8 + i * 2) % max(1, h - 6))
                pygame.draw.rect(surf, (150, 220, 240), (px + 3, yy, (w - 8) // (i + 1), 1))
            pygame.draw.rect(surf, (60, 66, 84), (px + w // 2 - 3, py + h, 6, 2))

        elif k == "cabinet":
            pygame.draw.rect(surf, (0, 0, 0, 40), (px + 1, py + h - 2, w, 3))
            pygame.draw.rect(surf, (142, 148, 164), (px, py, w, h))
            pygame.draw.rect(surf, (166, 172, 188), (px + 1, py + 1, w - 2, h - 2))
            for r in range(2):
                yy = py + 3 + r * (h // 2)
                pygame.draw.rect(surf, (120, 126, 142), (px + 2, yy, w - 4, h // 2 - 4))
                pygame.draw.rect(surf, (206, 210, 220), (px + w // 2 - 2, yy + 2, 4, 1))

        elif k == "art":
            pygame.draw.rect(surf, (58, 64, 82), (px, py, w, h))
            pygame.draw.rect(surf, (232, 226, 210), (px + 1, py + 1, w - 2, h - 2))
            pygame.draw.rect(surf, (108, 156, 196), (px + 2, py + 2, w - 4, h - 6))
            pygame.draw.rect(surf, (236, 196, 132), (px + 2, py + h - 5, w - 4, 3))
            pygame.draw.rect(surf, (250, 250, 240), (px + 3, py + 3, 2, 2))

        elif k == "cable":
            pygame.draw.rect(surf, (72, 78, 96), (px, py + h // 2 - 1, w, 2))
            for i in range(0, w, 6):
                pygame.draw.rect(surf, (54, 60, 76), (px + i, py + h // 2 - 2, 3, 4))

        elif k == "poster":
            pygame.draw.rect(surf, (60, 66, 84), (px, py, w, h))
            pygame.draw.rect(surf, (232, 150, 110), (px + 1, py + 1, w - 2, h - 2))
            pygame.draw.rect(surf, (250, 240, 220), (px + 3, py + 3, w - 6, h - 8))
            pygame.draw.rect(surf, (86, 132, 196), (px + 4, py + 4, w - 8, 3))
            pygame.draw.rect(surf, (120, 130, 150), (px + 4, py + 9, w - 10, 1))


def _sky_colors(t: float):
    """현재 시각에 따른 창밖 하늘색 (위, 아래)."""
    hour = datetime.datetime.now().hour + datetime.datetime.now().minute / 60
    if 6 <= hour < 9:
        return (250, 190, 150), (255, 226, 180)     # 아침
    if 9 <= hour < 17:
        return (140, 200, 236), (200, 232, 248)     # 낮
    if 17 <= hour < 20:
        return (232, 150, 130), (250, 200, 150)     # 노을
    return (28, 34, 60), (52, 62, 96)               # 밤


class Office:
    def __init__(self, seed: int = 7):
        self.rng = random.Random(seed)
        self.grid = [[FLOOR] * COLS for _ in range(ROWS)]
        for x in range(COLS):
            self.grid[0][x] = WALL
            self.grid[ROWS - 1][x] = WALL
        for y in range(ROWS):
            self.grid[y][0] = WALL
            self.grid[y][COLS - 1] = WALL
        self.grid[ROWS - 1][11] = FLOOR
        self.grid[ROWS - 1][12] = FLOOR

        self.props: list[Prop] = []
        self.desks: list[Prop] = []
        self.lamps: list[tuple[int, int]] = []
        self.dust = [
            {"x": self.rng.uniform(0, WORLD_W), "y": self.rng.uniform(16, WORLD_H),
             "s": self.rng.uniform(2, 7), "p": self.rng.uniform(0, 6.28)}
            for _ in range(46)
        ]
        self.steam: list[dict] = []
        self._build()
        self.blocked = self._blocked_set()

    # ------------------------------------------------------------- setup --
    def _build(self):
        add = self.props.append

        # 벽면 디테일
        add(Prop("window", 4, 0, 4, 1))
        add(Prop("clock", 15, 0))
        add(Prop("poster", 20, 0))
        add(Prop("whiteboard", 9, 1, 3, 1))
        add(Prop("coffee", 18, 1, 2, 1))
        for lx in (5, 11, 17):
            add(Prop("lamp", lx, 1, 1, 1, solid=False))
            self.lamps.append((lx * TILE + TILE // 2, 24))

        # 소품
        add(Prop("plant", 1, 1))
        add(Prop("plant", 22, 1))
        add(Prop("cooler", 1, 6))
        add(Prop("server", 22, 6, 1, 2))
        add(Prop("plant", 1, 13))
        add(Prop("plant", 22, 13))
        add(Prop("bookshelf", 13, 12, 3, 1))
        add(Prop("plant", 9, 12))
        add(Prop("rug", 8, 6, 6, 4, solid=False))
        add(Prop("mat", 11, 13, 2, 1, solid=False))
        add(Prop("door", 11, ROWS - 1, 2, 1, solid=False))

        # --- 추가 가구/소품 (사무실 꾸미기) ---
        add(Prop("sofa", 2, 9, 3, 1))            # 라운지 소파
        add(Prop("vending", 21, 10, 1, 2))       # 자판기
        add(Prop("printer", 19, 12, 2, 1))       # 복합기
        add(Prop("tv", 16, 0, 2, 1))             # 사내 뉴스 보드
        add(Prop("cabinet", 5, 12, 1, 2))        # 서류 캐비닛
        add(Prop("art", 3, 0, 2, 1))             # 액자
        add(Prop("art", 18, 0, 2, 1))
        add(Prop("cable", 8, 11, 6, 1, solid=False))  # 바닥 케이블 트레이
        add(Prop("plant", 15, 12))

        # 회의 테이블
        add(Prop("table", 9, 7, 4, 2))
        for cx, cy in [(8, 7), (13, 8), (10, 9), (12, 9)]:
            add(Prop("chair", cx, cy, 1, 1, solid=False))

        # 책상 6개 (마지막은 채용 중 = 빈 자리)
        specs = [(3, 3), (8, 3), (13, 3), (18, 3), (3, 10), (18, 10)]
        for i, (dx, dy) in enumerate(specs):
            tag = "hiring" if i == 5 else None
            d = Prop("desk", dx, dy, 2, 1, sit=(dx, dy + 1), tag=tag)
            self.desks.append(d)
            add(d)
            add(Prop("chair", dx, dy + 1, solid=False))

    def _blocked_set(self) -> set[tuple[int, int]]:
        s = set()
        for y in range(ROWS):
            for x in range(COLS):
                if self.grid[y][x] == WALL:
                    s.add((x, y))
        for p in self.props:
            if p.solid:
                s.update(p.tiles)
        return s

    # -------------------------------------------------------------- util --
    def walkable(self, tx: int, ty: int) -> bool:
        return 0 <= tx < COLS and 0 <= ty < ROWS and (tx, ty) not in self.blocked

    def random_walkable(self) -> tuple[int, int]:
        for _ in range(600):
            x = self.rng.randrange(1, COLS - 1)
            y = self.rng.randrange(2, ROWS - 1)
            if self.walkable(x, y):
                return x, y
        return 12, 8

    def coffee_point(self) -> tuple[int, int]:
        for tx, ty in [(18, 2), (19, 2), (17, 2)]:
            if self.walkable(tx, ty):
                return tx, ty
        return self.random_walkable()

    def sofa_point(self) -> tuple[int, int]:
        """소파 앞자리 (없으면 조용한 구석)."""
        for tx, ty in [(2, 10), (3, 10), (4, 10), (2, 9)]:
            if self.walkable(tx, ty):
                return tx, ty
        return self.random_walkable()

    def meeting_point(self) -> tuple[int, int]:
        for tx, ty in [(10, 9), (12, 9), (8, 7), (13, 8)]:
            if self.walkable(tx, ty):
                return tx, ty
        return self.random_walkable()

    # -------------------------------------------------------------- A* ----
    def path(self, start, goal) -> list[tuple[int, int]]:
        if start == goal:
            return []
        if not self.walkable(*goal):
            goal = self._nearest_walkable(goal)
        open_heap = [(0, 0, start)]
        came: dict = {}
        cost = {start: 0}
        while open_heap:
            _, g, cur = heapq.heappop(open_heap)
            if cur == goal:
                out = [cur]
                while cur in came:
                    cur = came[cur]
                    out.append(cur)
                out.reverse()
                return out[1:]
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nx, ny = cur[0] + dx, cur[1] + dy
                if not self.walkable(nx, ny):
                    continue
                ng = g + 1
                if ng < cost.get((nx, ny), 1 << 30):
                    cost[(nx, ny)] = ng
                    came[(nx, ny)] = cur
                    h = abs(nx - goal[0]) + abs(ny - goal[1])
                    heapq.heappush(open_heap, (ng + h, ng, (nx, ny)))
        return []

    def _nearest_walkable(self, tile):
        tx, ty = tile
        for r in range(1, 4):
            for dx in range(-r, r + 1):
                for dy in range(-r, r + 1):
                    if self.walkable(tx + dx, ty + dy):
                        return tx + dx, ty + dy
        return self.random_walkable()

    # ------------------------------------------------------------ update --
    def update(self, dt: float):
        for d in self.dust:
            d["y"] -= dt * d["s"]
            d["x"] += math.sin(d["p"] + d["y"] * 0.05) * dt * 3
            if d["y"] < 16:
                d["y"] = WORLD_H - 4
                d["x"] = self.rng.uniform(0, WORLD_W)
            if d["x"] < 0:
                d["x"] = WORLD_W
            elif d["x"] > WORLD_W:
                d["x"] = 0

        # 커피 머신 김
        if self.rng.random() < dt * 3:
            self.steam.append({"x": 18 * TILE + 10, "y": 1 * TILE + 8, "life": 1.6, "vy": -9, "vx": 2})
        for s in self.steam:
            s["life"] -= dt
            s["y"] += s["vy"] * dt
            s["x"] += s["vx"] * dt
        self.steam = [s for s in self.steam if s["life"] > 0]

    # ------------------------------------------------------------ render --
    def draw(self, surf: pygame.Surface, t: float):
        # 바닥 (체커 + 이음선 + 미세 하이라이트)
        for y in range(ROWS):
            for x in range(COLS):
                if self.grid[y][x] == WALL:
                    continue
                col = C_FLOOR_A if (x + y) % 2 == 0 else C_FLOOR_B
                pygame.draw.rect(surf, col, (x * TILE, y * TILE, TILE, TILE))
                pygame.draw.line(surf, C_FLOOR_LINE, (x * TILE, y * TILE + TILE - 1),
                                 (x * TILE + TILE - 1, y * TILE + TILE - 1))

        # 벽
        for y in range(ROWS):
            for x in range(COLS):
                if self.grid[y][x] == WALL:
                    r = pygame.Rect(x * TILE, y * TILE, TILE, TILE)
                    pygame.draw.rect(surf, C_WALL_FACE, r)
                    pygame.draw.rect(surf, C_WALL_TOP, (r.x, r.y, TILE, 5))
                    pygame.draw.line(surf, C_WALL_TRIM, (r.x, r.bottom - 1), (r.right - 1, r.bottom - 1))

        # 러그 -> 나머지 가구 (y 정렬로 자연스러운 겹침)
        for p in self.props:
            if p.kind == "rug":
                p.draw(surf, t)
        for p in sorted(self.props, key=lambda p: (p.y, p.x)):
            if p.kind != "rug":
                p.draw(surf, t)

        # 조명 번짐
        glow = pygame.Surface((WORLD_W, WORLD_H), pygame.SRCALPHA)
        for (lx, ly) in self.lamps:
            for i in range(6, 0, -1):
                r = i * 9
                a = int(5 + (6 - i) * 2.2)
                pygame.draw.circle(glow, (255, 236, 180, a), (lx, ly + 10), r)
        # 시간대 어둡기
        hour = datetime.datetime.now().hour
        dark = 0
        if hour >= 22 or hour < 6:
            dark = 70
        elif hour >= 19:
            dark = 40
        elif hour < 8:
            dark = 22
        if dark:
            pygame.draw.rect(glow, (10, 14, 40, dark), (0, 0, WORLD_W, WORLD_H))
        surf.blit(glow, (0, 0))

        # 먼지 입자
        for d in self.dust:
            a = 40 + int(math.sin(d["p"] + d["y"] * 0.1) * 30)
            pygame.draw.rect(surf, (255, 250, 230), (int(d["x"]), int(d["y"]), 1, 1))

        # 커피 김
        for s in self.steam:
            a = max(0, min(255, int(s["life"] * 130)))
            col = (240, 240, 245)
            pygame.draw.rect(surf, col, (int(s["x"]), int(s["y"]), 1, 1))
            if s["life"] > 0.8:
                pygame.draw.rect(surf, col, (int(s["x"]) + 1, int(s["y"]) - 1, 1, 1))
