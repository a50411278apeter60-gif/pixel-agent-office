"""
ui.py -- 폰트, 말풍선, 이름표, 상단/하단 바, 채팅 패널, 캐릭터 꾸미기 패널, AI 설정 패널
월드는 픽셀 배율로 확대하고 UI 텍스트는 창 해상도에서 또렷하게 그립니다.
"""

from __future__ import annotations

import datetime
import math
import os

import pygame

import ai_client
import custom
import local_llm
import settings as st
import sprite
import tools

FONT_CANDIDATES = [
    "C:/Windows/Fonts/malgun.ttf",
    "C:/Windows/Fonts/malgunbd.ttf",
    "C:/Windows/Fonts/gulim.ttc",
    "C:/Windows/Fonts/arial.ttf",
    "/System/Library/Fonts/AppleSDGothicNeo.ttc",
    "/System/Library/Fonts/Supplemental/AppleGothic.ttf",
    "/System/Library/Fonts/Helvetica.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/nanum/NanumGothic.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
]
_MATCH = "malgun gothic,nanumgothic,nanum square,notosanscjk,noto sans cjk,applegothic,arial"

INK = (28, 30, 42)
CREAM = (252, 248, 236)
PANEL = (24, 26, 38)
PANEL_2 = (34, 38, 54)
PANEL_3 = (46, 52, 72)
ACCENT = (110, 200, 220)
ACCENT_2 = (232, 150, 110)
GREEN = (130, 240, 170)
DIM = (150, 156, 176)
RED = (240, 150, 130)


def load_font(size: int, bold: bool = False) -> pygame.font.Font:
    for path in FONT_CANDIDATES:
        if os.path.exists(path):
            try:
                f = pygame.font.Font(path, size)
                f.set_bold(bold)
                return f
            except Exception:
                continue
    try:
        path = pygame.font.match_font(_MATCH.split(",")[0]) or pygame.font.match_font("arial")
        if path:
            f = pygame.font.Font(path, size)
            f.set_bold(bold)
            return f
    except Exception:
        pass
    f = pygame.font.Font(None, size + 2)
    f.set_bold(bold)
    return f


def wrap(font: pygame.font.Font, text: str, max_w: int) -> list[str]:
    lines: list[str] = []
    for para in text.split("\n"):
        if not para:
            lines.append("")
            continue
        cur = ""
        for ch in para:
            trial = cur + ch
            if font.size(trial)[0] > max_w and cur:
                lines.append(cur)
                cur = ch.lstrip() if ch == " " else ch
            else:
                cur = trial
        if cur:
            lines.append(cur)
    return lines or [""]


def rrect(surf, color, rect, radius=6, width=0):
    pygame.draw.rect(surf, color, rect, width, border_radius=radius)


def ellipsis(font, text, max_w):
    if font.size(text)[0] <= max_w:
        return text
    while text and font.size(text + "…")[0] > max_w:
        text = text[:-1]
    return text + "…"


# --------------------------------------------------------------- 말풍선 ----
def draw_bubble(surf, font, origin, scale, text, max_w=220):
    if not text:
        return
    ox, oy = origin
    lines = wrap(font, text, max_w)[:5]
    tw = max(font.size(l)[0] for l in lines)
    pad_x, pad_y, lh = 9, 6, font.get_linesize()
    bw = tw + pad_x * 2
    bh = lh * len(lines) + pad_y * 2
    bx = max(4, min(ox - bw // 2, surf.get_width() - bw - 4))
    by = max(4, oy - bh - 6)

    rrect(surf, (0, 0, 0), (bx + 2, by + 2, bw, bh), 7)
    rrect(surf, CREAM, (bx, by, bw, bh), 7)
    pygame.draw.rect(surf, INK, (bx, by, bw, bh), 2, border_radius=7)
    pygame.draw.polygon(surf, CREAM, [(ox - 5, by + bh - 1), (ox + 5, by + bh - 1), (ox, by + bh + 6)])
    pygame.draw.lines(surf, INK, False,
                      [(ox - 5, by + bh - 1), (ox, by + bh + 6), (ox + 5, by + bh - 1)], 2)
    for i, line in enumerate(lines):
        surf.blit(font.render(line, True, INK), (bx + pad_x, by + pad_y + i * lh))


def draw_nametag(surf, font, anchor, name, shirt, selected=False, thinking=False):
    x, y = anchor
    label = name + (" ···" if thinking else "")
    img = font.render(label, True, CREAM if not selected else ACCENT)
    w = img.get_width() + 12
    rect = pygame.Rect(x - w // 2, y, w, font.get_linesize() + 3)
    rrect(surf, (16, 18, 28), rect, 5)
    if selected:
        pygame.draw.rect(surf, ACCENT, rect, 1, border_radius=5)
    pygame.draw.rect(surf, shirt, (rect.x + 3, rect.centery - 2, 4, 4))
    surf.blit(img, (rect.x + 9, rect.y + 1))


# --------------------------------------------------------------- 상단 바 ----
def draw_topbar(surf, font, small, title, subtitle, badge, fps, agents):
    bar = pygame.Rect(0, 0, surf.get_width(), 46)
    rrect(surf, PANEL, bar, 0)
    pygame.draw.line(surf, ACCENT, (0, 45), (surf.get_width(), 45), 2)

    x, y = 14, 13
    for i, col in enumerate([ACCENT_2, ACCENT, (150, 210, 150)]):
        pygame.draw.rect(surf, col, (x + i * 7, y, 5, 5))
        pygame.draw.rect(surf, col, (x + i * 7, y + 9, 5, 5))
    surf.blit(font.render(title, True, CREAM), (x + 30, y - 3))
    surf.blit(small.render(subtitle, True, DIM), (x + 31, y + 17))

    # 시계 + 인원
    now = datetime.datetime.now()
    clock = now.strftime("%H:%M")
    surf.blit(small.render(clock, True, CREAM), (surf.get_width() - 340, 10))
    surf.blit(small.render(f"AI 직원 {len(agents)}명", True, DIM), (surf.get_width() - 340, 25))

    # 모델 배지
    w = small.size(badge)[0] + 24
    b = pygame.Rect(surf.get_width() - w - 14, 11, w, 24)
    ok = "offline" not in badge
    rrect(surf, (40, 52, 62) if ok else (62, 44, 44), b, 12)
    pygame.draw.rect(surf, ACCENT if ok else ACCENT_2, b, 1, border_radius=12)
    pygame.draw.circle(surf, GREEN if ok else RED, (b.x + 10, b.y + 12), 3)
    surf.blit(small.render(badge, True, CREAM), (b.x + 18, b.y + 4))


def draw_bottombar(surf, small, hints):
    h = 30
    bar = pygame.Rect(0, surf.get_height() - h, surf.get_width(), h)
    rrect(surf, PANEL, bar, 0)
    pygame.draw.line(surf, PANEL_2, (0, bar.y), (surf.get_width(), bar.y), 2)
    x = 14
    for key, label in hints:
        kw = small.size(key)[0] + 12
        rrect(surf, PANEL_2, (x, bar.y + 7, kw, 16), 4)
        surf.blit(small.render(key, True, ACCENT), (x + 6, bar.y + 8))
        surf.blit(small.render(label, True, DIM), (x + kw + 7, bar.y + 8))
        x += kw + small.size(label)[0] + 20


def add_agent_rect(agents) -> pygame.Rect:
    """직원 목록 맨 아래 '+ 직원 추가' 버튼 영역 (클릭 판정용)."""
    return pygame.Rect(14 + 5, 58 + 24 + len(agents) * 21 + 1, 176, 20)


def draw_agent_list(surf, font, small, agents, selected_idx):
    x, y = 14, 58
    h = 24 + len(agents) * 21 + 26
    rrect(surf, (18, 20, 30), (x, y, 186, h), 9)
    pygame.draw.rect(surf, PANEL_2, (x, y, 186, h), 1, border_radius=9)
    surf.blit(small.render("AI 직원 · 클릭해서 대화", True, ACCENT), (x + 10, y + 6))
    for i, a in enumerate(agents):
        ry = y + 24 + i * 21
        if i == selected_idx:
            rrect(surf, PANEL_3, (x + 5, ry - 2, 176, 20), 5)
        pygame.draw.rect(surf, a.shirt, (x + 10, ry + 3, 9, 9))
        pygame.draw.rect(surf, a.skin, (x + 12, ry + 5, 5, 4))
        surf.blit(small.render(a.name, True, CREAM), (x + 25, ry))
        surf.blit(small.render(ellipsis(small, a.state_label(), 92), True, DIM), (x + 25 + small.size(a.name)[0] + 6, ry))
        if a.unread:
            pygame.draw.circle(surf, ACCENT_2, (x + 174, ry + 8), 3)

    # + 직원 추가 버튼
    br = add_agent_rect(agents)
    hover = br.collidepoint(pygame.mouse.get_pos())
    rrect(surf, (46, 74, 92) if hover else PANEL_2, br, 6)
    pygame.draw.rect(surf, ACCENT, br, 1, border_radius=6)
    surf.blit(small.render("+ 직원 추가  (N)", True, CREAM), (br.x + 10, br.y + 4))


def draw_selected_marker(surf, small, anchor, label):
    x, y = anchor
    bob = int(math.sin(pygame.time.get_ticks() / 300.0) * 2)
    pygame.draw.polygon(surf, ACCENT_2, [(x, y - 10 + bob), (x - 6, y - 19 + bob), (x + 6, y - 19 + bob)])


# ------------------------------------------------------------- 채팅 패널 ----
class ChatPanel:
    def __init__(self, font, small, title_font):
        self.font, self.small, self.title_font = font, small, title_font
        self.input = ""
        self.caret = 0.0

    def open(self):
        self.input = ""

    def handle_key(self, event):
        if event.key == pygame.K_ESCAPE:
            return "close"
        if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            return "send" if self.input.strip() else None
        if event.key == pygame.K_BACKSPACE:
            self.input = self.input[:-1]
            return None
        if event.key == pygame.K_v and (pygame.key.get_mods() & pygame.KMOD_CTRL):
            pasted = _clipboard_text()
            if pasted:
                self.input += pasted.replace("\n", " ")[:300]
            return None
        ch = event.unicode
        if ch and ch.isprintable():
            self.input += ch
        return None

    def draw(self, surf, agent, badge):
        W, H = surf.get_width(), surf.get_height()
        pw = min(520, int(W * 0.46))
        panel = pygame.Rect(W - pw - 12, 58, pw, H - 58 - 42)
        rrect(surf, PANEL, panel, 10)
        pygame.draw.rect(surf, ACCENT, panel, 2, border_radius=10)

        pygame.draw.rect(surf, agent.shirt, (panel.x + 12, panel.y + 11, 16, 16))
        pygame.draw.rect(surf, agent.skin, (panel.x + 15, panel.y + 14, 10, 8))
        surf.blit(self.title_font.render(f"{agent.name}", True, CREAM), (panel.x + 36, panel.y + 8))
        surf.blit(self.small.render(f"{agent.role} · {agent.state_label()}", True, DIM),
                  (panel.x + 36, panel.y + 27))
        surf.blit(self.small.render("ESC 닫기", True, DIM), (panel.right - 66, panel.y + 12))
        pygame.draw.line(surf, PANEL_2, (panel.x + 12, panel.y + 46), (panel.right - 12, panel.y + 46), 1)

        body_top = panel.y + 54
        input_h = 44
        body = pygame.Rect(panel.x + 12, body_top, pw - 24, panel.bottom - body_top - input_h - 10)

        lines = []
        if not agent.history:
            lines.append(("sys", f"{agent.name}에게 말을 걸어보세요. 로컬 무료 AI가 답합니다."))
        for role, text in agent.history:
            lines.append((role, text))
        if agent.thinking:
            lines.append(("sys", f"{agent.name}이(가) 생각 중..."))

        rendered = []
        for role, text in lines:
            if role == "tool":
                f, color = self.small, ACCENT_2
                text = "▸ " + text
            else:
                f = self.small if role == "sys" else self.font
                color = DIM if role == "sys" else (INK if role == "assistant" else CREAM)
            for ln in wrap(f, text, body.w - 26):
                rendered.append((f.render(ln, True, color), role))

        lh = self.font.get_linesize() + 2
        total = len(rendered) * lh
        start = max(0, total - body.h + 8)
        y = body.y + 4 - start
        for img, role in rendered:
            if role in ("sys", "tool"):
                surf.blit(img, (body.x + 4, y))
            elif role == "user":
                bw = img.get_width() + 16
                rrect(surf, (54, 78, 104), (body.right - bw, y - 3, bw, lh - 1), 6)
                surf.blit(img, (body.right - bw + 8, y))
            else:
                bw = img.get_width() + 16
                rrect(surf, (58, 62, 80), (body.x, y - 3, bw, lh - 1), 6)
                surf.blit(img, (body.x + 8, y))
            y += lh

        inp = pygame.Rect(panel.x + 12, panel.bottom - input_h - 4, pw - 24, input_h - 8)
        rrect(surf, (44, 48, 66), inp, 8)
        pygame.draw.rect(surf, ACCENT if self.input else PANEL_2, inp, 1, border_radius=8)
        shown = self.input
        while self.font.size(shown + "|")[0] > inp.w - 80 and shown:
            shown = shown[1:]
        surf.blit(self.font.render(shown, True, CREAM), (inp.x + 10, inp.y + 7))
        self.caret += 0.02
        if int(self.caret) % 2 == 0:
            cx = inp.x + 10 + self.font.size(shown)[0] + 1
            pygame.draw.rect(surf, ACCENT, (cx, inp.y + 7, 2, self.font.get_linesize()))
        hint = "Enter 전송" if self.input.strip() else "여기에 입력..."
        surf.blit(self.small.render(hint, True, DIM), (inp.right - 74, inp.y + 9))
        surf.blit(self.small.render(badge, True, DIM), (panel.x + 14, panel.bottom - input_h - 22))


# --------------------------------------------------------- 캐릭터 꾸미기 ----
class CustomizePanel:
    """이름/직책/헤어스타일/의상/피부/머리색/옷색/액세서리를 실시간으로 바꾸는 패널."""

    def __init__(self, font, small, title_font):
        self.font, self.small, self.title_font = font, small, title_font
        self.hits: list[tuple[pygame.Rect, str, object]] = []
        self.focus_name = True
        self.dirty = False
        self.dir_idx = 0
        self.dirs = ["down", "left", "right", "up"]

    # -------------------------------------------------------------- input --
    def handle_key(self, event, agent) -> str | None:
        if event.key == pygame.K_ESCAPE:
            return "close"
        if event.key == pygame.K_TAB:
            self.focus_name = not self.focus_name
            return None
        if self.focus_name:
            if event.key == pygame.K_BACKSPACE:
                agent.name = agent.name[:-1]
                self.dirty = True
            elif event.key in (pygame.K_LEFT, pygame.K_RIGHT):
                d = -1 if event.key == pygame.K_LEFT else 1
                agent.look["role"] = (agent.look["role"] + d) % len(custom.ROLES)
                self.dirty = True
            elif event.key == pygame.K_v and (pygame.key.get_mods() & pygame.KMOD_CTRL):
                t = _clipboard_text()
                if t:
                    agent.name = (agent.name + t.replace("\n", " "))[:10]
                    self.dirty = True
            else:
                ch = event.unicode
                if ch and ch.isprintable() and len(agent.name) < 10:
                    agent.name = agent.name + ch
                    self.dirty = True
        else:
            if event.key == pygame.K_LEFT:
                agent.look["role"] = (agent.look["role"] - 1) % len(custom.ROLES)
                self.dirty = True
            elif event.key == pygame.K_RIGHT:
                agent.look["role"] = (agent.look["role"] + 1) % len(custom.ROLES)
                self.dirty = True
        return None

    def handle_click(self, pos, agent) -> str | None:
        for rect, kind, value in self.hits:
            if rect.collidepoint(pos):
                if kind == "field":
                    self.focus_name = True
                elif kind == "role_prev":
                    agent.look["role"] = (agent.look["role"] - 1) % len(custom.ROLES)
                    self.dirty = True
                elif kind == "role_next":
                    agent.look["role"] = (agent.look["role"] + 1) % len(custom.ROLES)
                    self.dirty = True
                elif kind == "set":
                    agent.look[value[0]] = value[1]
                    self.dirty = True
                elif kind == "turn":
                    self.dir_idx = (self.dir_idx + 1) % 4
                elif kind == "reset":
                    agent.look.update(custom.clamp_look(custom.DEFAULT_LOOKS[agent.idx], agent.idx))
                    self.dirty = True
                elif kind == "done":
                    return "close"
                return None
        return None

    # --------------------------------------------------------------- draw --
    def draw(self, surf, agent, small_font=None):
        W, H = surf.get_width(), surf.get_height()
        pw, ph = 700, min(500, H - 24)
        px, py = (W - pw) // 2, (H - ph) // 2
        rrect(surf, (0, 0, 0), (px + 4, py + 6, pw, ph), 14)
        rrect(surf, PANEL, (px, py, pw, ph), 14)
        pygame.draw.rect(surf, ACCENT, (px, py, pw, ph), 2, border_radius=14)

        surf.blit(self.title_font.render("캐릭터 꾸미기", True, CREAM), (px + 18, py + 10))
        surf.blit(self.small.render("이름 입력 · 항목 클릭 · 자동 저장 · ESC 닫기", True, DIM),
                  (px + 18, py + 32))
        pygame.draw.line(surf, PANEL_2, (px + 16, py + 52), (px + pw - 16, py + 52), 1)

        self.hits = []
        y0 = py + 62
        lx = px + 18
        lw = 312
        rx = px + 346
        rw = pw - 346 - 18

        # ---------------- 왼쪽: 텍스트/선택형 ----------------
        y = y0
        surf.blit(self.small.render("이름 (10자)", True, ACCENT), (lx, y))
        frect = pygame.Rect(lx, y + 15, lw, 29)
        rrect(surf, PANEL_3, frect, 7)
        pygame.draw.rect(surf, ACCENT if self.focus_name else PANEL_2, frect, 1, border_radius=7)
        name_img = self.font.render(agent.name or "이름", True, CREAM)
        surf.blit(name_img, (frect.x + 9, frect.y + 5))
        if self.focus_name and int(pygame.time.get_ticks() / 500) % 2 == 0:
            pygame.draw.rect(surf, ACCENT, (frect.x + 10 + name_img.get_width(), frect.y + 5, 2,
                                            self.font.get_linesize()))
        self.hits.append((frect, "field", None))

        y += 52
        surf.blit(self.small.render("직책", True, ACCENT), (lx, y))
        rrect(surf, PANEL_3, (lx, y + 15, lw, 29), 7)
        prev_r = pygame.Rect(lx + 3, y + 18, 22, 23)
        next_r = pygame.Rect(lx + lw - 25, y + 18, 22, 23)
        rrect(surf, PANEL_2, prev_r, 5)
        rrect(surf, PANEL_2, next_r, 5)
        surf.blit(self.small.render("<", True, CREAM), (prev_r.x + 8, prev_r.y + 3))
        surf.blit(self.small.render(">", True, CREAM), (next_r.x + 8, next_r.y + 3))
        surf.blit(self.font.render(ellipsis(self.font, agent.role, lw - 62), True, CREAM), (lx + 30, y + 20))
        self.hits += [(prev_r, "role_prev", None), (next_r, "role_next", None)]

        def chips(label, key, names, top, per_row=3):
            surf.blit(self.small.render(label, True, ACCENT), (lx, top))
            cx, cy = lx, top + 16
            for i, nm in enumerate(names):
                if i and i % per_row == 0:
                    cx, cy = lx, cy + 30
                w = max(64, self.small.size(nm)[0] + 18)
                r = pygame.Rect(cx, cy, w, 26)
                sel = agent.look.get(key, 0) % len(names) == i
                rrect(surf, (58, 92, 110) if sel else PANEL_3, r, 6)
                pygame.draw.rect(surf, ACCENT if sel else PANEL_2, r, 1, border_radius=6)
                surf.blit(self.small.render(nm, True, CREAM), (r.x + 9, r.y + 6))
                self.hits.append((r, "set", (key, i)))
                cx += w + 6
            return cy + 30

        y = chips("헤어스타일", "hair_style", custom.HAIR_STYLE_NAMES, y + 52, per_row=3)
        y = chips("의상", "outfit", custom.OUTFIT_NAMES, y + 6, per_row=4)
        y = chips("액세서리", "acc", custom.ACC_NAMES, y + 6, per_row=3)

        # ---------------- 오른쪽: 미리보기 + 색상 ----------------
        pv = pygame.Rect(rx, y0, rw, 176)
        rrect(surf, (16, 18, 28), pv, 10)
        pygame.draw.rect(surf, PANEL_2, pv, 1, border_radius=10)
        surf.blit(self.small.render("미리보기 · 클릭해서 방향 전환", True, ACCENT), (pv.x + 10, pv.y + 6))
        sprite.draw_preview(surf, pv.centerx, pv.y + 100, agent.look, scale=6, direction=self.dirs[self.dir_idx])
        self.hits.append((pv, "turn", None))
        nm = self.small.render(f"{agent.name} · {custom.OUTFIT_NAMES[agent.look.get('outfit', 0)]}", True, CREAM)
        surf.blit(nm, (pv.centerx - nm.get_width() // 2, pv.bottom - 20))

        def swatches(label, key, colors, top, per_row=8):
            surf.blit(self.small.render(label, True, ACCENT), (rx, top))
            cx, cy = rx, top + 15
            for i, col in enumerate(colors):
                if i and i % per_row == 0:
                    cx, cy = rx, cy + 28
                r = pygame.Rect(cx, cy, 24, 24)
                rrect(surf, col, r, 5)
                sel = agent.look.get(key, 0) % len(colors) == i
                pygame.draw.rect(surf, ACCENT if sel else PANEL_2, r, 2 if sel else 1, border_radius=5)
                self.hits.append((r, "set", (key, i)))
                cx += 28
            return cy + 32

        sy = pv.bottom + 10
        sy = swatches("피부", "skin", custom.SKIN, sy, per_row=4)
        sy = swatches("머리색", "hair", custom.HAIR, sy, per_row=6)
        sy = swatches("옷색", "shirt", custom.SHIRT, sy, per_row=8)

        # ---------------- 버튼 ----------------
        by = py + ph - 46
        bw, bh = 96, 32
        reset_r = pygame.Rect(px + 18, by, bw, bh)
        done_r = pygame.Rect(px + pw - bw - 18, by, bw, bh)
        rrect(surf, PANEL_3, reset_r, 8)
        surf.blit(self.small.render("초기화", True, CREAM), (reset_r.x + 30, reset_r.y + 8))
        rrect(surf, ACCENT, done_r, 8)
        surf.blit(self.small.render("완료", True, (16, 34, 42)), (done_r.x + 34, done_r.y + 8))
        self.hits += [(reset_r, "reset", None), (done_r, "done", None)]
        surf.blit(self.small.render("모든 변경은 자동 저장됩니다", True, DIM), (px + 126, by + 10))


# ------------------------------------------------------------- AI 설정 ----
class AISettingsPanel:
    """내장 로컬 모델(앱이 직접 실행) + 고급 외부 백엔드 설정."""

    def __init__(self, font, small, title_font):
        self.font, self.small, self.title_font = font, small, title_font
        self.hits = []
        self.focus = 0          # 0=없음, 1=모델명, 2=API키
        self.status = ""
        self.status_ok = None
        self.cfg = st.load()

    # ------------------------------------------------------------ actions --
    def provider(self) -> str:
        return self.cfg.get("provider", "embedded")

    def local_model(self) -> str:
        mid = self.cfg.get("local_model") or local_llm.DEFAULT_MODEL
        return mid if mid in local_llm.MODELS else local_llm.DEFAULT_MODEL

    def _save_now(self):
        """패널에서 바꾼 값을 바로 저장한다 (닫기만 해도 유지)."""
        try:
            st.save(self.cfg)
        except Exception:
            pass

    def cycle_provider(self, d: int):
        ids = st.PROVIDER_IDS
        i = ids.index(self.provider()) if self.provider() in ids else 0
        self.cfg["provider"] = ids[(i + d) % len(ids)]
        if not self.cfg.get("model"):
            self.cfg["model"] = st.default_model(self.cfg["provider"])
        st.save(self.cfg)

    def handle_key(self, event):
        if self.focus:
            try:
                st.save(self.cfg)
            except Exception:
                pass
        if event.key == pygame.K_ESCAPE:
            st.save(self.cfg)
            return "close"
        if event.key == pygame.K_TAB:
            self.focus = (self.focus + 1) % 3
            return None
        if self.focus == 0:
            if event.key == pygame.K_LEFT:
                self.cycle_provider(-1)
            elif event.key == pygame.K_RIGHT:
                self.cycle_provider(1)
            elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                self.prepare_local()
            return None
        key_name = "model" if self.focus == 1 else "api_key"
        if event.key == pygame.K_BACKSPACE:
            self.cfg[key_name] = self.cfg.get(key_name, "")[:-1]
        elif event.key == pygame.K_v and (pygame.key.get_mods() & pygame.KMOD_CTRL):
            t = _clipboard_text()
            if t:
                self.cfg[key_name] = (self.cfg.get(key_name, "") + t.strip())[:200]
        else:
            ch = event.unicode
            if ch and ch.isprintable():
                self.cfg[key_name] = (self.cfg.get(key_name, "") + ch)[:200]
        return None

    def prepare_local(self):
        mid = self.local_model()
        if local_llm.is_ready() and local_llm.status()["model"] == mid:
            self.status, self.status_ok = "이미 준비되어 있습니다", True
            return
        if local_llm.is_busy():
            return
        local_llm.start(mid)
        self.cfg["provider"] = "embedded"
        st.save(self.cfg)
        self.status, self.status_ok = "내려받기 시작...", None

    def handle_click(self, pos):
        for rect, kind, value in self.hits:
            if not rect.collidepoint(pos):
                continue
            if kind == "pick_model":
                self.cfg["local_model"] = value
                self.cfg["provider"] = "embedded"
                st.save(self.cfg)
                if local_llm.is_ready() and local_llm.status()["model"] != value:
                    local_llm.stop()
            elif kind == "focus":
                self.focus = value
            elif kind == "prov_prev":
                self.cycle_provider(-1)
            elif kind == "prov_next":
                self.cycle_provider(1)
            elif kind == "prepare":
                self.prepare_local()
            elif kind == "stop":
                local_llm.stop()
                self.status, self.status_ok = "중지했습니다", None
            elif kind == "test":
                self.test()
            elif kind == "save":
                st.save(self.cfg)
                self.status, self.status_ok = "저장했습니다", True
            elif kind == "close":
                st.save(self.cfg)
                return "close"
            return None
        return None

    def test(self):
        st.save(self.cfg)
        res = ai_client.health(wait=4)
        self.status = f"{res['source']} → {res['sample'][:34]}"
        self.status_ok = res["ok"]
        # 온라인 백엔드로 성공했는데 provider 가 내장이면 채팅도 그 백엔드로 전환
        src = str(res.get("source", ""))
        if res.get("ok") and self.cfg.get("provider") == "embedded":
            for pid in ("openrouter", "groq", "gemini"):
                if src.startswith(pid):
                    self.cfg["provider"] = pid
                    st.save(self.cfg)
                    self.status += f"  (채팅도 {pid} 로 전환)"
                    break

    # --------------------------------------------------------------- draw --
    def draw(self, surf):
        W, H = surf.get_width(), surf.get_height()
        pw, ph = min(740, W - 40), min(452, H - 30)
        px, py = (W - pw) // 2, (H - ph) // 2
        rrect(surf, (0, 0, 0), (px + 4, py + 6, pw, ph), 14)
        rrect(surf, PANEL, (px, py, pw, ph), 14)
        pygame.draw.rect(surf, ACCENT_2, (px, py, pw, ph), 2, border_radius=14)

        surf.blit(self.title_font.render("AI 설정 — 내장 로컬 모델", True, CREAM), (px + 18, py + 10))
        surf.blit(self.small.render("앱이 모델을 직접 내려받아 실행합니다 · Ollama 같은 외부 서버 설치 불필요",
                                    True, DIM), (px + 18, py + 32))
        pygame.draw.line(surf, PANEL_2, (px + 16, py + 52), (px + pw - 16, py + 52), 1)

        self.hits = []
        lx = px + 18
        fw = pw - 36
        lstate = local_llm.status()

        # ---------- 내장 모델 카드 ----------
        y = py + 62
        surf.blit(self.small.render("내장 모델", True, ACCENT_2), (lx, y))
        y += 17
        ids = list(local_llm.MODELS.keys())
        cw = (fw - (len(ids) - 1) * 8) // len(ids)
        for i, mid in enumerate(ids):
            name, fname, url, mb, desc = local_llm.MODELS[mid]
            r = pygame.Rect(lx + i * (cw + 8), y, cw, 58)
            sel = (self.local_model() == mid)
            has = local_llm.has_model(mid)
            rrect(surf, (46, 74, 92) if sel else PANEL_3, r, 8)
            pygame.draw.rect(surf, ACCENT if sel else PANEL_2, r, 2 if sel else 1, border_radius=8)
            surf.blit(self.font.render(name, True, CREAM), (r.x + 9, r.y + 7))
            tag = f"{mb}MB" + (" · 저장됨" if has else " · 다운로드 필요")
            surf.blit(self.small.render(tag, True, GREEN if has else DIM), (r.x + 9, r.y + 26))
            surf.blit(self.small.render(ellipsis(self.small, desc, cw - 18), True, ACCENT if sel else DIM),
                      (r.x + 9, r.y + 41))
            self.hits.append((r, "pick_model", mid))

        # ---------- 상태 ----------
        y += 68
        state = lstate["state"]
        color = {"ready": GREEN, "error": RED, "idle": DIM}.get(state, ACCENT)
        pygame.draw.circle(surf, color, (lx + 5, y + 8), 4)
        surf.blit(self.small.render(ellipsis(self.small, lstate["message"], fw - 24), True, color), (lx + 16, y))

        # 진행 바
        y += 20
        bar = pygame.Rect(lx, y, fw, 9)
        rrect(surf, PANEL_3, bar, 4)
        if state in ("downloading", "extracting", "starting") or (state == "ready"):
            w = int(fw * max(0.02, min(1.0, lstate["progress"])))
            rrect(surf, ACCENT if state != "ready" else GREEN, (bar.x, bar.y, w, bar.h), 4)
        if state in ("downloading", "extracting", "starting"):
            surf.blit(self.small.render(f"{int(lstate['progress'] * 100)}%", True, CREAM),
                      (bar.right - 34, bar.y - 15))

        # ---------- 버튼 ----------
        y += 20
        bw = 118
        prep_r = pygame.Rect(lx, y, bw, 30)
        stop_r = pygame.Rect(lx + bw + 8, y, 74, 30)
        test_r = pygame.Rect(lx + bw + 90, y, 96, 30)
        ready = local_llm.is_ready()
        busy = local_llm.is_busy()
        rrect(surf, (58, 74, 92) if ready else (60, 96, 116), prep_r, 7)
        surf.blit(self.small.render("준비됨" if ready else ("준비 중..." if busy else "모델 준비 / 시작"),
                                    True, CREAM), (prep_r.x + 12, prep_r.y + 8))
        rrect(surf, PANEL_3, stop_r, 7)
        surf.blit(self.small.render("중지", True, CREAM), (stop_r.x + 24, stop_r.y + 8))
        rrect(surf, PANEL_3, test_r, 7)
        surf.blit(self.small.render("연결 테스트", True, CREAM), (test_r.x + 14, test_r.y + 8))
        self.hits += [(prep_r, "prepare", None), (stop_r, "stop", None), (test_r, "test", None)]

        # ---------- 고급 ----------
        y += 42
        pygame.draw.line(surf, PANEL_2, (lx, y), (lx + fw, y), 1)
        y += 8
        surf.blit(self.small.render("고급 — 외부 서버 / 무료 API (직접 고를 때만 사용)", True, DIM), (lx, y))

        y += 17
        prov_r = pygame.Rect(lx, y, fw, 28)
        rrect(surf, PANEL_3, prov_r, 7)
        prev_r = pygame.Rect(lx + 3, y + 2, 24, 24)
        next_r = pygame.Rect(lx + fw - 27, y + 2, 24, 24)
        rrect(surf, PANEL_2, prev_r, 5)
        rrect(surf, PANEL_2, next_r, 5)
        surf.blit(self.small.render("<", True, CREAM), (prev_r.x + 9, prev_r.y + 3))
        surf.blit(self.small.render(">", True, CREAM), (next_r.x + 9, next_r.y + 3))
        surf.blit(self.small.render(st.label(self.provider()), True, CREAM), (lx + 32, y + 6))
        self.hits += [(prev_r, "prov_prev", None), (next_r, "prov_next", None)]

        y += 34
        half = (fw - 8) // 2
        mrect = pygame.Rect(lx, y, half, 28)
        krect = pygame.Rect(lx + half + 8, y, half, 28)
        for rect, key_name, focus_id, ph_text in ((mrect, "model", 1, "모델 이름"),
                                                  (krect, "api_key", 2, "API 키 (무료 등급)")):
            rrect(surf, PANEL_3, rect, 7)
            pygame.draw.rect(surf, ACCENT if self.focus == focus_id else PANEL_2, rect,
                             1, border_radius=7)
            val = self.cfg.get(key_name, "")
            if key_name == "api_key" and val:
                val = "•" * min(len(val), 20)
            surf.blit(self.small.render(ellipsis(self.small, val or ph_text, rect.w - 16), True,
                                        CREAM if val else DIM), (rect.x + 8, rect.y + 6))
            self.hits.append((rect, "focus", focus_id))

        # ---------- AI 요청 기록 (마지막 3건) ----------
        try:
            import ai_client as _ac
            rows = _ac.ai_log(3)
        except Exception:
            rows = []
        ry = py + ph - 132
        surf.blit(self.small.render("AI 요청 기록 (채팅이 실제로 요청을 보냈는지)", True, DIM), (lx, ry - 14))
        if not rows:
            surf.blit(self.small.render("아직 요청 기록이 없습니다", True, DIM), (lx, ry))
        for i, r in enumerate(rows[:3]):
            col = GREEN if r.get("ok") else RED
            txt = f"{'OK ' if r.get('ok') else '실패'} {r.get('provider', '')} {r.get('model', '')} · {r.get('detail', '')}"
            surf.blit(self.small.render(ellipsis(self.small, txt, fw - 10), True, col),
                      (lx, ry + i * 13))

        # ---------- 상태 메시지 + 푸터 ----------
        sy = py + ph - 76
        if self.status:
            surf.blit(self.small.render(ellipsis(self.small, self.status, fw - 10), True,
                                        GREEN if self.status_ok else (RED if self.status_ok is False else DIM)),
                      (lx, sy))

        by = py + ph - 44
        save_r = pygame.Rect(lx, by, 92, 30)
        done_r = pygame.Rect(px + pw - 92 - 18, by, 92, 30)
        rrect(surf, PANEL_3, save_r, 8)
        surf.blit(self.small.render("저장", True, CREAM), (save_r.x + 30, save_r.y + 7))
        rrect(surf, ACCENT, done_r, 8)
        surf.blit(self.small.render("완료", True, (16, 34, 42)), (done_r.x + 32, done_r.y + 7))
        self.hits += [(save_r, "save", None), (done_r, "close", None)]
        surf.blit(self.small.render(f"저장 위치: {local_llm.APP_DIR}", True, DIM),
                  (lx + 104, by + 9))


def _clipboard_text() -> str:
    try:
        import tkinter

        r = tkinter.Tk()
        r.withdraw()
        txt = r.clipboard_get()
        r.destroy()
        return txt or ""
    except Exception:
        pass
    try:
        pygame.scrap.init()
        data = pygame.scrap.get(pygame.SCRAP_TEXT)
        if data:
            return data.decode("utf-8", "ignore").replace("\x00", "")
    except Exception:
        pass
    return ""


# ------------------------------------------------------------ 도구 패널 ----
class ToolsPanel:
    """AI가 쓸 수 있는 도구 50개를 보고, 직접 실행도 해보는 패널."""

    def __init__(self, font, small, title_font):
        self.font, self.small, self.title_font = font, small, title_font
        self.cat_idx = 0                 # 0 = 전체
        self.sel = 0
        self.scroll = 0
        self.query = ""
        self.search = False
        self.hits: list = []
        self.last = None                 # 마지막 실행 결과(Call)
        self.result_flash = 0.0

    # ------------------------------------------------------------ 목록 --
    def _cats(self):
        return ["전체"] + tools.CATS

    def _items(self):
        cats = self._cats()
        name = cats[self.cat_idx]
        items = [t for t in tools.TOOLS.values() if name == "전체" or t.cat == name]
        if self.query.strip():
            q = self.query.strip().lower()
            items = [t for t in items
                     if q in t.name.lower() or q in t.desc.lower() or q in t.cat.lower()]
        return items

    def open(self):
        self.sel = 0
        self.scroll = 0
        self.query = ""
        self.search = False

    def current(self):
        items = self._items()
        if not items:
            return None
        self.sel = max(0, min(self.sel, len(items) - 1))
        return items[self.sel]

    # ------------------------------------------------------------ 입력 --
    def handle_key(self, event, world=None, agent=None):
        if event.key == pygame.K_ESCAPE:
            if self.search and self.query:
                self.query, self.search = "", False
                return None
            return "close"
        if event.key == pygame.K_SLASH:
            self.search = True
            return None
        if self.search:
            if event.key == pygame.K_BACKSPACE:
                self.query = self.query[:-1]
            elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                self.search = False
            elif event.unicode and event.unicode.isprintable():
                self.query += event.unicode
            self.sel = 0
            self.scroll = 0
            return None
        if event.key in (pygame.K_UP, pygame.K_DOWN):
            d = -1 if event.key == pygame.K_UP else 1
            items = self._items()
            if items:
                self.sel = (self.sel + d) % len(items)
            return None
        if event.key in (pygame.K_LEFT, pygame.K_RIGHT):
            d = -1 if event.key == pygame.K_LEFT else 1
            self.cat_idx = (self.cat_idx + d) % len(self._cats())
            self.sel = 0
            self.scroll = 0
            return None
        if event.key in (pygame.K_PAGEUP, pygame.K_PAGEDOWN):
            self.scroll += (-8 if event.key == pygame.K_PAGEUP else 8)
            return None
        if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
            self.run_current(world, agent)
            return None
        return None

    def run_current(self, world, agent):
        tl = self.current()
        if not tl or world is None or agent is None:
            return None
        args = tools.default_args(tl, world, agent)
        self.last = world.call(agent, tl.name, args)
        self.result_flash = 4.0
        return self.last

    def handle_click(self, pos, world=None, agent=None):
        for rect, kind, val in self.hits:
            if rect.collidepoint(pos):
                if kind == "cat":
                    self.cat_idx = val
                    self.sel = 0
                    self.scroll = 0
                elif kind == "tool":
                    self.sel = val
                    self.run_current(world, agent)
                elif kind == "run":
                    self.run_current(world, agent)
                elif kind == "search":
                    self.search = True
                elif kind == "close":
                    return "close"
                return None
        return None

    def wheel(self, dy: int):
        self.scroll -= dy * 3

    # ------------------------------------------------------------ 그리기 --
    def draw(self, surf, world=None, agent=None, badge=""):
        W, H = surf.get_width(), surf.get_height()
        pw, ph = min(980, W - 36), min(640, H - 34)
        px, py = (W - pw) // 2, (H - ph) // 2
        self.hits = []
        rrect(surf, (0, 0, 0), (px + 4, py + 6, pw, ph), 14)
        rrect(surf, PANEL, (px, py, pw, ph), 14)
        pygame.draw.rect(surf, ACCENT, (px, py, pw, ph), 2, border_radius=14)

        # 헤더
        surf.blit(self.title_font.render(f"AI 도구 {tools.count()}개", True, CREAM), (px + 18, py + 11))
        who = f" · 지금 조작: {agent.name}" if agent else ""
        surf.blit(self.small.render(
            f"직원이 실제로 실행하는 사무실 도구 · Enter 로 직접 실행{who}", True, DIM), (px + 18, py + 33))
        cx = pygame.Rect(px + pw - 34, py + 11, 22, 22)
        rrect(surf, PANEL_2, cx, 6)
        surf.blit(self.small.render("✕", True, CREAM), (cx.x + 7, cx.y + 3))
        self.hits.append((cx, "close", None))

        # 검색창
        sy = py + 56
        sb = pygame.Rect(px + 18, sy, 260, 24)
        rrect(surf, PANEL_3 if self.search else PANEL_2, sb, 6)
        pygame.draw.rect(surf, ACCENT if self.search else PANEL_2, sb, 1, border_radius=6)
        txt = self.query or ("검색어 입력..." if self.search else "/ 눌러 검색")
        surf.blit(self.small.render(ellipsis(self.small, txt, sb.w - 18), True,
                                    CREAM if self.query else DIM), (sb.x + 8, sb.y + 4))
        self.hits.append((sb, "search", None))

        # 분류 탭 (개수가 많으면 여러 줄로 자동 줄바꿈)
        right_edge = px + pw - 18
        tx, ty = sb.right + 10, sy
        rows = 1
        for i, name in enumerate(self._cats()):
            n = len([t for t in tools.TOOLS.values() if name == "전체" or t.cat == name])
            label = f"{name} {n}"
            w = self.small.size(label)[0] + 16
            if tx + w > right_edge and tx > sb.right + 10:
                tx = sb.right + 10
                ty += 27
                rows += 1
            r = pygame.Rect(tx, ty, w, 24)
            on = (i == self.cat_idx)
            rrect(surf, (58, 96, 116) if on else PANEL_2, r, 6)
            if on:
                pygame.draw.rect(surf, ACCENT, r, 1, border_radius=6)
            surf.blit(self.small.render(label, True, CREAM if on else DIM), (r.x + 8, r.y + 4))
            self.hits.append((r, "cat", i))
            tx += w + 5

        # 좌: 목록 / 우: 상세
        list_top = sy + 34 + (rows - 1) * 27
        list_w = int(pw * 0.46)
        body_h = py + ph - list_top - 16
        lb = pygame.Rect(px + 18, list_top, list_w, body_h)
        rrect(surf, (18, 20, 30), lb, 9)
        pygame.draw.rect(surf, PANEL_2, lb, 1, border_radius=9)

        items = self._items()
        row_h = 26
        visible = max(1, (lb.h - 10) // row_h)
        self.sel = max(0, min(self.sel, max(0, len(items) - 1)))
        if self.sel < self.scroll:
            self.scroll = self.sel
        if self.sel >= self.scroll + visible:
            self.scroll = self.sel - visible + 1
        self.scroll = max(0, min(self.scroll, max(0, len(items) - visible)))
        for i in range(visible):
            idx = self.scroll + i
            if idx >= len(items):
                break
            t = items[idx]
            r = pygame.Rect(lb.x + 5, lb.y + 5 + i * row_h, lb.w - 10, row_h - 2)
            if idx == self.sel:
                rrect(surf, PANEL_3, r, 5)
                pygame.draw.rect(surf, ACCENT, r, 1, border_radius=5)
            surf.blit(self.small.render(t.name, True, CREAM if idx == self.sel else ACCENT), (r.x + 8, r.y + 5))
            surf.blit(self.small.render(ellipsis(self.small, t.desc, r.w - 150), True, DIM),
                      (r.x + 150, r.y + 5))
            self.hits.append((r, "tool", idx))
        if len(items) > visible:
            surf.blit(self.small.render(f"{self.sel + 1}/{len(items)}", True, DIM),
                      (lb.right - 46, lb.bottom - 16))

        # 상세 카드
        db = pygame.Rect(lb.right + 12, list_top, px + pw - 18 - (lb.right + 12), body_h)
        rrect(surf, (18, 20, 30), db, 9)
        pygame.draw.rect(surf, PANEL_2, db, 1, border_radius=9)
        tl = self.current()
        if tl is None:
            surf.blit(self.small.render("해당하는 도구가 없어요.", True, DIM), (db.x + 14, db.y + 14))
        else:
            y = db.y + 12
            surf.blit(self.font.render(tl.name, True, CREAM), (db.x + 14, y))
            cat = f"[{tl.cat}] {tools.CAT_DESC.get(tl.cat, '')}"
            surf.blit(self.small.render(ellipsis(self.small, cat, db.w - 28), True, ACCENT_2),
                      (db.x + 14, y + 22))
            y += 44
            for ln in wrap(self.small, tl.desc, db.w - 28):
                surf.blit(self.small.render(ln, True, CREAM), (db.x + 14, y))
                y += 16
            y += 4
            surf.blit(self.small.render("인자", True, ACCENT), (db.x + 14, y))
            y += 16
            if not tl.params:
                surf.blit(self.small.render("없음", True, DIM), (db.x + 22, y))
                y += 16
            for p in tl.params:
                line = f"{p.name} ({p.type}{'|' + '|'.join(p.choices) if p.choices else ''})"
                req = "필수" if p.required else "선택"
                surf.blit(self.small.render(line, True, CREAM), (db.x + 22, y))
                surf.blit(self.small.render(req, True, ACCENT_2 if p.required else DIM),
                          (db.x + db.w - 58, y))
                y += 15
                if p.desc:
                    surf.blit(self.small.render(ellipsis(self.small, p.desc, db.w - 40), True, DIM),
                              (db.x + 32, y))
                    y += 15
            if tl.usage:
                y = min(y + 4, db.bottom - 140)
                surf.blit(self.small.render(ellipsis(self.small, f"예: “{tl.usage}”", db.w - 28), True, DIM),
                          (db.x + 14, y))

            # ---- 최근 호출 로그 (카드 하단 고정) ----
            top = db.bottom - 120
            pygame.draw.line(surf, PANEL_2, (db.x + 12, top), (db.right - 12, top), 1)
            surf.blit(self.small.render("최근 호출", True, ACCENT), (db.x + 14, top + 6))
            log = (world.log[-4:] if world else [])
            yy = top + 22
            if not log:
                surf.blit(self.small.render("아직 호출 기록이 없어요", True, DIM), (db.x + 16, yy))
            for c in reversed(log):
                col = GREEN if c.ok else RED
                line = f"{c.at} {'OK' if c.ok else '!!'} {c.agent}→{c.tool}  {c.msg}"
                surf.blit(self.small.render(ellipsis(self.small, line, db.w - 34), True, col),
                          (db.x + 16, yy))
                yy += 14
            run_r = pygame.Rect(db.x + 14, db.bottom - 40, 132, 26)
            rrect(surf, (60, 96, 116), run_r, 7)
            surf.blit(self.small.render("지금 실행 (Enter)", True, CREAM), (run_r.x + 10, run_r.y + 6))
            self.hits.append((run_r, "run", None))
            if self.last is not None:
                col = GREEN if self.last.ok else RED
                msg = f"{'성공' if self.last.ok else '실패'} · {self.last.msg}"
                surf.blit(self.small.render(ellipsis(self.small, msg, db.w - 190), True, col),
                          (run_r.right + 12, run_r.y + 6))

        # 하단 힌트
        hints = "↑↓ 선택   ←→ 분류   Enter 실행   / 검색   ESC 닫기"
        surf.blit(self.small.render(hints, True, DIM), (px + 18, py + ph - 18))
        if badge:
            surf.blit(self.small.render(ellipsis(self.small, badge, 260), True, DIM),
                      (px + pw - 280, py + ph - 18))


# --------------------------------------------------- 사무실 상태 보드(HUD) ----
def draw_tool_hud(surf, font, small, world, x=14, y=196, w=186):
    """직원 목록 아래에 붙는 실시간 업무/빌드/서버/커피 보드."""
    if world is None:
        return
    rows = world.board()
    h = 26 + len(rows) * 15 + 30
    rrect(surf, (18, 20, 30), (x, y, w, h), 9)
    pygame.draw.rect(surf, PANEL_2, (x, y, w, h), 1, border_radius=9)
    surf.blit(small.render("사무실 보드 · 도구 반영", True, ACCENT), (x + 10, y + 6))
    yy = y + 24
    for label, value, ok in rows:
        pygame.draw.circle(surf, GREEN if ok else ACCENT_2, (x + 13, yy + 6), 3)
        surf.blit(small.render(label, True, DIM), (x + 22, yy))
        vw = small.size(value)[0]
        surf.blit(small.render(value, True, CREAM), (x + w - 10 - vw, yy))
        yy += 15
    pygame.draw.line(surf, PANEL_2, (x + 8, yy + 2), (x + w - 8, yy + 2), 1)
    last = world.log[-1] if world.log else None
    if last:
        line = f"{'OK' if last.ok else '!!'} {last.tool}"
        surf.blit(small.render(ellipsis(small, line, w - 20), True, GREEN if last.ok else RED),
                  (x + 10, yy + 6))
        surf.blit(small.render(ellipsis(small, last.msg, w - 20), True, DIM), (x + 10, yy + 20))
    else:
        surf.blit(small.render("아직 호출 없음", True, DIM), (x + 10, yy + 8))


def draw_notice(surf, small, world):
    """도구 실행 결과를 잠깐 띄우는 토스트."""
    if world is None or world.notice_t <= 0 or not world.notice:
        return
    txt = world.notice
    tw = small.size(txt)[0] + 28
    r = pygame.Rect((surf.get_width() - tw) // 2, 56, tw, 24)
    alpha = 255 if world.notice_t > 0.8 else int(255 * max(0.0, world.notice_t / 0.8))
    layer = pygame.Surface((r.w, r.h), pygame.SRCALPHA)
    pygame.draw.rect(layer, (28, 32, 46, min(235, alpha)), layer.get_rect(), border_radius=12)
    pygame.draw.rect(layer, (*ACCENT, min(255, alpha)), layer.get_rect(), 1, border_radius=12)
    img = small.render(txt, True, CREAM)
    img.set_alpha(alpha)
    layer.blit(img, (14, (r.h - img.get_height()) // 2))
    surf.blit(layer, r.topleft)
