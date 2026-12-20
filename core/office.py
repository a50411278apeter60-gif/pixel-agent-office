"""core/office — 오피스 상태(에이전트·상태·도구 이벤트·레이아웃).

원본 server/ 의 상태 관리(agents, agentStatus, agentToolStart/Done, agentMoves)를
파이썬으로 옮긴 것. 전송 계층은 server.py 가 담당한다.
"""
from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from typing import Any

from .characters import CharacterProfile, Look, ROLES, repeat_for
from .furniture import catalog as furniture_catalog
from .layout import Area, Layout, PlacedFurniture, TileType
from .messages import Msg, server_message

ACTIVITIES = ("writing", "reading", "running", "waiting", "idle")


@dataclass
class Agent:
    id: str
    profile: CharacterProfile
    status: str = "idle"          # idle | working | resting | talking
    activity: str = "idle"        # writing | reading | running | waiting | idle
    tool: str = ""
    task: str = ""
    col: int = 0
    row: int = 0
    seated: bool = False
    seat_id: str | None = None
    context_usage: float = 0.0
    created_at: float = field(default_factory=time.time)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id, "name": self.profile.name, "role": self.profile.role,
            "look": self.profile.look.to_dict(), "status": self.status,
            "activity": self.activity, "tool": self.tool, "task": self.task,
            "col": self.col, "row": self.row, "seated": self.seated, "seatId": self.seat_id,
            "contextUsage": round(self.context_usage, 3),
        }


class Office:
    """오피스 한 개. 서버가 소유하고 웹뷰가 미러링한다."""

    def __init__(self, layout: Layout | None = None) -> None:
        from . import assets as _assets
        self.layout_raw = _assets.load_layout()
        self.seats = _assets.derive_seats(self.layout_raw) if self.layout_raw else []
        self.profiles = _assets.load_profiles()
        self.catalog = _assets.load_catalog()
        self.layout = layout or self.default_layout()
        self.agents: dict[str, Agent] = {}
        self.selected: str | None = None

    # ---------- 초기 레이아웃 ----------
    @staticmethod
    def default_layout() -> Layout:
        lay = Layout(cols=24, rows=15)
        for row in range(lay.rows):
            for col in range(lay.cols):
                lay.set_tile(col, row, TileType.WALL if row == 0 else TileType.FLOOR_2)
        for i, (col, row) in enumerate([(3, 4), (7, 4), (11, 4), (15, 4), (19, 4)]):
            lay.place(PlacedFurniture(uid=f"desk{i}", type="desk", col=col, row=row))
            lay.place(PlacedFurniture(uid=f"chair{i}", type="chair", col=col, row=row + 1))
        lay.place(PlacedFurniture(uid="coffee0", type="coffee", col=2, row=10))
        lay.place(PlacedFurniture(uid="sofa0", type="sofa", col=18, row=11))
        lay.place(PlacedFurniture(uid="board0", type="whiteboard", col=12, row=2))
        lay.place(PlacedFurniture(uid="plant0", type="plant", col=22, row=13))
        lay.areas.append(Area(id="a1", name="개발팀", col=2, row=2, w=10, h=6))
        lay.areas.append(Area(id="a2", name="휴게실", col=16, row=9, w=6, h=5, color="#f0b46e"))
        return lay

    # ---------- 에이전트 ----------
    def add_agent(self, name: str, role: str | None = None, look: dict[str, Any] | None = None) -> Agent:
        worn = [a.profile.look for a in self.agents.values()]
        palette = (len(self.agents)) % 7 if look is None else int(look.get("palette", 0)) % 7
        lk = Look.from_dict(look) if look else Look(palette=palette, repeat=repeat_for(palette, worn))
        lk.repeat = int(look.get("repeat")) if look and "repeat" in look else repeat_for(palette, worn)
        aid = "ag" + uuid.uuid4().hex[:8]
        scol, srow, seat_id = self._free_seat_pair()
        agent = Agent(id=aid, profile=CharacterProfile(name, role or ROLES[len(self.agents) % len(ROLES)], lk),
                      col=scol, row=srow, seat_id=seat_id)
        self.agents[aid] = agent
        if self.selected is None:
            self.selected = aid
        return agent

    def _free_seat_pair(self) -> tuple[int, int, str | None]:
        taken_ids = {a.seat_id for a in self.agents.values() if a.seat_id}
        for st in self.seats:
            if st["id"] not in taken_ids:
                return st["col"], st["row"], st["id"]
        col, row = self._free_seat()
        return col, row, None

    def _free_seat(self) -> tuple[int, int]:
        taken = {(a.col, a.row) for a in self.agents.values()}
        for f in self.layout.furniture:
            if f.type == "chair" and (f.col, f.row) not in taken:
                return f.col, f.row
        return 4, 6

    def close_agent(self, aid: str) -> bool:
        if aid in self.agents:
            del self.agents[aid]
            if self.selected == aid:
                self.selected = next(iter(self.agents), None)
            return True
        return False

    def set_status(self, aid: str, status: str | None = None, activity: str | None = None,
                   tool: str | None = None, task: str | None = None) -> Agent | None:
        a = self.agents.get(aid)
        if not a:
            return None
        if status in ("idle", "working", "resting", "talking"):
            a.status = status
        if activity in ACTIVITIES:
            a.activity = activity
        if tool is not None:
            a.tool = tool
        if task is not None:
            a.task = task
        a.seated = a.status == "working"
        return a

    # ---------- 메시지 ----------
    def snapshot(self) -> list[Msg]:
        """접속 직후 보내는 초기 상태 (원본 existingAgents + layoutLoaded + furnitureLoaded)."""
        return [
            server_message("existingAgents", agents=[a.to_dict() for a in self.agents.values()],
                           selected=self.selected),
            server_message("layoutLoaded", layout=self.layout.to_dict()),
            server_message("furnitureLoaded", furniture=furniture_catalog()),
            server_message("characterProfilesLoaded",
                           profiles=[a.profile.to_dict() for a in self.agents.values()]),
            server_message("areaMappingsLoaded", areas=[x.to_dict() for x in self.layout.areas]),
        ]

    def handle(self, msg: dict[str, Any]) -> list[Msg]:
        """클라이언트 메시지 처리 → 돌려줄 메시지들."""
        t = str(msg.get("type", ""))
        out: list[Msg] = []
        if t == "agentSelected":
            aid = str(msg.get("agentId") or "")
            if aid in self.agents:
                self.selected = aid
                out.append(server_message("agentSelected", agentId=aid))
        elif t == "agentStatus":
            a = self.set_status(str(msg.get("agentId") or ""), msg.get("status"),
                                msg.get("activity"), msg.get("tool"), msg.get("task"))
            if a:
                out.append(server_message("agentStatus", agent=a.to_dict()))
        elif t == "agentToolStart":
            a = self.set_status(str(msg.get("agentId") or ""), "working", "running", msg.get("tool") or "")
            if a:
                out.append(server_message("agentToolStart", agentId=a.id, tool=a.tool))
        elif t == "agentToolDone":
            a = self.set_status(str(msg.get("agentId") or ""), None, msg.get("activity") or "waiting")
            if a:
                out.append(server_message("agentToolDone", agentId=a.id, tool=str(msg.get("tool") or ""),
                                          ok=bool(msg.get("ok", True))))
        elif t == "setTile":
            ok = self.layout.set_tile(int(msg.get("col", -1)), int(msg.get("row", -1)), int(msg.get("tile", 255)))
            out.append(server_message("layoutLoaded", layout=self.layout.to_dict(), changed="setTile", ok=ok))
        elif t == "placeFurniture":
            f = PlacedFurniture.from_dict({"uid": msg.get("uid") or uuid.uuid4().hex[:6],
                                           "type": msg.get("furnitureType") or "desk",
                                           "col": int(msg.get("col", 0)), "row": int(msg.get("row", 0))})
            self.layout.place(f)
            out.append(server_message("layoutLoaded", layout=self.layout.to_dict(), changed="place"))
        elif t == "removeFurniture":
            self.layout.remove(str(msg.get("uid") or ""))
            out.append(server_message("layoutLoaded", layout=self.layout.to_dict(), changed="remove"))
        elif t == "importLayout":
            self.layout = Layout.from_dict(msg.get("layout"))
            out.append(server_message("layoutLoaded", layout=self.layout.to_dict(), changed="import"))
        elif t in ("exportLayout", "requestLayout"):
            out.append(server_message("exportLayout", layout=self.layout.to_dict()))
        elif t == "addAgent":
            a = self.add_agent(str(msg.get("name") or "새 직원"), msg.get("role"), msg.get("look"))
            out.append(server_message("agentCreated", agent=a.to_dict()))
        elif t == "closeAgent":
            ok = self.close_agent(str(msg.get("agentId") or ""))
            out.append(server_message("agentClosed", agentId=str(msg.get("agentId") or ""), ok=ok))
        elif t == "agentCharacterEdit":
            a = self.agents.get(str(msg.get("agentId") or ""))
            if a:
                a.profile.look = Look.from_dict(msg.get("look"))
                out.append(server_message("agentLabelUpdated", agent=a.to_dict()))
        else:
            out.append(server_message("error", message=f"알 수 없는 메시지: {t}"))
        return out
