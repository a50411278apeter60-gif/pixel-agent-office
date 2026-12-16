"""
sprite.py -- 캐릭터 스프라이트 엔진 (12 x 20 px, 4방향, 걷기 2프레임, 눈 깜빡임)

- 외곽선(1px) + 그림자 + 림라이트로 어떤 바닥에서도 또렷하게
- 헤어스타일 6종 / 의상 4종 / 액세서리 6종 (안경·헤드폰·모자·마스크·선글라스)
- 정면(down) · 뒷면(up) · 좌우 프로필(left/right), 뒷면은 헤어가 얼굴을 덮는다
"""

from __future__ import annotations

import pygame

from custom import ACC, HAIR, HAIR_STYLE, OUTFIT, SHIRT, SKIN

OUTLINE = (24, 24, 36)
SHOE = (44, 46, 62)
SHOE_HI = (92, 96, 118)
BELT = (52, 46, 44)
TIE = (196, 84, 92)
MASK = (232, 236, 244)
GLASS = (236, 240, 250)
GLASS_TINT = (150, 214, 228)
DARKLENS = (32, 34, 48)

W, H = 12, 20


def shade(c, f: float):
    return tuple(max(0, min(255, int(v * f))) for v in c)


def _r(s, c, x, y, w, h):
    pygame.draw.rect(s, c, (int(x), int(y), int(w), int(h)))


def draw_agent(surf, x, y, look, direction="down", walking=False, frame=0,
               blink=False, typing=False, shadow=True):
    """(x, y) = 발 위치. y-20 ~ y-1 범위에 그린다."""
    x, y = int(x), int(y)
    skin = SKIN[int(look.get("skin", 0)) % len(SKIN)]
    hair = HAIR[int(look.get("hair", 0)) % len(HAIR)]
    shirt = SHIRT[int(look.get("shirt", 0)) % len(SHIRT)]
    hs = int(look.get("hair_style", 0)) % len(HAIR_STYLE)
    outfit = int(look.get("outfit", 0)) % len(OUTFIT)
    acc = int(look.get("acc", 0)) % len(ACC)

    skin_d = shade(skin, 0.84)
    skin_l = shade(skin, 1.06)
    hair_d = shade(hair, 0.74)
    hair_l = shade(hair, 1.30)
    shirt_d = shade(shirt, 0.80)
    shirt_l = shade(shirt, 1.20)

    bob = 0
    if walking:
        bob = -1 if frame == 1 else 0
    elif typing:
        bob = 0 if frame == 0 else -1

    t = y - H + bob
    hx, hy = x - 4, t + 2          # 얼굴 좌상단 (8 x 8)
    body_y = t + 10                # 몸통 시작
    back = direction == "up"
    side = 1 if direction == "right" else (-1 if direction == "left" else 0)

    # ---------------- 그림자 ----------------
    if shadow:
        pygame.draw.ellipse(surf, (146, 128, 100), (x - 5, y - 3, 10, 4))
        pygame.draw.ellipse(surf, (168, 150, 120), (x - 3, y - 2, 6, 2))

    # ---------------- 외곽선 실루엣 ----------------
    _r(surf, OUTLINE, x - 5, t + 1, 10, 9)
    _r(surf, OUTLINE, x - 5, body_y, 10, 6)
    _r(surf, OUTLINE, x - 7, body_y + 1, 4, 6)
    _r(surf, OUTLINE, x + 3, body_y + 1, 4, 6)
    _r(surf, OUTLINE, x - 4, t + 16, 8, 4)

    # ---------------- 다리 / 신발 ----------------
    lo = 0
    if walking:
        lo = 1 if frame == 1 else -1
    leg_col = (58, 62, 82)
    _r(surf, leg_col, x - 3, t + 16, 3, 4)
    _r(surf, leg_col, x + 1, t + 16, 3, 4)
    _r(surf, shade(leg_col, 0.8), x - 3, t + 16, 1, 4)
    _r(surf, shade(leg_col, 0.8), x + 1, t + 16, 1, 4)
    _r(surf, SHOE, x - 3, y - 2 - (1 if lo > 0 else 0), 3, 2)
    _r(surf, SHOE, x + 1, y - 2 + (1 if lo < 0 else 0), 3, 2)
    _r(surf, SHOE_HI, x - 3, y - 2 - (1 if lo > 0 else 0), 3, 1)
    _r(surf, SHOE_HI, x + 1, y - 2 + (1 if lo < 0 else 0), 3, 1)

    # ---------------- 몸통 ----------------
    _r(surf, shirt, x - 4, body_y, 8, 6)
    _r(surf, shirt_l, x - 4, body_y, 8, 1)
    _r(surf, shirt_d, x - 4, body_y + 5, 8, 1)

    if outfit == 0:      # 반팔 티
        _r(surf, shade(shirt, 0.68), x - 2, body_y, 4, 1)          # 넥라인
        _r(surf, shirt_d, x - 6, body_y + 1, 2, 2)                  # 소매
        _r(surf, shirt_d, x + 4, body_y + 1, 2, 2)
        _r(surf, skin, x - 6, body_y + 3, 2, 3)                     # 팔
        _r(surf, skin, x + 4, body_y + 3, 2, 3)
        _r(surf, skin_d, x - 6, body_y + 5, 2, 1)
        _r(surf, skin_d, x + 4, body_y + 5, 2, 1)
    elif outfit == 1:    # 후디
        _r(surf, shirt_d, x - 4, body_y - 1, 8, 2)                  # 후드
        _r(surf, shade(shirt, 0.6), x - 2, body_y - 1, 4, 1)
        _r(surf, shirt_d, x - 6, body_y + 1, 2, 5)
        _r(surf, shirt_d, x + 4, body_y + 1, 2, 5)
        _r(surf, shade(shirt, 1.05), x - 6, body_y + 1, 1, 5)
        _r(surf, shade(shirt, 1.05), x + 5, body_y + 1, 1, 5)
        _r(surf, shade(shirt, 0.7), x - 2, body_y + 1, 1, 3)        # 스트링
        _r(surf, shade(shirt, 0.7), x + 1, body_y + 1, 1, 3)
        _r(surf, shade(shirt, 0.66), x - 3, body_y + 3, 6, 2)       # 포켓
        _r(surf, skin, x - 6, body_y + 5, 2, 1)
        _r(surf, skin, x + 4, body_y + 5, 2, 1)
    elif outfit == 2:    # 셔츠 + 넥타이
        _r(surf, (240, 242, 248), x - 4, body_y, 8, 6)
        _r(surf, (210, 214, 224), x - 4, body_y + 5, 8, 1)
        _r(surf, shade(shirt, 0.88), x - 4, body_y, 2, 6)
        _r(surf, shade(shirt, 0.88), x + 2, body_y, 2, 6)
        _r(surf, TIE, x - 1, body_y + 1, 2, 4)
        _r(surf, shade(TIE, 0.8), x - 1, body_y + 4, 2, 2)
        _r(surf, (250, 250, 254), x - 3, body_y, 2, 1)
        _r(surf, (250, 250, 254), x + 1, body_y, 2, 1)
        _r(surf, shade(shirt, 0.86), x - 6, body_y + 1, 2, 5)
        _r(surf, shade(shirt, 0.86), x + 4, body_y + 1, 2, 5)
        _r(surf, shade(shirt, 1.1), x - 6, body_y + 1, 1, 5)
        _r(surf, shade(shirt, 1.1), x + 5, body_y + 1, 1, 5)
        _r(surf, skin, x - 6, body_y + 5, 2, 1)
        _r(surf, skin, x + 4, body_y + 5, 2, 1)
    else:                # 재킷
        _r(surf, shade(shirt, 0.6), x - 4, body_y, 8, 6)
        _r(surf, shade(shirt, 0.92), x - 1, body_y + 1, 2, 5)       # 이너
        _r(surf, (232, 236, 244), x - 2, body_y, 1, 2)
        _r(surf, (232, 236, 244), x + 1, body_y, 1, 2)
        _r(surf, shade(shirt, 0.45), x - 4, body_y + 1, 2, 1)       # 라펠
        _r(surf, shade(shirt, 0.45), x + 2, body_y + 1, 2, 1)
        _r(surf, (222, 194, 122), x - 1, body_y + 2, 1, 1)          # 단추
        _r(surf, (222, 194, 122), x - 1, body_y + 4, 1, 1)
        _r(surf, shade(shirt, 0.72), x - 6, body_y + 1, 2, 5)
        _r(surf, shade(shirt, 0.72), x + 4, body_y + 1, 2, 5)
        _r(surf, shade(shirt, 1.0), x - 6, body_y + 1, 1, 5)
        _r(surf, shade(shirt, 1.0), x + 5, body_y + 1, 1, 5)
        _r(surf, skin, x - 6, body_y + 5, 2, 1)
        _r(surf, skin, x + 4, body_y + 5, 2, 1)

    if outfit in (0, 1):
        _r(surf, BELT, x - 4, body_y + 5, 8, 1)

    # ---------------- 머리 ----------------
    _r(surf, skin, hx, hy, 8, 8)
    _r(surf, skin_l, hx + 1, hy, 6, 1)
    _r(surf, skin_d, hx, hy + 7, 8, 1)
    _r(surf, skin_d, hx, hy, 1, 8)
    _r(surf, skin_d, hx + 7, hy, 1, 8)

    # ---------------- 헤어 ----------------
    if hs == 0:      # 짧은 머리
        _r(surf, hair, hx, t + 1, 8, 3)
        _r(surf, hair, hx - 1, t + 2, 1, 3)
        _r(surf, hair, hx + 8, t + 2, 1, 3)
        _r(surf, hair_d, hx, t + 3, 8, 1)
        _r(surf, hair_l, hx + 2, t + 1, 4, 1)
    elif hs == 1:    # 긴 머리
        _r(surf, hair, hx - 1, t + 1, 10, 3)
        _r(surf, hair, hx - 2, t + 2, 2, 9)
        _r(surf, hair, hx + 8, t + 2, 2, 9)
        _r(surf, hair_d, hx - 2, t + 9, 2, 2)
        _r(surf, hair_d, hx + 8, t + 9, 2, 2)
        _r(surf, hair_d, hx, t + 3, 8, 1)
        _r(surf, hair_l, hx, t + 1, 6, 1)
    elif hs == 2:    # 포니테일
        _r(surf, hair, hx, t + 1, 8, 3)
        _r(surf, hair, hx - 1, t + 2, 1, 4)
        _r(surf, hair, hx + 8, t + 2, 1, 4)
        tail_x = hx + 8 if side >= 0 else hx - 3
        _r(surf, hair, tail_x, t + 4, 3, 6)
        _r(surf, hair_d, tail_x, t + 8, 3, 2)
        _r(surf, TIE, tail_x, t + 4, 3, 1)
        _r(surf, hair_d, hx, t + 3, 8, 1)
        _r(surf, hair_l, hx + 1, t + 1, 5, 1)
    elif hs == 3:    # 번 헤어
        _r(surf, hair, hx, t + 1, 8, 3)
        _r(surf, hair, hx - 1, t + 2, 1, 3)
        _r(surf, hair, hx + 8, t + 2, 1, 3)
        _r(surf, hair, x - 2, t - 2, 5, 4)
        _r(surf, hair_l, x - 1, t - 2, 3, 1)
        _r(surf, hair_d, x - 2, t + 1, 5, 1)
        _r(surf, hair_d, hx, t + 3, 8, 1)
    elif hs == 4:    # 삐죽 머리
        _r(surf, hair, hx, t + 1, 8, 3)
        for i, dx in enumerate((-1, 2, 5)):
            _r(surf, hair, hx + dx, t - 1 - (i % 2), 2, 3)
        _r(surf, hair, hx - 1, t + 2, 1, 2)
        _r(surf, hair, hx + 8, t + 2, 1, 2)
        _r(surf, hair_d, hx, t + 3, 8, 1)
        _r(surf, hair_l, hx + 2, t + 1, 4, 1)
    else:            # 곱슬
        _r(surf, hair, hx, t + 1, 8, 3)
        for dx, dy in ((0, 0), (2, -1), (5, 0), (6, -1)):
            _r(surf, hair, hx + dx, t + dy, 2, 2)
        _r(surf, hair, hx - 1, t + 2, 1, 3)
        _r(surf, hair, hx + 8, t + 2, 1, 3)
        _r(surf, hair_d, hx, t + 3, 8, 1)
        _r(surf, hair_l, hx + 2, t, 3, 1)

    # 뒷면: 얼굴을 헤어로 덮는다
    if back:
        _r(surf, hair, hx, hy, 8, 7)
        _r(surf, hair_d, hx, hy + 6, 8, 1)
        _r(surf, hair_l, hx + 2, hy, 4, 1)
        if hs in (1, 2):
            _r(surf, hair, hx - 1, hy + 4, 10, 4)
            _r(surf, hair_d, hx - 1, hy + 7, 10, 1)

    # ---------------- 얼굴 ----------------
    if not back:
        if side == 0:
            ex1, ex2 = hx + 2, hx + 5
            if blink:
                _r(surf, (86, 62, 54), ex1, hy + 4, 1, 1)
                _r(surf, (86, 62, 54), ex2, hy + 4, 1, 1)
            else:
                _r(surf, (34, 34, 46), ex1, hy + 3, 1, 2)
                _r(surf, (34, 34, 46), ex2, hy + 3, 1, 2)
                _r(surf, (252, 252, 255), ex1, hy + 3, 1, 1)
                _r(surf, (252, 252, 255), ex2, hy + 3, 1, 1)
            _r(surf, shade(skin, 0.74), hx + 3, hy + 6, 2, 1)
            _r(surf, shade(skin, 0.92), hx + 1, hy + 5, 1, 1)
            _r(surf, shade(skin, 0.92), hx + 6, hy + 5, 1, 1)
        else:
            ex = hx + (5 if side > 0 else 2)
            if blink:
                _r(surf, (86, 62, 54), ex, hy + 4, 1, 1)
            else:
                _r(surf, (34, 34, 46), ex, hy + 3, 1, 2)
                _r(surf, (252, 252, 255), ex, hy + 3, 1, 1)
            _r(surf, shade(skin, 0.86), hx + (7 if side > 0 else 0), hy + 4, 1, 2)
            _r(surf, shade(skin, 0.74), hx + (4 if side > 0 else 3), hy + 6, 2, 1)

    # ---------------- 액세서리 ----------------
    if acc == 1:      # 안경 (얇은 테 + 렌즈)
        if not back:
            if side == 0:
                for lx_ in (hx + 1, hx + 4):
                    _r(surf, GLASS, lx_, hy + 2, 3, 1)
                    _r(surf, GLASS, lx_, hy + 5, 3, 1)
                    _r(surf, GLASS, lx_, hy + 2, 1, 4)
                    _r(surf, GLASS, lx_ + 2, hy + 2, 1, 4)
                    _r(surf, GLASS_TINT, lx_ + 1, hy + 4, 1, 1)
                _r(surf, GLASS, hx + 3, hy + 3, 1, 1)
            else:
                lx_ = hx + (4 if side > 0 else 1)
                _r(surf, GLASS, lx_, hy + 2, 3, 1)
                _r(surf, GLASS, lx_, hy + 5, 3, 1)
                _r(surf, GLASS, lx_, hy + 2, 1, 4)
                _r(surf, GLASS, lx_ + 2, hy + 2, 1, 4)
    elif acc == 2:    # 헤드폰
        _r(surf, (40, 44, 60), hx - 1, t + 1, 10, 1)
        _r(surf, (40, 44, 60), hx - 1, t + 2, 1, 3)
        _r(surf, (40, 44, 60), hx + 8, t + 2, 1, 3)
        _r(surf, (232, 120, 96), hx - 2, t + 3, 2, 4)
        _r(surf, (232, 120, 96), hx + 8, t + 3, 2, 4)
        _r(surf, (250, 182, 162), hx - 2, t + 3, 2, 1)
        _r(surf, (250, 182, 162), hx + 8, t + 3, 2, 1)
    elif acc == 3:    # 모자
        _r(surf, shirt, hx - 1, t, 10, 3)
        _r(surf, shade(shirt, 0.76), hx - 1, t + 2, 10, 1)
        _r(surf, shade(shirt, 0.76), hx - 3 + (1 if side > 0 else 0), t + 2, 5, 1)
        _r(surf, shade(shirt, 1.18), hx, t, 6, 1)
    elif acc == 4:    # 마스크
        if not back:
            _r(surf, MASK, hx + 1, hy + 4, 6, 4)
            _r(surf, shade(MASK, 0.88), hx + 1, hy + 4, 6, 1)
            _r(surf, shade(MASK, 0.8), hx + 3, hy + 6, 2, 1)
            _r(surf, (152, 158, 178), hx + 1, hy + 4, 1, 3)
            _r(surf, (152, 158, 178), hx + 6, hy + 4, 1, 3)
    elif acc == 5:    # 선글라스
        if not back:
            if side == 0:
                _r(surf, DARKLENS, hx + 1, hy + 2, 6, 3)
                _r(surf, GLASS_TINT, hx + 2, hy + 2, 1, 1)
                _r(surf, GLASS_TINT, hx + 5, hy + 2, 1, 1)
                _r(surf, (58, 62, 84), hx + 1, hy + 4, 6, 1)
            else:
                lx_ = hx + (4 if side > 0 else 1)
                _r(surf, DARKLENS, lx_, hy + 2, 3, 3)
                _r(surf, GLASS_TINT, lx_ + 1, hy + 2, 1, 1)

    # ---------------- 림라이트 ----------------
    _r(surf, hair_l, hx + 2, t + 1, 3, 1)


def draw_preview(surf, cx, cy, look, scale=6, direction="down"):
    small = pygame.Surface((W + 6, H + 4), pygame.SRCALPHA)
    draw_agent(small, (W + 6) // 2, H + 2, look, direction=direction)
    big = pygame.transform.scale(small, ((W + 6) * scale, (H + 4) * scale))
    surf.blit(big, (cx - big.get_width() // 2, cy - big.get_height() // 2))
