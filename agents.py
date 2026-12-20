"""
agents.py -- 픽셀 AI 직원(에이전트): 외형 커스터마이징, 상태머신, 이동, 스프라이트, 대화
"""

from __future__ import annotations

import math
import queue
import random
import threading

import pygame

import ai_client
import custom
import tool_agent
import sprite
from office import TILE

CHATTER = [
    "커피 한 잔 하러 갈까요? ☕",
    "빌드 초록불! ✅",
    "이 티켓 누가 잡았죠?",
    "회의 3시에 시작해요.",
    "모니터가 또 멈췄어요...",
    "오늘 배포는 제가 할게요.",
    "점심 뭐 먹을까요?",
    "슬랙 알림이 폭발 중이에요 😅",
    "리팩터링 하다가 밤 샜어요.",
    "여기 픽셀 느낌 좋네요.",
    "PR 리뷰 부탁드려요!",
    "커피가 3잔째예요.",
]


class Agent:
    def __init__(self, idx: int, look: dict, desk, office, rng: random.Random):
        self.idx = idx
        self.office = office
        self.rng = rng
        self.desk = desk
        self.look = custom.clamp_look(look, idx)

        if desk is not None:
            sit = desk.sit or (desk.x, desk.y + 1)
        else:                                  # 책상이 없으면 핫데스크 자리
            sit = office.random_walkable()
        self.home = sit
        self.tx, self.ty = office.random_walkable()
        self.px = self.tx * TILE + TILE / 2
        self.py = self.ty * TILE + TILE - 1

        self.path: list[tuple[int, int]] = []
        self.state = "idle"
        self.timer = rng.uniform(0.5, 3.0)
        self.walk_phase = 0.0
        self.facing = 1
        self.history: list[tuple[str, str]] = []
        self.bubble = ""
        self.bubble_t = 0.0
        self.thinking = False
        self.unread = False
        self.type_phase = 0.0
        self.blink = 0.0
        self.blink_wait = rng.uniform(1.5, 5.0)
        self.direction = "down"
        self.walk_frame = 0

        # 협업/휴식 확장
        self.paused = False          # 업무 일시정지
        self.tasks: list[dict] = []  # 배정된 업무
        self.pose = "stand"          # stand | sit | lie | sleep
        self.rest_spot = None        # 눕는 자리(소파)
        self.zzz_t = 0.0

    # ------------------------------------------------------- 외형/정보 ----
    @property
    def name(self) -> str:
        return self.look["name"]

    @name.setter
    def name(self, v: str):
        self.look["name"] = (v or "")[:10]

    @property
    def role(self) -> str:
        return custom.ROLES[self.look["role"] % len(custom.ROLES)][0]

    @property
    def persona(self) -> str:
        return custom.ROLES[self.look["role"] % len(custom.ROLES)][1]

    @property
    def skin(self):
        return custom.SKIN[self.look["skin"] % len(custom.SKIN)]

    @property
    def hair(self):
        return custom.HAIR[self.look["hair"] % len(custom.HAIR)]

    @property
    def shirt(self):
        """원본처럼 팔레트(색조)·repeat(복제본)으로 옷 색을 구분한다."""
        base = custom.SHIRT[self.look["shirt"] % len(custom.SHIRT)]
        pal = custom.PALETTE_HUE[int(self.look.get("palette", 0)) % len(custom.PALETTE_HUE)]
        rep = int(self.look.get("repeat", 0)) * 5
        return custom.shift_color(base, pal, rep)

    @property
    def acc(self) -> int:
        return self.look["acc"] % len(custom.ACC)

    def apply_look(self, look: dict):
        self.look = custom.clamp_look(look, self.idx)

    # ------------------------------------------------------------ 상태 ----
    def state_label(self) -> str:
        return {
            "work": "책상에서 코딩 중",
            "walk": "사무실을 걷는 중",
            "coffee": "커피 브레이크 중",
            "meeting": "회의 중",
            "idle": "멍때리는 중",
            "chat": "대화 중",
            "sofa": "소파에 누워 쉬는 중",
            "sleep": "자는 중",
            "focus": "집중 근무 중",
        }.get(self.state, "일하는 중")

    def assign_task(self, task: dict):
        """도구가 배정한 업무를 직원이 받는다."""
        self.tasks.append(task)
        self.state = "work"
        self.timer = self.rng.uniform(6, 12)
        self.pose = "sit"

    def set_state(self, state: str):
        """외부(도구)에서 상태를 바꾼다."""
        self.state = state
        self.pose = "sit" if state in ("work", "focus") else "stand"
        self.timer = self.rng.uniform(4, 9)

    # ------------------------------------------------------- 눕기/자기 ----
    def _draw_lying(self, surf):
        """소파에 누운 모습: 서 있는 스프라이트를 90도 돌려 그린다."""
        pad = 26
        tmp = pygame.Surface((pad * 2, pad * 2), pygame.SRCALPHA)
        sprite.draw_agent(tmp, pad, pad + 9, self.look,
                          direction="down", walking=False, frame=0,
                          blink=(self.pose == "sleep"), typing=False, shadow=False)
        rot = pygame.transform.rotate(tmp, -90 if self.facing >= 0 else 90)
        surf.blit(rot, (int(self.px - rot.get_width() / 2), int(self.py - rot.get_height() / 2)))

    def say(self, text: str, seconds: float = 6.0):
        self.bubble = text
        self.bubble_t = seconds

    # ------------------------------------------------------- 목적지 결정 --
    def _go_to(self, tile, state: str):
        start = (int(self.px // TILE), int(self.py // TILE))
        p = self.office.path(start, tile)
        if p:
            self.path = p
            self.state = state
        else:
            self.path = []
            self.state = "idle"
            self.timer = 1.0

    def choose_next_action(self):
        if self.paused:                      # 일시정지 → 계속 쉼
            self._rest()
            return
        r = self.rng.random()
        if r < 0.40:
            self._go_to(self.home, "work")           # 일할 때는 책상에 앉아서
            self.pose = "sit"
        elif r < 0.56:
            self._go_to(self.office.coffee_point(), "coffee")
            self.pose = "stand"
        elif r < 0.66:
            self._go_to(self.office.sofa_point(), "sofa")
            self.pose = "lie"                        # 소파에 눕기
            self.rest_spot = (self.px, self.py)
        elif r < 0.74:
            self._go_to(self.office.sofa_point(), "sleep")
            self.pose = "sleep"                      # 소파에서 자기
            self.rest_spot = (self.px, self.py)
        elif r < 0.80:
            self._go_to(self.office.meeting_point(), "meeting")
            self.pose = "stand"
        elif r < 0.94:
            self._go_to(self.office.random_walkable(), "walk")
            self.pose = "stand"
        else:
            self.state = "idle"
            self.pose = "stand"
            self.timer = self.rng.uniform(2.0, 5.0)
        if self.rng.random() < 0.35:
            self.say(self.rng.choice(CHATTER), self.rng.uniform(4, 7))

    def _rest(self):
        self.state = "sofa"
        self.pose = "lie"
        self.timer = self.rng.uniform(5, 10)

    # ------------------------------------------------------------ update --
    def update(self, dt: float):
        if self.bubble_t > 0:
            self.bubble_t -= dt
            if self.bubble_t <= 0:
                self.bubble = ""

        # 눈 깜빡임
        if self.blink > 0:
            self.blink -= dt
        else:
            self.blink_wait -= dt
            if self.blink_wait <= 0:
                self.blink = 0.12
                self.blink_wait = self.rng.uniform(1.8, 6.0)

        if self.path:
            tx, ty = self.path[0]
            gx = tx * TILE + TILE / 2
            gy = ty * TILE + TILE - 1
            dx, dy = gx - self.px, gy - self.py
            dist = math.hypot(dx, dy)
            speed = 34.0 * dt
            if dist <= speed or dist == 0:
                self.px, self.py = gx, gy
                self.path.pop(0)
                if not self.path:
                    self.timer = self.rng.uniform(3.5, 8.0)
            else:
                self.px += dx / dist * speed
                self.py += dy / dist * speed
                self.facing = 1 if dx >= 0 else -1
                if abs(dx) > abs(dy):
                    self.direction = "right" if dx > 0 else "left"
                else:
                    self.direction = "down" if dy > 0 else "up"
                self.walk_phase += dt * 9
                self.walk_frame = 1 if math.sin(self.walk_phase) > 0 else 0
        else:
            self.timer -= dt
            if self.state == "work":
                self.type_phase += dt * 6
            if self.state == "sleep":
                self.zzz_t -= dt
                if self.zzz_t <= 0:
                    self.zzz_t = self.rng.uniform(6, 12)
                    self.say("💤", 2.2)
            if self.timer <= 0 and self.state != "chat":
                self.choose_next_action()

    # ------------------------------------------------------------ sprite --
    def draw(self, surf: pygame.Surface):
        if self.pose in ("lie", "sleep") and not self.path:
            self._draw_lying(surf)
            return
        walking = bool(self.path)
        frame = self.walk_frame if walking else (int(self.type_phase) % 2 if self.state == "work" else 0)
        sprite.draw_agent(
            surf, self.px, self.py, self.look,
            direction=self.direction,
            walking=walking,
            frame=frame,
            blink=self.blink > 0,
            typing=(self.state == "work" and not walking),
        )
        if not self.bubble:
            self._draw_status_icon(surf, int(self.px) + 9, int(self.py) - 24)

    def _draw_status_icon(self, surf, x, y):
        st = self.state
        if st == "work":
            pygame.draw.rect(surf, (44, 48, 62), (x, y, 6, 5))
            pygame.draw.rect(surf, (86, 200, 214), (x + 1, y + 1, 4, 3))
            pygame.draw.rect(surf, (44, 48, 62), (x + 2, y + 5, 2, 1))
        elif st == "coffee":
            pygame.draw.rect(surf, (240, 240, 246), (x, y + 1, 4, 4))
            pygame.draw.rect(surf, (232, 120, 96), (x + 1, y + 2, 2, 2))
            pygame.draw.rect(surf, (240, 240, 246), (x + 4, y + 2, 1, 2))
        elif st == "meeting":
            pygame.draw.rect(surf, (240, 240, 246), (x, y, 6, 4))
            pygame.draw.rect(surf, (44, 48, 62), (x + 1, y + 4, 1, 1))
            pygame.draw.rect(surf, (240, 240, 246), (x + 2, y + 4, 2, 1))
        elif st == "idle":
            pygame.draw.rect(surf, (200, 210, 230), (x + 3, y, 1, 1))
            pygame.draw.rect(surf, (200, 210, 230), (x + 2, y + 2, 1, 1))
            pygame.draw.rect(surf, (200, 210, 230), (x + 1, y + 4, 1, 1))
        elif st == "chat":
            for i in range(3):
                pygame.draw.rect(surf, (250, 236, 150), (x + i * 2, y + 2, 1, 1))

    def anchor(self) -> tuple[int, int]:
        return int(self.px), int(self.py) - 24

    def feet(self) -> tuple[int, int]:
        return int(self.px), int(self.py) + 2


# --------------------------------------------------------- AI 대화 큐 ----
def _with_attachments(text: str, att: list[dict]) -> str:
    """텍스트 파일은 본문에 넣고, 이미지는 안내 문구로 알린다."""
    parts = [text]
    for f in att or []:
        if f.get("kind") == "text":
            parts.append(f"\n\n[첨부 파일: {f.get('name')}]\n{f.get('text', '')[:12000]}")
        elif f.get("kind") == "image":
            parts.append(f"\n\n[첨부 이미지: {f.get('name')} · 이미지 인식은 클라우드 모델"
                         f"(OpenRouter/Gemini)에서만 가능합니다]")
    return "".join(parts)


class ChatWorker:
    """여러 직원이 **동시에** 생각할 수 있는 병렬 워커 풀.

    · 직원별로 스레드를 하나씩 두지 않고, 큐 + 워커 N개로 처리한다.
    · 도구 실행은 tools.run_parallel 로 한 턴 안에서도 병렬.
    """

    def __init__(self, workers: int = 3):
        self.tasks: queue.Queue = queue.Queue()
        self.results: queue.Queue = queue.Queue()
        self.busy: set[str] = set()
        self._lock = threading.Lock()
        self.threads = [threading.Thread(target=self._run, daemon=True) for _ in range(max(1, workers))]
        for t in self.threads:
            t.start()

    def ask(self, agent: Agent, text: str, world=None, attachments=None):
        agent.history.append(("user", text))
        agent.thinking = True
        with self._lock:
            self.busy.add(agent.name)
        self.tasks.put((agent, text, world, attachments or []))

    def ask_many(self, pairs, world=None):
        """[(agent, text), ...] 를 한 번에 던진다 (전원 동시 처리)."""
        for agent, text in pairs:
            self.ask(agent, text, world)

    def _run(self):
        while True:
            agent, text, world, att = self.tasks.get()
            calls = []
            try:
                if att:
                    text = _with_attachments(text, att)
                if world is not None:
                    turn = tool_agent.run_turn(
                        agent, text, world,
                        ask=lambda m, fallback_user_text="": ai_client.ask(
                            m, fallback_user_text=fallback_user_text, wait=6.0))
                    reply, source, calls = turn.reply, turn.source, turn.calls
                else:
                    reply, source = ai_client.ask(ai_client.persona(agent), fallback_user_text=text)
            except Exception:
                reply, source = "잠깐 정신이 팔렸어요. 다시 말해줄래요?", "offline"
            with self._lock:
                self.busy.discard(agent.name)
            self.results.put((agent, reply, source, calls))

    def poll(self):
        out = []
        while True:
            try:
                out.append(self.results.get_nowait())
            except queue.Empty:
                return out


def make_agents(office, looks: list[dict] | None = None, count: int = 5, seed: int = 11) -> list[Agent]:
    rng = random.Random(seed)
    if looks is None:
        looks = custom.load(count)
    agents = []
    for i in range(max(0, count)):
        desk = office.desks[i] if i < len(office.desks) else None    # 자리 없으면 핫데스크
        agents.append(Agent(i, looks[i % max(1, len(looks))], desk, office, rng))
    return agents
