"""core/runtime — 원본 server/ 의 에이전트 실행기(Claude Code 터미널·JSONL 트랜스크립트)의 파이썬 대응.

원본은 Claude Code 터미널을 붙여 ~/.claude/projects/*.jsonl 을 감시한다.
여기서는 파이썬이 직접 작업을 실행하고, 같은 역할의 트랜스크립트(JSONL)를 남기며,
끊겼다 다시 켜져도 미완료 작업을 자동으로 이어서 실행한다(autoResume 대응).
"""
from __future__ import annotations

import asyncio
import json
import time
import uuid
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any, Awaitable, Callable

import os as _os

DATA = Path(_os.environ.get("PAO_DATA") or (Path(__file__).resolve().parent.parent / "data"))
DATA.mkdir(parents=True, exist_ok=True)
TASKS_FILE = DATA / "tasks.json"
TRANSCRIPTS = DATA / "transcripts"


@dataclass
class Task:
    id: str
    agent_id: int
    title: str
    cmd: str
    status: str = "pending"      # pending | running | done | failed | cancelled
    created_at: float = field(default_factory=time.time)
    started_at: float | None = None
    finished_at: float | None = None
    code: int | None = None
    output: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class Runtime:
    """작업 실행기. 브로드캐스트 콜백으로 UI 에 상태/도구 이벤트를 보낸다."""

    def __init__(self, office, broadcast: Callable[[list], Awaitable[None]]) -> None:
        self.office = office
        self.broadcast = broadcast
        self.tasks: dict[str, Task] = {}
        self.procs: dict[str, asyncio.subprocess.Process] = {}
        self.load()

    # ---------- 저장/복원 ----------
    def load(self) -> None:
        try:
            raw = json.loads(TASKS_FILE.read_text("utf-8"))
            for d in raw:
                t = Task(**d)
                self.tasks[t.id] = t
        except Exception:
            self.tasks = {}

    def save(self) -> None:
        try:
            DATA.mkdir(parents=True, exist_ok=True)
            TASKS_FILE.write_text(json.dumps([t.to_dict() for t in self.tasks.values()], ensure_ascii=False), "utf-8")
        except Exception:
            pass

    def transcript_path(self, agent_id: int) -> Path:
        TRANSCRIPTS.mkdir(parents=True, exist_ok=True)
        return TRANSCRIPTS / ("agent-%d.jsonl" % agent_id)

    def log_line(self, agent_id: int, kind: str, text: str) -> None:
        try:
            with self.transcript_path(agent_id).open("a", encoding="utf-8") as f:
                f.write(json.dumps({"ts": time.time(), "type": kind, "text": text}, ensure_ascii=False) + "\n")
        except Exception:
            pass

    # ---------- 실행 ----------
    def create(self, agent_id: int, title: str, cmd: str) -> Task:
        t = Task(id="t" + uuid.uuid4().hex[:8], agent_id=int(agent_id), title=title or cmd[:40], cmd=cmd)
        self.tasks[t.id] = t
        self.save()
        return t

    async def start(self, task: Task) -> None:
        if task.status == "running":
            return
        task.status = "running"
        task.started_at = time.time()
        self.save()
        self.log_line(task.agent_id, "task_start", task.title)
        await self.broadcast([
            {"type": "agentStatus", "id": task.agent_id, "status": "active"},
            {"type": "agentToolStart", "agentId": task.agent_id, "tool": task.cmd[:80]},
            {"type": "agentMessageShow", "id": task.agent_id, "text": "작업 시작: " + task.title},
        ])
        try:
            proc = await asyncio.create_subprocess_shell(
                task.cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
                cwd=str(Path.home()))
            self.procs[task.id] = proc
            chunks = []
            assert proc.stdout is not None
            while True:
                line = await proc.stdout.readline()
                if not line:
                    break
                text = line.decode("utf-8", "replace")
                chunks.append(text)
                self.log_line(task.agent_id, "stdout", text.rstrip())
                if len(chunks) % 20 == 0:
                    await self.broadcast([{"type": "agentMessageShow", "id": task.agent_id,
                                           "text": "".join(chunks[-3:])[-300:]}])
            code = await proc.wait()
            task.code = code
            task.output = "".join(chunks)[-8000:]
            task.status = "done" if code == 0 else "failed"
        except Exception as e:
            task.status = "failed"
            task.output = str(e)
            task.code = -1
        finally:
            task.finished_at = time.time()
            self.procs.pop(task.id, None)
            self.log_line(task.agent_id, "task_end", task.status)
            self.save()
            await self.broadcast([
                {"type": "agentToolDone", "agentId": task.agent_id, "tool": task.cmd[:80], "ok": task.status == "done"},
                {"type": "agentStatus", "id": task.agent_id, "status": "waiting", "awaitingInput": False},
                {"type": "agentMessageShow", "id": task.agent_id,
                 "text": ("완료: " if task.status == "done" else "실패: ") + task.title + " (exit %s)" % task.code},
            ])

    def cancel(self, task_id: str) -> bool:
        proc = self.procs.get(task_id)
        if not proc:
            return False
        try:
            proc.kill()
        except Exception:
            return False
        t = self.tasks.get(task_id)
        if t:
            t.status = "cancelled"
            self.save()
        return True

    async def resume(self) -> int:
        """서버가 다시 켜졌을 때 미완료 작업을 이어서 실행한다 (원본 autoResume 대응)."""
        pending = [t for t in self.tasks.values() if t.status in ("pending", "running")]
        for t in pending:
            t.status = "pending"
            asyncio.create_task(self.start(t))
        return len(pending)

    def summary(self) -> list:
        return [t.to_dict() for t in sorted(self.tasks.values(), key=lambda x: x.created_at)]
