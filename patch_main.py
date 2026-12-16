import io
p='main.py'; s=io.open(p,encoding='utf-8').read()

# 1) World 에 직원 추가 훅 연결 + 병렬 워커
s=s.replace('''        self.toolworld.ask_fn = lambda m: ai_client.ask(m, wait=6.0)
        self.worker = ChatWorker()''','''        self.toolworld.ask_fn = lambda m: ai_client.ask(m, wait=6.0)
        self.toolworld.on_spawn = self.spawn_agent        # 도구로 직원 추가
        self.worker = ChatWorker(workers=3)               # 병렬 처리''')

# 2) spawn_agent 메서드 + 모델 예열
s=s.replace('''    def draw(self):''','''    # ------------------------------------------------------- 직원 추가 ----
    def spawn_agent(self, name: str = "", role: str = ""):
        """새 직원을 만든다. (도구/키 입력 둘 다 여기로 온다)"""
        import custom as _custom
        idx = len(self.agents)
        free = [d for d in self.office.desks if all(a.desk is not d for a in self.agents)]
        if not free:
            return None
        roles = [r[0] for r in _custom.ROLES]
        role_i = roles.index(role) if role in roles else idx % len(roles)
        look = dict(_custom.DEFAULT_LOOKS[idx % len(_custom.DEFAULT_LOOKS)])
        look["name"] = (name or f"에이전트{idx + 1}")[:10]
        look["role"] = role_i
        ag = Agent(idx, look, free[0], self.office, random.Random(100 + idx))
        self.agents.append(ag)
        self.toolworld.agents = self.agents
        self.selected = len(self.agents) - 1
        self._save_looks()
        self.toolworld.notify(f"{ag.name}({ag.role}) 입사!", 5)
        return ag

    def add_agent_manual(self):
        """사람이 직접 직원을 추가한다 → 이름/직책은 커스터마이즈 패널에서 바로 수정."""
        ag = self.spawn_agent()
        if ag is None:
            self.toolworld.notify("빈 자리가 없어요 (책상 부족)", 4)
            return
        self.mode = "custom"
        self.custom_panel.focus_name = True

    def _save_looks(self):
        try:
            looks = [dict(a.look) for a in self.agents]
            custom.save(looks) if hasattr(custom, "save") else None
        except Exception:
            pass

    def draw(self):''')

# 3) 키: N = 직원 추가
s=s.replace('''                elif e.key == pygame.K_t:
                    self.mode = "tools"
                    self.tools_panel.open()''','''                elif e.key == pygame.K_n:
                    self.add_agent_manual()
                elif e.key == pygame.K_t:
                    self.mode = "tools"
                    self.tools_panel.open()''')
io.open(p,'w',encoding='utf-8').write(s)
print('main patched')
