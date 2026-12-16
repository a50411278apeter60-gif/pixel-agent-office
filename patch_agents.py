import io
p='agents.py'; s=io.open(p,encoding='utf-8').read()

# 1) 상태 필드
s=s.replace('''        self.direction = "down"
        self.walk_frame = 0''','''        self.direction = "down"
        self.walk_frame = 0

        # 협업/휴식 확장
        self.paused = False          # 업무 일시정지
        self.tasks: list[dict] = []  # 배정된 업무
        self.pose = "stand"          # stand | sit | lie | sleep
        self.rest_spot = None        # 눕는 자리(소파)
        self.zzz_t = 0.0''')

# 2) 상태 라벨 확장
s=s.replace('''            "chat": "대화 중",
        }.get(self.state, "일하는 중")''','''            "chat": "대화 중",
            "sofa": "소파에 누워 쉬는 중",
            "sleep": "자는 중",
            "focus": "집중 근무 중",
        }.get(self.state, "일하는 중")''')

# 3) 업무/상태 API
s=s.replace('''    def say(self, text: str, seconds: float = 6.0):''','''    def assign_task(self, task: dict):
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

    def say(self, text: str, seconds: float = 6.0):''')

# 4) 휴식 행동 추가 (일할 땐 책상, 쉴 땐 커피/소파/수면)
s=s.replace('''    def choose_next_action(self):
        r = self.rng.random()
        if r < 0.38:
            self._go_to(self.home, "work")
        elif r < 0.58:
            self._go_to(self.office.coffee_point(), "coffee")
        elif r < 0.72:
            self._go_to(self.office.meeting_point(), "meeting")
        elif r < 0.92:
            self._go_to(self.office.random_walkable(), "walk")
        else:
            self.state = "idle"
            self.timer = self.rng.uniform(2.0, 5.0)
        if self.rng.random() < 0.35:
            self.say(self.rng.choice(CHATTER), self.rng.uniform(4, 7))''',
'''    def choose_next_action(self):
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
        self.timer = self.rng.uniform(5, 10)''')

# 5) 수면 중 zzz
s=s.replace('''            self.timer -= dt
            if self.state == "work":
                self.type_phase += dt * 6''','''            self.timer -= dt
            if self.state == "work":
                self.type_phase += dt * 6
            if self.state == "sleep":
                self.zzz_t -= dt
                if self.zzz_t <= 0:
                    self.zzz_t = self.rng.uniform(6, 12)
                    self.say("💤", 2.2)''')

# 6) 눕기/자기 렌더링 (스프라이트 회전)
s=s.replace('''    def draw(self, surf: pygame.Surface):
        walking = bool(self.path)''','''    def draw(self, surf: pygame.Surface):
        if self.pose in ("lie", "sleep") and not self.path:
            self._draw_lying(surf)
            return
        walking = bool(self.path)''')

s=s.replace('''            typing=(self.state == "work" and not walking),''','''            typing=(self.state == "work" and not walking),''')

s=s.rstrip() + '''

    # ------------------------------------------------------- 눕기/자기 ----
    def _draw_lying(self, surf: pygame.Surface):
        """소파에 누운 모습: 서 있는 스프라이트를 90° 돌려서 그린다."""
        pad = 26
        tmp = pygame.Surface((pad * 2, pad * 2), pygame.SRCALPHA)
        sprite.draw_agent(tmp, pad, pad + 9, self.look,
                          direction="down", walking=False, frame=0,
                          blink=(self.pose == "sleep"), typing=False, shadow=False)
        rot = pygame.transform.rotate(tmp, -90 if self.facing >= 0 else 90)
        surf.blit(rot, (int(self.px - rot.get_width() / 2), int(self.py - rot.get_height() / 2)))
'''
io.open(p,'w',encoding='utf-8').write(s)
print('agents patched')
