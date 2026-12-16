"""
gallery.py -- 캐릭터 파츠 갤러리 이미지를 만든다 (검증 + 미리보기용)
실행: python gallery.py [출력파일.png]
"""

from __future__ import annotations

import sys

import pygame

import custom
import sprite
import ui

S = 5          # 스프라이트 확대 배율
CELL_W, CELL_H = 96, 132
PAD = 14


def main(out: str = "character_gallery.png"):
    pygame.init()
    font = ui.load_font(14, bold=True)
    small = ui.load_font(12)
    title = ui.load_font(20, bold=True)

    rows = [
        ("헤어스타일", "hair_style", len(custom.HAIR_STYLE), custom.HAIR_STYLE_NAMES),
        ("의상", "outfit", len(custom.OUTFIT), custom.OUTFIT_NAMES),
        ("액세서리", "acc", len(custom.ACC), custom.ACC_NAMES),
    ]
    cols = max(n for _, _, n, _ in rows)
    cols = max(cols, 4)

    head_h = 58
    label_h = 22
    W = PAD * 2 + cols * CELL_W
    H = head_h + len(rows) * (CELL_H + label_h + 10) + 66 + PAD
    surf = pygame.Surface((W, H))
    surf.fill((26, 28, 40))

    surf.blit(title.render("PIXEL AGENT OFFICE — 캐릭터 파츠", True, (252, 248, 236)), (PAD, 14))
    surf.blit(small.render("12x20px · 4방향 · 걷기 2프레임 · 눈 깜빡임", True, (150, 156, 176)), (PAD, 38))

    base = custom.clamp_look({"name": "샘플", "skin": 1, "hair": 1, "shirt": 0,
                              "hair_style": 0, "outfit": 0, "acc": 0}, 0)

    y = head_h
    for label, key, count, names in rows:
        surf.blit(font.render(label, True, (110, 200, 220)), (PAD, y))
        y += label_h
        for i in range(count):
            look = dict(base)
            look[key] = i
            cx = PAD + i * CELL_W + CELL_W // 2
            cell = pygame.Rect(PAD + i * CELL_W + 6, y, CELL_W - 12, CELL_H)
            pygame.draw.rect(surf, (34, 38, 54), cell, border_radius=8)
            pygame.draw.rect(surf, (46, 52, 72), cell, 1, border_radius=8)
            sprite.draw_preview(surf, cx, y + 66, look, scale=S)
            nm = small.render(names[i], True, (252, 248, 236))
            surf.blit(nm, (cx - nm.get_width() // 2, cell.bottom - 20))
        y += CELL_H + 10

    # 방향 / 걷기
    surf.blit(font.render("방향 · 걷기", True, (110, 200, 220)), (PAD, y))
    y += label_h
    samples = [("정면", "down", False, 0), ("왼쪽", "left", True, 0),
               ("오른쪽", "right", True, 1), ("뒷면", "up", False, 0)]
    for i, (nm, d, walk, fr) in enumerate(samples):
        cx = PAD + i * CELL_W + CELL_W // 2
        cell = pygame.Rect(PAD + i * CELL_W + 6, y, CELL_W - 12, CELL_H)
        pygame.draw.rect(surf, (34, 38, 54), cell, border_radius=8)
        pygame.draw.rect(surf, (46, 52, 72), cell, 1, border_radius=8)
        small_s = pygame.Surface((sprite.W + 6, sprite.H + 4), pygame.SRCALPHA)
        sprite.draw_agent(small_s, (sprite.W + 6) // 2, sprite.H + 2, base,
                          direction=d, walking=walk, frame=fr)
        big = pygame.transform.scale(small_s, ((sprite.W + 6) * S, (sprite.H + 4) * S))
        surf.blit(big, (cx - big.get_width() // 2, y + 66 - big.get_height() // 2))
        label_img = small.render(nm, True, (252, 248, 236))
        surf.blit(label_img, (cx - label_img.get_width() // 2, cell.bottom - 20))

    pygame.image.save(surf, out)
    print(f"saved: {out}  ({W}x{H})")
    pygame.quit()


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "character_gallery.png")
