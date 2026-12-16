"""
store.py -- 대화 기록 · 사무실 상태 저장/불러오기
=================================================
앱을 나갔다 들어와도, 업데이트를 해도 남아야 한다.

  data/chat_history.json   직원별 대화(최근 N턴)
  data/state.json          업무 보드 · 메모 · 회의 · 티켓 · 직원 목록(이름/직책/외형)

저장 시점:
  · 앱 종료 직전
  · 20초에 한 번 자동 저장 (변경이 있을 때만)
  · 새 직원 추가/설정 변경 즉시
"""

from __future__ import annotations

import json
import time
from pathlib import Path

try:
    import paths
    CHAT_PATH = paths.CHAT_PATH
    STATE_PATH = paths.STATE_PATH
except Exception:                                              # noqa: BLE001
    _d = Path.home() / ".pixel_agent_office" / "data"
    _d.mkdir(parents=True, exist_ok=True)
    CHAT_PATH = _d / "chat_history.json"
    STATE_PATH = _d / "state.json"

MAX_TURNS = 40          # 직원 1명당 보관할 메시지 수


# --------------------------------------------------------------------------
def _write(path: Path, obj) -> bool:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(path)                     # 원자적 교체 (중간에 죽어도 안전)
        return True
    except Exception:                                          # noqa: BLE001
        return False


def _read(path: Path) -> dict:
    try:
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8")) or {}
    except Exception:                                          # noqa: BLE001
        pass
    return {}


# ------------------------------------------------------------ 대화 기록 ----
def save_chats(agents) -> bool:
    data = {"version": 1, "saved_at": time.strftime("%Y-%m-%d %H:%M:%S"), "agents": {}}
    for a in agents:
        hist = getattr(a, "history", None) or []
        data["agents"][a.name] = [{"role": r, "content": c} for r, c in hist[-MAX_TURNS:]]
    return _write(CHAT_PATH, data)


def load_chats(agents) -> int:
    """이름이 같은 직원에게 대화를 되돌려준다. 복원한 직원 수를 돌려준다."""
    data = _read(CHAT_PATH)
    by_name = data.get("agents") or {}
    n = 0
    for a in agents:
        rows = by_name.get(a.name)
        if not rows:
            continue
        hist = []
        for r in rows:
            try:
                role, content = r.get("role"), r.get("content")
            except AttributeError:
                continue
            if role in ("user", "assistant") and isinstance(content, str):
                hist.append((role, content))
        if hist:
            a.history = hist[-MAX_TURNS:]
            n += 1
    return n


# ------------------------------------------------------- 사무실 상태 ----
def save_state(world, agents) -> bool:
    def task(t):
        return {k: t.get(k) for k in ("id", "title", "priority", "owner", "done", "by", "kind")}

    data = {
        "version": 1,
        "saved_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "tasks": [task(t) for t in getattr(world, "tasks", [])][-200:],
        "notes": [{"text": n.get("text"), "author": n.get("author")}
                  for n in getattr(world, "notes", [])][-100:],
        "meetings": [{"title": m.get("title"), "at": m.get("at"), "who": m.get("who")}
                     for m in getattr(world, "meetings", [])][-60:],
        "coffee": getattr(world, "coffee_level", 78),
        "agents": [{"name": a.name, "role": a.role, "look": dict(a.look)} for a in agents],
    }
    return _write(STATE_PATH, data)


def load_state(world, agents) -> dict:
    """업무/메모/회의를 되살린다. 저장된 정보 요약을 돌려준다."""
    data = _read(STATE_PATH)
    if not data:
        return {}
    try:
        tasks = data.get("tasks") or []
        if tasks:
            world.tasks = tasks
            world._task_no = max([t.get("id", 0) for t in tasks] + [0]) + 1
        notes = data.get("notes") or []
        if notes:
            world.notes = notes
        meetings = data.get("meetings") or []
        if meetings:
            world.meetings = meetings
        if isinstance(data.get("coffee"), int):
            world.coffee_level = data["coffee"]
    except Exception:                                          # noqa: BLE001
        pass
    return {"tasks": len(data.get("tasks") or []), "notes": len(data.get("notes") or []),
            "saved_at": data.get("saved_at", "")}


# --------------------------------------------------- 자동 저장 타이머 ----
class AutoSaver:
    """20초마다 조용히 저장. 마지막 저장 이후 바뀐 게 없으면 건너뛴다."""

    def __init__(self, world, agents, interval: float = 20.0):
        self.world, self.agents, self.interval = world, agents, interval
        self.t = 0.0
        self._sig = ""
        self.last_save = ""

    def _signature(self) -> str:
        parts = [f"{len(self.agents)}"]
        for a in self.agents:
            parts.append(f"{a.name}:{len(getattr(a, 'history', []))}:{a.role}")
        parts.append(f"{len(getattr(self.world, 'tasks', []))}:{len(getattr(self.world, 'notes', []))}")
        parts.append(f"{len(getattr(self.world, 'meetings', []))}")
        return "|".join(parts)

    def tick(self, dt: float, force: bool = False):
        self.t += dt
        if not force and self.t < self.interval:
            return
        self.t = 0.0
        sig = self._signature()
        if not force and sig == self._sig:
            return
        self.save()

    def save(self):
        save_chats(self.agents)
        save_state(self.world, self.agents)
        self._sig = self._signature()
        self.last_save = time.strftime("%H:%M:%S")
