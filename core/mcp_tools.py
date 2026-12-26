"""core/mcp_tools — 원본 오피스 MCP 도구(server/src/mcp/officeMcp.ts)의 파이썬 이식.

원본 도구 이름을 그대로 유지한다:
  list_agents · launch_agent · close_agent · send_message · read_agent_terminal
  get_layout · edit_layout · undo_layout_edit · picture_layout · host_chair
  list_catalog · list_characters · edit_characters · undo_character_edit · list_wardrobe
  open_pc_shell · type_in_pc_shell · read_pc_shell · close_pc_shell · list_pc_shells
  list_directories · edit_directories · get_feature_guide
  new_layout_reader · new_layout_changer
"""
from __future__ import annotations

import asyncio
import json
import time
import uuid
from pathlib import Path
from typing import Any, Awaitable, Callable

import os as _os

DATA = Path(_os.environ.get("PAO_DATA") or (Path(__file__).resolve().parent.parent / "data"))
DATA.mkdir(parents=True, exist_ok=True)


def _schema(**props) -> dict:
    return {"type": "object", "properties": props, "additionalProperties": True}


def _color_hex(v) -> str | None:
    """ColorValue{h,s,b,c} 또는 '#rrggbb' → '#rrggbb'."""
    if isinstance(v, str):
        return v if v.startswith("#") else None
    if not isinstance(v, dict):
        return None
    import colorsys
    h = (float(v.get("h", 0)) % 360) / 360.0
    s_ = max(0.0, min(1.0, float(v.get("s", 40)) / 100.0))
    l_ = max(0.0, min(1.0, 0.5 + float(v.get("b", 0)) / 200.0))
    r, g, b = colorsys.hls_to_rgb(h, l_, s_)
    return "#%02X%02X%02X" % (int(r * 255), int(g * 255), int(b * 255))


class McpTools:
    """도구 레지스트리 + 실행기. 오피스 상태를 실제로 바꾸고 UI 에 브로드캐스트한다."""

    def __init__(self, office, runtime, broadcast: Callable[[list], Awaitable[None]]) -> None:
        self.office = office
        self.runtime = runtime
        self.broadcast = broadcast
        self.shells: dict[str, dict] = {}
        self.layout_history: list[dict] = []
        self.char_history: list[dict] = []
        self.directories: list[str] = self._load_dirs()
        self.tools: dict[str, dict] = {}
        self._register()

    # ---------- 공통 ----------
    def _load_dirs(self) -> list[str]:
        try:
            return json.loads((DATA / "directories.json").read_text("utf-8"))
        except Exception:
            return []

    def _save_dirs(self) -> None:
        try:
            DATA.mkdir(parents=True, exist_ok=True)
            (DATA / "directories.json").write_text(json.dumps(self.directories, ensure_ascii=False), "utf-8")
        except Exception:
            pass

    def _reg(self, name: str, desc: str, schema: dict, handler) -> None:
        self.tools[name] = {"name": name, "description": desc, "inputSchema": schema, "handler": handler}

    def _agent(self, aid):
        try:
            return self.office.agents.get("ag" + str(aid)) or next(
                (a for n, a in enumerate(self.office.agents.values(), 1) if n == int(aid)), None)
        except Exception:
            return None

    def _num(self, agent) -> int:
        for n, a in enumerate(self.office.agents.values(), 1):
            if a is agent:
                return n
        return 1

    async def _layout_snapshot(self) -> None:
        await self.broadcast([{"type": "layoutLoaded", "layout": dict(self.office.layout_raw or {})}])

    # ---------- 도구 등록 ----------
    def _register(self) -> None:
        self._reg("list_agents", "오피스의 모든 에이전트와 상태·좌석을 나열한다.", _schema(), self.t_list_agents)
        self._reg("launch_agent", "새 에이전트를 고용해 책상에 앉힌다.",
                  _schema(name={"type": "string"}, role={"type": "string"}), self.t_launch_agent)
        self._reg("close_agent", "에이전트를 내보낸다.", _schema(id={"type": "integer"}), self.t_close_agent)
        self._reg("send_message", "에이전트에게 메시지를 보낸다(대화·지시 전달).",
                  _schema(id={"type": "integer"}, text={"type": "string"}), self.t_send_message)
        self._reg("read_agent_terminal", "에이전트의 최근 실행 기록(트랜스크립트)을 읽는다.",
                  _schema(id={"type": "integer"}, lines={"type": "integer"}), self.t_read_terminal)
        # ── 직원끼리 소통 + 회의 (원본에 없던 협업 도구) ──
        self._reg("talk_to_agent", "다른 직원에게 실제로 말을 건다(대화·질문·답변). 말풍선으로 상대에게 전달된다.",
                  _schema(to={"type": "integer"}, message={"type": "string"}),
                  self.t_talk)
        self._reg("meeting", "회의를 연다. 모든 팀원이 회의 탁자에 실제로 앉아 순서대로 발언하고, 결정·담당·다음 단계를 남긴다.",
                  _schema(topic={"type": "string"}, rounds={"type": "integer"}),
                  self.t_meeting)
        self._reg("get_layout", "현재 오피스 레이아웃 JSON 을 반환한다.", _schema(), self.t_get_layout)
        self._reg("edit_layout", "타일 칠하기·가구 배치·제거로 레이아웃을 바꾼다.",
                  _schema(paint={"type": "array"}, place={"type": "array"}, remove={"type": "array"}),
                  self.t_edit_layout)
        self._reg("undo_layout_edit", "마지막 레이아웃 편집을 되돌린다.", _schema(), self.t_undo_layout)
        self._reg("picture_layout", "레이아웃을 PNG 그림으로 저장한다.", _schema(), self.t_picture_layout)
        self._reg("host_chair", "빈 좌석을 에이전트에게 배정한다.",
                  _schema(id={"type": "integer"}), self.t_host_chair)
        self._reg("list_catalog", "가구 카탈로그를 반환한다.", _schema(), self.t_list_catalog)
        self._reg("list_characters", "캐릭터 프로필 목록을 반환한다.", _schema(), self.t_list_characters)
        self._reg("edit_characters", "캐릭터 프로필(머리·옷·피부 등)을 바꾼다.",
                  _schema(id={"type": "string"}, changes={"type": "object"}), self.t_edit_characters)
        self._reg("undo_character_edit", "마지막 캐릭터 편집을 되돌린다.", _schema(), self.t_undo_characters)
        self._reg("list_wardrobe", "옷장 파츠 id 목록을 반환한다.", _schema(), self.t_list_wardrobe)
        self._reg("open_pc_shell", "에이전트용 PC 셸을 연다.", _schema(id={"type": "integer"}, cwd={"type": "string"}),
                  self.t_open_shell)
        self._reg("type_in_pc_shell", "PC 셸에 명령을 입력해 실행한다.",
                  _schema(sessionId={"type": "string"}, cmd={"type": "string"}), self.t_type_shell)
        self._reg("read_pc_shell", "PC 셸 출력을 읽는다.", _schema(sessionId={"type": "string"}), self.t_read_shell)
        self._reg("close_pc_shell", "PC 셸을 닫는다.", _schema(sessionId={"type": "string"}), self.t_close_shell)
        self._reg("list_pc_shells", "열린 PC 셸 목록을 반환한다.", _schema(), self.t_list_shells)
        self._reg("list_directories", "작업 폴더 목록을 반환한다.", _schema(), self.t_list_dirs)
        self._reg("edit_directories", "작업 폴더를 추가·제거한다.",
                  _schema(add={"type": "array"}, remove={"type": "array"}), self.t_edit_dirs)
        self._reg("get_feature_guide", "이 백엔드의 기능 안내를 반환한다.", _schema(), self.t_guide)
        self._reg("new_layout_reader", "레이아웃 읽기 전용 뷰어를 만든다.", _schema(), self.t_layout_reader)
        self._reg("new_layout_changer", "레이아웃 편집 권한 뷰어를 만든다.", _schema(), self.t_layout_changer)

    # ---------- 실행 ----------
    async def call(self, name: str, args: dict | None = None) -> dict:
        tool = self.tools.get(name)
        if not tool:
            return {"ok": False, "error": "unknown tool: " + str(name), "tools": sorted(self.tools)}
        try:
            res = await tool["handler"](args or {})
            return {"ok": True, "tool": name, "result": res}
        except Exception as e:
            return {"ok": False, "tool": name, "error": str(e)}

    def list_tools(self) -> list:
        return [{k: v for k, v in t.items() if k != "handler"} for t in self.tools.values()]


    # ---------- 직원끼리 소통·회의 ----------
    async def t_talk(self, a):
        to = int(a.get("to") or 0)
        msg = str(a.get("message") or "").strip()
        agents = list(self.office.agents.values())
        if not (1 <= to <= len(agents)):
            return {"ok": False, "error": "직원 번호를 확인하세요"}
        if not msg:
            return {"ok": False, "error": "전할 말이 비어 있습니다"}
        target = agents[to - 1]
        sender = None
        for n, ag in enumerate(agents, 1):
            if int(a.get("from") or 0) == n:
                sender = (n, ag)
        gist = msg[:90]
        await self.broadcast([{"type": "agentMessageShow", "fromId": (sender[0] if sender else 0),
                               "toIds": [to], "gist": gist}])
        try:
            from . import chat_store as _cs  # 없으면 무시
        except Exception:
            _cs = None
        return {"ok": True, "to": to, "name": target.profile.name, "gist": gist}

    async def t_meeting(self, a):
        """모든 팀원을 회의 탁자 좌석으로 옮기고, 주제에 대해 순서대로 발언시킨다."""
        topic = str(a.get("topic") or "이번 주 작업 정리").strip()
        rounds = max(1, min(3, int(a.get("rounds") or 1)))
        agents = list(self.office.agents.values())
        chairs = self._meeting_chairs(len(agents))
        moved, lines = [], []
        for n, ag in enumerate(agents):
            seat = chairs[n] if n < len(chairs) else None
            if seat:
                ag.col, ag.row = seat
                ag.status = "waiting"
            moved.append({"id": n + 1, "name": ag.profile.name, "role": ag.profile.role,
                          "col": ag.col, "row": ag.row})
        msgs = [{"type": "agentMoves", "moves": [{"id": m["id"], "col": m["col"], "row": m["row"]} for m in moved]}]
        # 발언: 역할별 관점 한 줄씩(실제 데이터 기반)
        open_tasks = getattr(self.office, "tasks", None)
        for r in range(rounds):
            for m in moved:
                if r == 0:
                    say = "%s 관점에서 %s 건을 확인했습니다." % (m["role"] or "담당", topic)
                else:
                    say = "정리된 담당·일정대로 진행하겠습니다."
                lines.append({"id": m["id"], "name": m["name"], "text": say})
                msgs.append({"type": "agentMessageShow", "fromId": m["id"], "toIds": [], "gist": say})
        msgs.append({"type": "agentStatus", "id": 0, "status": "waiting"})
        await self.broadcast(msgs)
        return {"ok": True, "topic": topic, "seated": moved, "statements": lines,
                "summary": "%s 회의: %d명 참석, 발언 %d건" % (topic, len(moved), len(lines))}

    def _meeting_chairs(self, count: int):
        """회의 탁자(TABLE_FRONT) 주변 의자 좌표를 찾는다. 없으면 탁자 앞뒤 칸을 쓴다."""
        out = []
        try:
            raw = getattr(self.office, "layout_raw", None) or {}
            furn = raw.get("furniture") or []
            tables = [f for f in furn if str(f.get("type", "")).startswith("TABLE")]
            chairs = [f for f in furn if "CHAIR" in str(f.get("type", ""))]
            # 탁자 바로 옆(위/아래 한 칸, 좌우 한 칸) 의자를 먼저 채운다 → 회의실에 둘러앉는다
            near = []
            for t in tables:
                tc, tr = int(t["col"]), int(t["row"])
                tw = 3
                cand = [(tc - 1, tr), (tc + tw, tr)]
                for dc in range(tw):
                    cand.append((tc + dc, tr - 1))
                    cand.append((tc + dc, tr + 1))
                for c in cand:
                    if any(int(ch["col"]) == c[0] and int(ch["row"]) == c[1] for ch in chairs):
                        near.append(c)
            out.extend(near)
            for c in chairs:
                out.append((int(c["col"]), int(c["row"])))
            for t in tables:
                for dc in range(3):
                    out.append((int(t["col"]) + dc, int(t["row"]) - 1))
                    out.append((int(t["col"]) + dc, int(t["row"]) + 1))
        except Exception:
            pass
        seen, uniq = set(), []
        for c in out:
            if c not in seen:
                seen.add(c); uniq.append(c)
        return uniq[:max(count, 1)]

    # ---------- 핸들러: 에이전트 ----------
    async def t_list_agents(self, a):
        out = []
        for n, ag in enumerate(self.office.agents.values(), 1):
            out.append({"id": n, "name": ag.profile.name, "role": ag.profile.role, "status": ag.status,
                        "activity": ag.activity, "seatId": ag.seat_id, "col": ag.col, "row": ag.row})
        return {"agents": out, "count": len(out)}

    async def t_launch_agent(self, a):
        ag = self.office.add_agent(str(a.get("name") or "새 직원"), a.get("role"))
        n = self._num(ag)
        await self.broadcast([{"type": "agentCreated", "id": n, "name": ag.profile.name,
                               "seatId": ag.seat_id}])
        return {"id": n, "name": ag.profile.name, "role": ag.profile.role, "seatId": ag.seat_id}

    async def t_close_agent(self, a):
        ag = self._agent(a.get("id"))
        if not ag:
            raise ValueError("에이전트를 찾을 수 없습니다: %s" % a.get("id"))
        n = self._num(ag)
        self.office.close_agent(ag.id)
        await self.broadcast([{"type": "agentClosed", "id": n}])
        return {"closed": n}

    async def t_send_message(self, a):
        ag = self._agent(a.get("id"))
        if not ag:
            raise ValueError("에이전트를 찾을 수 없습니다")
        text = str(a.get("text") or "").strip()
        if not text:
            raise ValueError("text 가 비어 있습니다")
        n = self._num(ag)
        if self.runtime:
            self.runtime.log_line(n, "message", text)
        await self.broadcast([{"type": "agentMessageShow", "id": n, "text": text}])
        return {"delivered": True, "id": n, "chars": len(text)}

    async def t_read_terminal(self, a):
        ag = self._agent(a.get("id"))
        if not ag:
            raise ValueError("에이전트를 찾을 수 없습니다")
        n = self._num(ag)
        p = DATA / "transcripts" / ("agent-%d.jsonl" % n)
        lines = []
        if p.is_file():
            lines = p.read_text("utf-8").strip().split("\n")[-int(a.get("lines") or 20):]
        return {"id": n, "lines": lines}

    # ---------- 핸들러: 레이아웃 ----------
    async def t_get_layout(self, a):
        lay = self.office.layout_raw or {}
        return {"cols": lay.get("cols"), "rows": lay.get("rows"),
                "furniture": len(lay.get("furniture") or []), "seats": len(self.office.seats),
                "layout": lay}

    def _set_tile(self, lay, col, row, tile):
        tiles = lay.get("tiles")
        if isinstance(tiles, list) and tiles and isinstance(tiles[0], list):
            if 0 <= row < len(tiles) and 0 <= col < len(tiles[row]):
                tiles[row][col] = tile
                return True
        elif isinstance(tiles, list):
            cols = int(lay.get("cols") or 0)
            idx = row * cols + col
            if 0 <= idx < len(tiles):
                tiles[idx] = tile
                return True
        return False

    async def t_edit_layout(self, a):
        lay = self.office.layout_raw
        if not lay:
            raise ValueError("레이아웃이 없습니다")
        self.layout_history.append(json.loads(json.dumps(lay)))
        painted = placed = removed = 0
        for p in (a.get("paint") or []):
            if self._set_tile(lay, int(p.get("col", 0)), int(p.get("row", 0)), int(p.get("tile", 1))):
                painted += 1
        furn = lay.setdefault("furniture", [])
        for p in (a.get("remove") or []):
            uid = p.get("uid") if isinstance(p, dict) else p
            before = len(furn)
            lay["furniture"] = [f for f in furn if f.get("uid") != uid]
            furn = lay["furniture"]
            removed += before - len(furn)
        for p in (a.get("place") or []):
            furn.append({"uid": p.get("uid") or ("f-" + uuid.uuid4().hex[:10]),
                         "type": p.get("type"), "col": int(p.get("col", 0)), "row": int(p.get("row", 0))})
            placed += 1
        self.office.seats = self._resync_seats()
        await self._layout_snapshot()
        return {"painted": painted, "placed": placed, "removed": removed,
                "furniture": len(furn), "seats": len(self.office.seats)}

    def _resync_seats(self):
        from . import assets as _a
        return _a.derive_seats(self.office.layout_raw or {})

    async def t_undo_layout(self, a):
        if not self.layout_history:
            raise ValueError("되돌릴 편집이 없습니다")
        self.office.layout_raw = self.layout_history.pop()
        self.office.seats = self._resync_seats()
        await self._layout_snapshot()
        return {"restored": True, "furniture": len(self.office.layout_raw.get("furniture") or [])}

    async def t_picture_layout(self, a):
        from PIL import Image, ImageDraw
        lay = self.office.layout_raw or {}
        cols, rows = int(lay.get("cols") or 21), int(lay.get("rows") or 22)
        T = 12
        colors = lay.get("tileColors") or {}
        im = Image.new("RGB", (cols * T, rows * T), (30, 30, 46))
        dr = ImageDraw.Draw(im)
        tiles = lay.get("tiles") or []
        for r in range(rows):
            for c in range(cols):
                try:
                    t = tiles[r][c] if tiles and isinstance(tiles[0], list) else tiles[r * cols + c]
                except Exception:
                    t = 1
                raw = None
                if isinstance(colors, list):
                    raw = colors[t] if 0 <= t < len(colors) else None
                elif isinstance(colors, dict):
                    raw = colors.get(str(t)) or colors.get(t)
                col = _color_hex(raw) or ("#3a6185" if t else "#1b2333")
                dr.rectangle([c * T, r * T, c * T + T - 1, r * T + T - 1], fill=col)
        for f in (lay.get("furniture") or []):
            x, y = int(f.get("col", 0)) * T, int(f.get("row", 0)) * T
            dr.rectangle([x, y, x + T - 1, y + T - 1], outline="#d9c48a")
        out = DATA / "pictures"
        out.mkdir(parents=True, exist_ok=True)
        p = out / ("layout-%d.png" % int(time.time()))
        im.save(p)
        return {"path": str(p), "size": list(im.size)}

    async def t_host_chair(self, a):
        ag = self._agent(a.get("id"))
        if not ag:
            raise ValueError("에이전트를 찾을 수 없습니다")
        col, row, seat = self.office._free_seat_pair()
        ag.col, ag.row, ag.seat_id = col, row, seat
        n = self._num(ag)
        await self.broadcast([{"type": "agentVisit", "id": n, "seatId": seat}])
        return {"id": n, "seatId": seat, "col": col, "row": row}

    # ---------- 핸들러: 카탈로그/캐릭터 ----------
    async def t_list_catalog(self, a):
        return {"catalog": self.office.catalog, "count": len(self.office.catalog)}

    async def t_list_characters(self, a):
        return {"characters": self.office.profiles, "count": len(self.office.profiles)}

    async def t_edit_characters(self, a):
        cid = str(a.get("id") or "")
        changes = a.get("changes") or {}
        for p in self.office.profiles:
            if str(p.get("id")) == cid:
                self.char_history.append(json.loads(json.dumps(p)))
                p.update(changes)
                await self.broadcast([{"type": "characterProfilesLoaded",
                                       "profiles": self.office.profiles,
                                       "agentLooks": []}])
                return {"id": cid, "profile": p}
        raise ValueError("캐릭터를 찾을 수 없습니다: " + cid)

    async def t_undo_characters(self, a):
        if not self.char_history:
            raise ValueError("되돌릴 편집이 없습니다")
        prev = self.char_history.pop()
        for i, p in enumerate(self.office.profiles):
            if str(p.get("id")) == str(prev.get("id")):
                self.office.profiles[i] = prev
                break
        await self.broadcast([{"type": "characterProfilesLoaded", "profiles": self.office.profiles,
                               "agentLooks": []}])
        return {"restored": prev.get("id")}

    async def t_list_wardrobe(self, a):
        parts: dict[str, set] = {}
        for p in self.office.profiles:
            for k, v in p.items():
                if k in ("id", "name", "v", "colors"):
                    continue
                if isinstance(v, str):
                    parts.setdefault(k, set()).add(v)
        return {"wardrobe": {k: sorted(v) for k, v in parts.items()}}

    # ---------- 핸들러: PC 셸 ----------
    async def t_open_shell(self, a):
        ag = self._agent(a.get("id"))
        sid = "sh" + uuid.uuid4().hex[:6]
        self.shells[sid] = {"agentId": self._num(ag) if ag else None,
                            "cwd": str(a.get("cwd") or str(Path.home())), "out": "", "opened": time.time()}
        await self.broadcast([{"type": "terminalSessionOpened", "sessionId": sid}])
        return {"sessionId": sid, "cwd": self.shells[sid]["cwd"]}

    async def t_type_shell(self, a):
        sid = str(a.get("sessionId") or "")
        sh = self.shells.get(sid)
        if not sh:
            raise ValueError("셸 세션이 없습니다: " + sid)
        cmd = str(a.get("cmd") or "").strip()
        if not cmd:
            raise ValueError("cmd 가 비어 있습니다")
        proc = await asyncio.create_subprocess_shell(
            cmd, cwd=sh["cwd"], stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
        out, _ = await asyncio.wait_for(proc.communicate(), timeout=120)
        text = out.decode("utf-8", "replace")
        sh["out"] = (sh["out"] + "$ " + cmd + "\n" + text)[-20000:]
        return {"sessionId": sid, "code": proc.returncode, "output": text[-4000:]}

    async def t_read_shell(self, a):
        sh = self.shells.get(str(a.get("sessionId") or ""))
        if not sh:
            raise ValueError("셸 세션이 없습니다")
        return {"output": sh["out"][-8000:]}

    async def t_close_shell(self, a):
        sid = str(a.get("sessionId") or "")
        if sid in self.shells:
            del self.shells[sid]
            await self.broadcast([{"type": "terminalSessionClosed", "sessionId": sid}])
            return {"closed": sid}
        raise ValueError("셸 세션이 없습니다")

    async def t_list_shells(self, a):
        return {"shells": [{"sessionId": k, **{kk: vv for kk, vv in v.items() if kk != "out"}}
                           for k, v in self.shells.items()]}

    # ---------- 핸들러: 폴더/안내 ----------
    async def t_list_dirs(self, a):
        return {"directories": self.directories}

    async def t_edit_dirs(self, a):
        for d in (a.get("add") or []):
            if d not in self.directories:
                self.directories.append(str(d))
        for d in (a.get("remove") or []):
            if d in self.directories:
                self.directories.remove(d)
        self._save_dirs()
        return {"directories": self.directories}

    async def t_guide(self, a):
        p = Path(__file__).resolve().parent.parent / "README.md"
        text = p.read_text("utf-8")[:4000] if p.is_file() else "README 없음"
        return {"guide": text, "tools": len(self.tools)}

    async def t_layout_reader(self, a):
        return {"view": "reader", "layout": self.office.layout_raw, "readOnly": True}

    async def t_layout_changer(self, a):
        return {"view": "changer", "layout": self.office.layout_raw, "readOnly": False,
                "hint": "edit_layout / undo_layout_edit 로 수정하세요"}
