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
    AGENT_PATH = paths.DATA_DIR / "agents.json"
except Exception:                                              # noqa: BLE001
    _d = Path.home() / ".pixel_agent_office" / "data"
    _d.mkdir(parents=True, exist_ok=True)
    CHAT_PATH = _d / "chat_history.json"
    STATE_PATH = _d / "state.json"
    AGENT_PATH = _d / "agents.json"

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
def _task(t):
    return {k: t.get(k) for k in ("id", "title", "priority", "owner", "done", "by", "kind")}


def save_state(world, agents) -> bool:
    """사무실의 **모든** 상태를 저장한다 (하나도 빠짐없이)."""
    def _jsonable(v):
        if isinstance(v, (str, int, float, bool)) or v is None:
            return v
        if isinstance(v, dict):
            return {str(k): _jsonable(x) for k, x in v.items()}
        if isinstance(v, (list, tuple)):
            return [_jsonable(x) for x in v]
        return str(v)

    data = {
        "version": 2,
        "saved_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        # 업무/회의/메모/티켓/PR/회의록/빌드/작업로그/집중
        "tasks": [_task(t) for t in getattr(world, "tasks", [])][-300:],
        "meetings": _jsonable(getattr(world, "meetings", []))[-120:],
        "notes": _jsonable(getattr(world, "notes", []))[-200:],
        "tickets": _jsonable(getattr(world, "tickets", []))[-200:],
        "prs": _jsonable(getattr(world, "prs", []))[-120:],
        "minutes": _jsonable(getattr(world, "minutes", []))[-120:],
        "builds": _jsonable(getattr(world, "builds", []))[-120:],
        "worklog": _jsonable(getattr(world, "worklog", []))[-300:],
        "focus": _jsonable(getattr(world, "focus", {})),
        "log": [{"agent": c.agent, "tool": c.tool, "args": _jsonable(c.args), "ok": c.ok,
                 "msg": c.msg[:400], "at": c.at} for c in getattr(world, "log", [])][-300:],
        # 사무실 환경
        "coffee": getattr(world, "coffee_level", 78),
        "server": _jsonable(getattr(world, "server", {})),
        "plant_water": getattr(world, "plant_water", 0.0),
        "idea_i": getattr(world, "idea_i", 0),
        "notice": getattr(world, "notice", ""),
        "last_task": _jsonable(getattr(world, "last_task", None)),
        # 번호 카운터 (새 업무가 기존 번호를 덮지 않게)
        "counters": {
            "task": getattr(world, "_task_no", 1),
            "meeting": getattr(world, "_meeting_no", 1),
            "ticket": getattr(world, "_ticket_no", 431),
            "pr": getattr(world, "_pr_no", 88),
            "build": getattr(world, "_build_no", 12),
        },
        # 직원 명단(이름/직책/외형)
        "agents": [{"name": a.name, "role": a.role, "look": dict(a.look)} for a in agents],
    }
    return _write(STATE_PATH, data)


def load_state(world, agents) -> dict:
    """저장된 사무실 상태를 전부 되살린다."""
    data = _read(STATE_PATH)
    if not data:
        return {}
    try:
        if isinstance(data.get("tasks"), list) and data["tasks"]:
            world.tasks = data["tasks"]
        for key, attr in (("meetings", "meetings"), ("notes", "notes"), ("tickets", "tickets"),
                          ("prs", "prs"), ("minutes", "minutes"), ("builds", "builds"),
                          ("worklog", "worklog")):
            if isinstance(data.get(key), list):
                setattr(world, attr, data[key])
        if isinstance(data.get("focus"), dict):
            world.focus = {int(k) if str(k).isdigit() else k: v for k, v in data["focus"].items()}
        if isinstance(data.get("server"), dict):
            world.server.update(data["server"])
        if isinstance(data.get("coffee"), int):
            world.coffee_level = data["coffee"]
        if isinstance(data.get("plant_water"), (int, float)):
            world.plant_water = float(data["plant_water"])
        if isinstance(data.get("idea_i"), int):
            world.idea_i = data["idea_i"]
        if isinstance(data.get("notice"), str):
            world.notice = data["notice"]
        if data.get("last_task"):
            world.last_task = data["last_task"]
        c = data.get("counters") or {}
        world._task_no = max(int(c.get("task", 1)),
                             max([t.get("id", 0) for t in world.tasks] + [0]) + 1)
        world._meeting_no = int(c.get("meeting", 1))
        world._ticket_no = int(c.get("ticket", 431))
        world._pr_no = int(c.get("pr", 88))
        world._build_no = int(c.get("build", 12))
    except Exception:                                          # noqa: BLE001
        pass
    return {"tasks": len(getattr(world, "tasks", [])), "notes": len(getattr(world, "notes", [])),
            "meetings": len(getattr(world, "meetings", [])), "saved_at": data.get("saved_at", "")}


# ------------------------------------------------------- 직원 상세 정보 ----
def save_agents(agents) -> bool:
    """직원 정보(외형·상태·자리·맡은 일)까지 전부 저장."""
    rows = []
    for a in agents:
        rows.append({
            "idx": a.idx,
            "name": a.name,
            "role": a.role,
            "look": dict(a.look),
            "state": a.state,
            "pose": getattr(a, "pose", "stand"),
            "paused": bool(getattr(a, "paused", False)),
            "desk": getattr(a.desk, "idx", None) if getattr(a, "desk", None) is not None else None,
            "home": list(getattr(a, "home", (0, 0))),
            "pos": [round(getattr(a, "px", 0), 1), round(getattr(a, "py", 0), 1)],
            "direction": getattr(a, "direction", "down"),
            "tasks": [_task(t) for t in getattr(a, "tasks", [])][-50:],
        })
    return _write(AGENT_PATH, {"version": 2, "saved_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                               "count": len(rows), "agents": rows})


def load_agents() -> list[dict]:
    data = _read(AGENT_PATH)
    rows = data.get("agents") or []
    return [r for r in rows if isinstance(r, dict) and r.get("look")]


def apply_agent_state(agents, rows) -> int:
    """저장된 직원 상태(일시정지/맡은 일/자세)를 되돌려준다."""
    by_name = {r.get("name"): r for r in rows}
    n = 0
    for a in agents:
        r = by_name.get(a.name)
        if not r:
            continue
        try:
            a.paused = bool(r.get("paused"))
            a.pose = r.get("pose", "stand")
            if r.get("state"):
                a.state = r["state"]
            if isinstance(r.get("tasks"), list):
                a.tasks = r["tasks"]
            if isinstance(r.get("home"), list) and len(r["home"]) == 2:
                a.home = tuple(r["home"])
            if isinstance(r.get("pos"), list) and len(r["pos"]) == 2:
                a.px, a.py = float(r["pos"][0]), float(r["pos"][1])
            n += 1
        except Exception:                                      # noqa: BLE001
            continue
    return n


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
            parts.append(f"{a.name}:{len(getattr(a, 'history', []))}:{a.role}:{a.state}:{a.pose}")
        w = self.world
        parts.append(f"{len(getattr(w, 'tasks', []))}:{len(getattr(w, 'notes', []))}")
        parts.append(f"{len(getattr(w, 'meetings', []))}:{len(getattr(w, 'tickets', []))}")
        parts.append(f"{len(getattr(w, 'prs', []))}:{len(getattr(w, 'builds', []))}")
        parts.append(f"{len(getattr(w, 'log', []))}:{getattr(w, 'coffee_level', 0)}")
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
        save_agents(self.agents)
        self._sig = self._signature()
        self.last_save = time.strftime("%H:%M:%S")
