import io
# ---------------- 1) ChatWorker: 여러 직원이 동시에 생각 ----------------
p='agents.py'; s=io.open(p,encoding='utf-8').read()
start=s.index('class ChatWorker:')
end=s.index('def make_agents(')
new='''class ChatWorker:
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

    def ask(self, agent: Agent, text: str, world=None):
        agent.history.append(("user", text))
        agent.thinking = True
        with self._lock:
            self.busy.add(agent.name)
        self.tasks.put((agent, text, world))

    def ask_many(self, pairs, world=None):
        """[(agent, text), ...] 를 한 번에 던진다 (전원 동시 처리)."""
        for agent, text in pairs:
            self.ask(agent, text, world)

    def _run(self):
        while True:
            agent, text, world = self.tasks.get()
            calls = []
            try:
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


'''
s=s[:start]+new+s[end:]
io.open(p,'w',encoding='utf-8').write(s)
print('ChatWorker -> parallel pool')

# ---------------- 2) run_turn: 계획된 도구를 병렬 실행 ----------------
p='tool_agent.py'; s=io.open(p,encoding='utf-8').read()
old='''    seen: set[tuple[str, str]] = set()
    for tl, args in planned:
        key = (tl.name, json.dumps(args, sort_keys=True, ensure_ascii=False))
        if key in seen:
            continue
        seen.add(key)
        turn.calls.append(world.call(agent, tl.name, args))'''
new='''    seen: set[tuple[str, str]] = set()
    batch: list[tuple] = []
    for tl, args in planned:
        key = (tl.name, json.dumps(args, sort_keys=True, ensure_ascii=False))
        if key in seen:
            continue
        seen.add(key)
        batch.append((tl, args))
    # 계획된 도구들은 **동시에** 실행 (파일/웹/명령/팀 배정 등)
    turn.calls.extend(tools.run_parallel(world, agent, batch))'''
assert old in s
s=s.replace(old,new)

old2='''                for name, args in payload[:3]:
                    key = (name, json.dumps(args, sort_keys=True, ensure_ascii=False))
                    if key in seen or name not in tools.TOOLS:
                        continue
                    seen.add(key)
                    c = world.call(agent, name, args)
                    turn.calls.append(c)
                    extra.append(c)'''
new2='''                more = []
                for name, args in payload[:3]:
                    key = (name, json.dumps(args, sort_keys=True, ensure_ascii=False))
                    if key in seen or name not in tools.TOOLS:
                        continue
                    seen.add(key)
                    more.append((tools.TOOLS[name], args))
                if more:
                    done = tools.run_parallel(world, agent, more)
                    turn.calls.extend(done)
                    extra.extend(done)'''
assert old2 in s
s=s.replace(old2,new2)
io.open(p,'w',encoding='utf-8').write(s)
print('run_turn -> parallel')
