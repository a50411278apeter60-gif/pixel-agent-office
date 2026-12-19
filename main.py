#!/usr/bin/env python3
"""
Pixel Agent Office -- 픽셀 사무실에서 AI 직원들이 일하는 데스크톱 앱
==================================================================
실행:  python main.py
빌드:  build_windows.bat  (PyInstaller, 단일 exe)

* 웹서버가 아니라 pygame 창을 띄우는 네이티브 데스크톱 프로그램입니다.
* AI는 완전 무료: Ollama(로컬) 우선 → LM Studio → llama.cpp → Groq/Gemini 무료 등급 → 오프라인.
* 캐릭터 커스터마이징: E 키 (이름/직책/피부/머리/옷/액세서리)
* AI 설정: A 키
"""

from __future__ import annotations

import argparse
import os
import random
import sys
import time
import webbrowser

import pygame

import ai_client
import custom
import local_llm
import paths
import settings
import store
import tool_agent
import tools
import ui
from agents import Agent, CHATTER, ChatWorker, make_agents
from office import WORLD_H, WORLD_W, Office

BASE_W, BASE_H = WORLD_W * 3, WORLD_H * 3  # 1152 x 720


def resource_path(rel: str) -> str:
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, rel)


def open_web_version() -> bool:
    path = resource_path(os.path.join("web", "index.html"))
    if os.path.exists(path):
        webbrowser.open("file://" + path)
        return True
    return False


class Game:
    def __init__(self, agent_count: int = 7, fullscreen: bool = False):
        pygame.init()
        pygame.display.set_caption("Pixel Agent Office — 무료 AI 에디션")
        icon = resource_path(os.path.join("assets", "icon.png"))
        if os.path.exists(icon):
            try:
                pygame.display.set_icon(pygame.image.load(icon))
            except Exception:
                pass
        flags = pygame.RESIZABLE | (pygame.FULLSCREEN if fullscreen else 0)
        self.screen = pygame.display.set_mode((BASE_W, BASE_H), flags)
        self.clock = pygame.time.Clock()

        self.world = pygame.Surface((WORLD_W, WORLD_H)).convert()
        self.office = Office()
        saved_rows = []
        try:
            saved_rows = store.load_agents()
        except Exception:
            saved_rows = []
        if saved_rows:
            looks = [r["look"] for r in saved_rows]
            agent_count = len(looks)
        else:
            looks = custom.load(agent_count)
        self.agents = make_agents(self.office, looks=looks, count=agent_count)
        # 상사가 없으면 한 명 합류시킨다 (기존 저장 명단에도 적용)
        try:
            import team as _team
            if not any(_team.is_boss(a) for a in self.agents):
                import custom as _custom
                idx = len(self.agents)
                free = [d for d in self.office.desks if all(a.desk is not d for a in self.agents)]
                look = dict(_custom.DEFAULT_LOOKS[-1])
                look["name"] = "정우"
                look["role"] = _custom.BOSS_ROLE
                self.agents.append(Agent(idx, look, free[0] if free else None,
                                         self.office, random.Random(900 + idx)))
        except Exception:
            pass

        self.toolworld = tools.World(self.office, self.agents)
        self.toolworld.ask_fn = lambda m: ai_client.ask(m, wait=6.0)
        self.toolworld.on_spawn = self.spawn_agent        # 도구로 직원 추가
        self.worker = ChatWorker(workers=3)               # 병렬 처리
        self.attach: list[dict] = []                      # 채팅 첨부 (이미지/텍스트)

        self.font = ui.load_font(16)
        self.small = ui.load_font(13)
        self.tiny = ui.load_font(11)
        self.title_font = ui.load_font(19, bold=True)

        self.selected = 0
        self.mode: str | None = None          # None | chat | custom | ai
        self.chat = ui.ChatPanel(self.font, self.small, self.title_font)
        self.custom_panel = ui.CustomizePanel(self.font, self.small, self.title_font)
        self.ai_panel = ui.AISettingsPanel(self.font, self.small, self.title_font)
        self.tools_panel = ui.ToolsPanel(self.font, self.small, self.title_font)

        self.badge = "AI 확인 중…"
        self.t = 0.0
        self.running = True
        self.chatter_timer = 8.0
        self.badge_timer = 0.0
        self.refresh_badge()
        # 이미 내려받은 내장 모델이 있으면 앱이 알아서 띄운다
        local_llm.autostart()

        # 저장된 대화/업무/직원 정보 되살리기 (앱을 나갔다 와도 유지)
        try:
            self.chat_restored = store.load_chats(self.agents)
            self.state_restored = store.load_state(self.toolworld, self.agents)
            self.agents_restored = store.apply_agent_state(self.agents, store.load_agents())
        except Exception:
            self.chat_restored, self.state_restored, self.agents_restored = 0, {}, 0
        self.autosave = store.AutoSaver(self.toolworld, self.agents)
        self.autosave.save()
        try:
            self.toolworld.notify(f"저장 위치 {paths.DATA_DIR}", 6)
        except Exception:
            pass

    # -------------------------------------------------------------- util --
    @property
    def agent(self):
        return self.agents[self.selected] if self.agents else None

    def refresh_badge(self):
        cfg = settings.load()
        if cfg.get("provider", "embedded") in ("embedded", "auto"):
            s = local_llm.status()
            state = s["state"]
            if state == "ready":
                name = local_llm.MODELS.get(s["model"], (s["model"],))[0]
                self.badge = f"내장 · {name}"
            elif state in ("downloading", "extracting", "starting"):
                self.badge = f"내장 준비 {int(s['progress'] * 100)}%"
            elif state == "error":
                self.badge = "내장 모델 오류"
            else:
                self.badge = "내장 모델 대기"
        else:
            src = ai_client.last_source()
            self.badge = "오프라인 모드" if src == "offline" else src
        self.badge = f"{self.badge} · 도구 {tools.count()}"

    def layout(self):
        sw, sh = self.screen.get_size()
        avail_h = sh - 46 - 30
        scale = max(1, min(sw // WORLD_W, avail_h // WORLD_H))
        ox = (sw - WORLD_W * scale) // 2
        oy = 46 + (avail_h - WORLD_H * scale) // 2
        return scale, ox, oy

    def close_mode(self):
        if self.mode == "custom" and self.custom_panel.dirty:
            custom.save([a.look for a in self.agents])
            self.custom_panel.dirty = False
        if self.mode == "chat" and self.agent:
            self.agent.state = "idle"
            self.agent.timer = 1.0
        self.mode = None

    # ------------------------------------------------------------ events --
    def handle_events(self):
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                self.running = False

            elif e.type == pygame.VIDEORESIZE:
                self.screen = pygame.display.set_mode(
                    (max(720, e.w), max(460, e.h)), pygame.RESIZABLE
                )

            elif e.type == pygame.DROPFILE:
                self.attach_files([e.file])

            elif e.type == pygame.KEYDOWN:
                if self.mode == "chat" and self.agent:
                    action = self.chat.handle_key(e)
                    if action == "close":
                        self.close_mode()
                    elif action == "send":
                        text = self.chat.input.strip()
                        self.chat.input = ""
                        att = self.attach
                        self.attach = []
                        if text or att:
                            self.agent.state = "chat"
                            self.worker.ask(self.agent, text or f"(첨부 {len(att)}개)",
                                            self.toolworld, attachments=att)
                    continue

                if self.mode == "custom" and self.agent:
                    if self.custom_panel.handle_key(e, self.agent) == "close":
                        self.close_mode()
                    continue

                if self.mode == "ai":
                    if self.ai_panel.handle_key(e) == "close":
                        self.mode = None
                        self.refresh_badge()
                    continue

                if self.mode == "tools":
                    if self.tools_panel.handle_key(e, self.toolworld, self.agent) == "close":
                        self.mode = None
                    continue

                if e.key == pygame.K_ESCAPE:
                    self.running = False
                elif e.key == pygame.K_F11:
                    pygame.display.toggle_fullscreen()
                elif e.key == pygame.K_TAB:
                    self.selected = (self.selected + 1) % len(self.agents)
                elif e.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_c):
                    self.mode = "chat"
                    self.chat.open()
                    if self.agent:
                        self.agent.state = "chat"
                elif e.key == pygame.K_o and (e.mod & pygame.KMOD_CTRL):
                    self.pick_file()
                elif e.key == pygame.K_e:
                    self.mode = "custom"
                elif e.key == pygame.K_a:
                    self.ai_panel.cfg = settings.load()
                    self.ai_panel.status = ""
                    self.ai_panel.status_ok = None
                    self.ai_panel.focus = 0
                    self.mode = "ai"
                elif e.key == pygame.K_n:
                    self.add_agent_manual()
                elif e.key == pygame.K_t:
                    self.mode = "tools"
                    self.tools_panel.open()
                elif e.key == pygame.K_r and self.agent:
                    self.worker.ask(self.agent, "사무실 근황 한마디 해줘.", self.toolworld)
                elif e.key == pygame.K_F1:
                    if open_web_version() and self.agent:
                        self.agent.say("HTML 버전을 브라우저로 열었어요!", 4)

            elif e.type == pygame.MOUSEWHEEL:
                if self.mode == "tools":
                    self.tools_panel.wheel(e.y)

            elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
                self.on_click(e.pos)

    def on_click(self, pos):
        if self.mode == "custom" and self.agent:
            if self.custom_panel.handle_click(pos, self.agent) == "close":
                self.close_mode()
            return
        if self.mode == "ai":
            if self.ai_panel.handle_click(pos) == "close":
                self.mode = None
                self.refresh_badge()
            return
        if self.mode == "tools":
            if self.tools_panel.handle_click(pos, self.toolworld, self.agent) == "close":
                self.mode = None
            return
        if self.mode == "chat":
            return

        # + 직원 추가 버튼
        if ui.add_agent_rect(self.agents).collidepoint(pos):
            self.add_agent_manual()
            return

        # 직원 목록
        lx, ly = 14, 58
        if lx <= pos[0] <= lx + 186 and ly + 24 <= pos[1] <= ly + 24 + len(self.agents) * 21:
            idx = int((pos[1] - ly - 24) // 21)
            if 0 <= idx < len(self.agents):
                self.selected = idx
            return

        scale, ox, oy = self.layout()
        wx = (pos[0] - ox) / scale
        wy = (pos[1] - oy) / scale
        for i, a in enumerate(self.agents):
            if abs(a.px - wx) < 11 and a.py - 22 < wy < a.py + 4:
                self.selected = i
                self.mode = "chat"
                self.chat.open()
                a.state = "chat"
                return

    # ------------------------------------------------------------ update --
    def update(self, dt):
        self.t += dt
        try:
            self.autosave.tick(dt)
        except Exception:
            pass
        self.office.update(dt)
        self.toolworld.tick(dt)
        for a in self.agents:
            a.update(dt)

        for agent, reply, source, calls in self.worker.poll():
            agent.thinking = False
            for c in calls or []:
                agent.history.append(("tool", f"{c.tool} → {'성공' if c.ok else '실패'}: {c.msg}"))
            agent.history.append(("assistant", reply))
            agent.say(reply, max(5.0, min(11.0, len(reply) / 9)))
            if not (self.mode == "chat" and agent is self.agent):
                agent.unread = True
            self.refresh_badge()

        self.badge_timer -= dt
        if self.badge_timer <= 0:
            self.badge_timer = 0.5
            self.refresh_badge()

        self.chatter_timer -= dt
        if self.chatter_timer <= 0:
            self.chatter_timer = 12 + (time.time() % 9)
            idle = [a for a in self.agents if not a.bubble and not a.thinking]
            if idle:
                import random as _r

                _r.choice(idle).say(_r.choice(CHATTER), 5.0)

    # -------------------------------------------------------------- draw --
    # ------------------------------------------------------- 직원 추가 ----
    def attach_files(self, paths):
        """이미지/텍스트 파일을 채팅 첨부로 추가한다."""
        import base64
        import mimetypes
        for path in paths[:4]:
            try:
                kind, _ = mimetypes.guess_type(path)
                if (kind or "").startswith("image/"):
                    with open(path, "rb") as f:
                        data = base64.b64encode(f.read()).decode("ascii")
                    self.attach.append({"kind": "image", "name": os.path.basename(path),
                                        "data_url": f"data:{kind};base64,{data}"})
                else:
                    with open(path, "r", encoding="utf-8", errors="replace") as f:
                        text = f.read(12000)
                    self.attach.append({"kind": "text", "name": os.path.basename(path),
                                        "text": text})
            except Exception:
                continue

    def pick_file(self):
        """파일 선택 대화상자 (tkinter). 없으면 안내만."""
        try:
            import tkinter as tk
            from tkinter import filedialog
            root = tk.Tk()
            root.withdraw()
            paths = filedialog.askopenfilenames(
                title="채팅에 첨부할 파일 (이미지/텍스트)",
                filetypes=[("이미지/텍스트", "*.png *.jpg *.jpeg *.webp *.txt *.md *.json *.csv *.log *.py *.js *.html"),
                           ("모든 파일", "*.*")])
            root.destroy()
            if paths:
                self.attach_files(list(paths))
        except Exception:
            self.toolworld.notice = "파일은 창에 끌어다 놓으면 첨부됩니다"
            self.toolworld.notice_t = 4

    def spawn_agent(self, name: str = "", role: str = ""):
        """새 직원을 만든다. (도구/키 입력 둘 다 여기로 온다)"""
        import custom as _custom
        idx = len(self.agents)
        free = [d for d in self.office.desks if all(a.desk is not d for a in self.agents)]
        desk = free[0] if free else None          # 자리가 없으면 핫데스크로 합류
        roles = [r[0] for r in _custom.ROLES]
        role_i = roles.index(role) if role in roles else idx % len(roles)
        look = dict(_custom.DEFAULT_LOOKS[idx % len(_custom.DEFAULT_LOOKS)])
        look["name"] = (name or f"에이전트{idx + 1}")[:10]
        look["role"] = role_i
        ag = Agent(idx, look, desk, self.office, random.Random(100 + idx))
        self.agents.append(ag)
        self.toolworld.agents = self.agents
        self.selected = len(self.agents) - 1
        self._save_looks()
        try:
            store.save_state(self.toolworld, self.agents)
        except Exception:
            pass
        self.toolworld.notify(f"{ag.name}({ag.role}) 입사!", 5)
        return ag

    def add_agent_manual(self):
        """사람이 직접 직원을 추가한다 → 이름/직책은 커스터마이즈 패널에서 바로 수정."""
        ag = self.spawn_agent()
        if ag is None:
            self.toolworld.notify("직원을 추가하지 못했어요", 4)
            return
        self.mode = "custom"
        self.custom_panel.focus_name = True

    def _save_looks(self):
        try:
            looks = [dict(a.look) for a in self.agents]
            custom.save(looks) if hasattr(custom, "save") else None
        except Exception:
            pass

    def draw(self):
        scale, ox, oy = self.layout()
        self.screen.fill((18, 20, 30))
        self.office.draw(self.world, self.t)
        for a in sorted(self.agents, key=lambda a: a.py):
            a.draw(self.world)
        dest = pygame.Rect(ox, oy, WORLD_W * scale, WORLD_H * scale)
        pygame.transform.scale(self.world, dest.size, self.screen.subsurface(dest))

        # 말풍선
        for a in self.agents:
            if a.bubble:
                ax, ay = a.anchor()
                ui.draw_bubble(self.screen, self.font, (ox + ax * scale, oy + ay * scale), scale, a.bubble)

        # 이름표
        for i, a in enumerate(self.agents):
            fx, fy = a.feet()
            ui.draw_nametag(
                self.screen, self.tiny, (ox + fx * scale, oy + fy * scale + 3),
                a.name, a.shirt, selected=(i == self.selected), thinking=a.thinking,
            )

        if self.agent and self.mode != "custom":
            ax, ay = self.agent.anchor()
            ui.draw_selected_marker(self.screen, self.small, (ox + ax * scale, oy + ay * scale), "")

        ui.draw_topbar(self.screen, self.title_font, self.small, "PIXEL AGENT OFFICE",
                       "무료 로컬 AI 직원들이 일하는 픽셀 사무실", self.badge,
                       self.clock.get_fps(), self.agents)
        ui.draw_agent_list(self.screen, self.font, self.small, self.agents, self.selected)
        ui.draw_tool_hud(self.screen, self.font, self.small, self.toolworld,
                         y=58 + 24 + len(self.agents) * 21 + 34)
        ui.draw_notice(self.screen, self.small, self.toolworld)

        if self.mode == "chat" and self.agent:
            self.chat.draw(self.screen, self.agent, self.badge)
            hints = [("Enter", "전송"), ("Ctrl+V", "붙여넣기"), ("ESC", "닫기")]
        elif self.mode == "custom":
            self.custom_panel.draw(self.screen, self.agent, self.tiny)
            hints = [("Tab", "이름/직책"), ("클릭", "색 변경"), ("ESC", "닫기")]
        elif self.mode == "ai":
            self.ai_panel.draw(self.screen)
            hints = [("Tab", "칸 이동"), ("< >", "제공자"), ("ESC", "닫기")]
        elif self.mode == "tools":
            self.tools_panel.draw(self.screen, self.toolworld, self.agent, self.badge)
            hints = [("↑↓", "도구 선택"), ("Enter", "실행"), ("/", "검색"), ("ESC", "닫기")]
        else:
            hints = [("클릭", "직원 선택"), ("Enter", "대화"), ("T", "도구 50"), ("E", "꾸미기"),
                     ("A", "AI 설정"), ("R", "AI 한마디"), ("F1", "웹버전"), ("F11", "전체화면"),
                     ("ESC", "종료")]
        ui.draw_bottombar(self.screen, self.small, hints)
        pygame.display.flip()

    # --------------------------------------------------------------- run --
    def run(self):
        while self.running:
            dt = min(0.05, self.clock.tick(60) / 1000.0)
            self.handle_events()
            self.update(dt)
            self.draw()
        if self.custom_panel.dirty:
            custom.save([a.look for a in self.agents])
        try:
            store.save_chats(self.agents)
            store.save_state(self.toolworld, self.agents)
        except Exception:
            pass
        local_llm.stop()          # 앱이 띄운 로컬 서버도 함께 정리
        pygame.quit()


def main():
    ap = argparse.ArgumentParser(description="Pixel Agent Office (local free AI)")
    ap.add_argument("--agents", type=int, default=7)
    ap.add_argument("--fullscreen", action="store_true")
    ap.add_argument("--shot", type=str, default="")
    ap.add_argument("--shot-mode", choices=["chat", "custom", "ai", "office", "tools", "run"], default="chat")
    ap.add_argument("--no-local", action="store_true", help="내장 모델 자동 시작 안 함")
    ap.add_argument("--frames", type=int, default=90)
    args = ap.parse_args()

    if args.no_local:
        local_llm.autostart = lambda: False  # type: ignore
    game = Game(agent_count=max(1, min(12, args.agents)), fullscreen=args.fullscreen)

    if args.shot:
        game.selected = 0
        game.agent.history = [
            ("user", "오늘 뭐 하고 있어요?"),
            ("assistant", "결제 API 리팩터링 중이에요. 오후 3시에 배포할 예정입니다!"),
        ]
        game.agents[1].say("커피 한 잔 하러 갈까요? ☕", 999)
        game.agents[2].say("빌드 초록불! ✅", 999)
        game.agents[3].say("이 티켓 누가 잡았죠?", 999)
        if args.shot_mode == "chat":
            game.mode = "chat"
        elif args.shot_mode == "custom":
            game.mode = "custom"
        elif args.shot_mode == "ai":
            game.mode = "ai"
        elif args.shot_mode == "tools":
            game.mode = "tools"
            game.tools_panel.open()
            game.tools_panel.cat_idx = 0
        elif args.shot_mode == "run":
            game.mode = "tools"
            game.tools_panel.open()
            for line in ("빌드 돌려봐", "커피 한 잔 마실래", "'결제 버그 수정' 할 일 추가해",
                         "15시에 '스프린트 계획' 회의 잡아", "PR 올려", "사무실 현황 알려줘"):
                for tl, kw in tools.plan(line, game.toolworld, game.agent):
                    game.toolworld.call(game.agent, tl.name, kw)
            game.tools_panel.sel = 0
        for _ in range(args.frames):
            game.update(1 / 60)
            game.draw()
        pygame.image.save(game.screen, args.shot)
        print(f"saved: {args.shot}")
        pygame.quit()
        return

    game.run()


if __name__ == "__main__":
    main()
