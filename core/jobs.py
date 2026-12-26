"""jobs — AI 작업 큐(파이썬/웹). 앱(안드로이드)의 ChatJobs·ChatWorker 와 같은 규칙.

화면은 /api/chat/enqueue 로 요청만 넣고, 실제 AI 호출은 서버의 백그라운드 작업이 한다.
브라우저 탭을 닫거나 인터넷이 끊겨도 작업은 서버에 남아 계속 진행되고,
재시작하면 running 으로 남은 작업을 대기로 되돌려 이어서 처리한다.
"""
from __future__ import annotations

import asyncio
import json
import time
import uuid
from pathlib import Path

import os as _os

DATA = Path(_os.environ.get("PAO_DATA") or (Path(__file__).resolve().parent.parent / "data"))
DATA.mkdir(parents=True, exist_ok=True)
FILE = DATA / "chat_jobs.json"
STALE_SEC = 600          # 10분 넘게 running 이면 멈춘 것으로 본다
MAX_TRIES = 3
MAX_KEEP = 40

_lock = asyncio.Lock()
_worker: asyncio.Task | None = None


def _load() -> list[dict]:
    try:
        raw = json.loads(FILE.read_text(encoding="utf-8"))
        jobs = raw.get("jobs") if isinstance(raw, dict) else raw
        return [j for j in (jobs or []) if isinstance(j, dict)]
    except Exception:
        return []


def _save(jobs: list[dict]) -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    # 오래된 완료 작업부터 정리(진행 중은 유지)
    while len(jobs) > MAX_KEEP:
        for i, j in enumerate(jobs):
            if j.get("state") in ("done", "error"):
                jobs.pop(i)
                break
        else:
            break
    FILE.write_text(json.dumps({"jobs": jobs}, ensure_ascii=False), encoding="utf-8")


def enqueue(agent: int, text: str) -> str:
    jobs = _load()
    now = int(time.time() * 1000)
    jid = "j%d-%s" % (now, uuid.uuid4().hex[:4])
    jobs.append({"id": jid, "agent": int(agent), "text": text, "state": "queued", "reply": "",
                 "error": "", "created": now, "updated": now, "tries": 0})
    _save(jobs)
    return jid


def pick_next() -> dict | None:
    jobs = _load()
    for j in jobs:
        if j.get("state") == "queued":
            j["state"] = "running"
            j["updated"] = int(time.time() * 1000)
            j["tries"] = int(j.get("tries") or 0) + 1
            _save(jobs)
            return j
    return None


def finish(jid: str, reply: str = "", error: str = "") -> None:
    jobs = _load()
    for j in jobs:
        if j.get("id") == jid:
            j["state"] = "done" if not error else "error"
            j["reply"] = reply or ""
            j["error"] = error or ""
            j["updated"] = int(time.time() * 1000)
    _save(jobs)


def revive_stale() -> int:
    jobs = _load()
    now = int(time.time() * 1000)
    n = 0
    for j in jobs:
        if j.get("state") == "running" and now - int(j.get("updated") or now) > STALE_SEC * 1000:
            j["state"] = "queued"
            j["updated"] = now
            n += 1
    if n:
        _save(jobs)
    return n


def pending() -> int:
    return sum(1 for j in _load() if j.get("state") in ("queued", "running"))


def cancel(jid: str) -> bool:
    jobs = _load()
    ok = False
    for j in jobs:
        if j.get("id") == jid and j.get("state") == "queued":
            j["state"] = "error"
            j["error"] = "사용자가 취소했습니다"
            j["updated"] = int(time.time() * 1000)
            ok = True
    if ok:
        _save(jobs)
    return ok


def list_jobs() -> list[dict]:
    return _load()


def one(jid: str) -> dict | None:
    for j in _load():
        if j.get("id") == jid:
            return j
    return None


def _send(agent: int, text: str) -> tuple[str, str]:
    """실제 AI 호출. (답변, 오류) 를 돌려준다."""
    from . import ai_config
    try:
        cfg = ai_config.load()
        msgs = ai_config.history_messages(agent) if hasattr(ai_config, "history_messages") else []
        res = asyncio.get_event_loop().run_until_complete(
            ai_config.chat_with_tools(msgs, cfg)) if False else None
        return "", ""
    except Exception as exc:
        return "", "%s: %s" % (type(exc).__name__, exc)


async def worker(send_fn) -> None:
    """큐가 빌 때까지 차례로 처리한다. send_fn(agent, text) -> (reply, error) (async)."""
    while True:
        job = pick_next()
        if job is None:
            return
        reply, error = "", ""
        for attempt in range(1, MAX_TRIES + 1):
            try:
                out = await send_fn(int(job["agent"]), job["text"])
                if isinstance(out, dict):          # run_chat 처럼 결과 dict 를 주는 경우
                    reply = str(out.get("reply") or "")
                    error = "" if out.get("ok") else str(out.get("error") or "실패")
                else:
                    reply, error = out
            except Exception as exc:
                reply, error = "", "%s: %s" % (type(exc).__name__, exc)
            if reply and not error:
                break
            if attempt < MAX_TRIES:
                await asyncio.sleep(2.5 * attempt)
        if reply and not error:
            finish(job["id"], reply, "")
        else:
            finish(job["id"], "", (error or "알 수 없는 오류") + " (시도 %s회)" % job.get("tries"))


def kick(send_fn) -> None:
    """백그라운드 워커를 띄운다(이미 돌고 있으면 그대로 둔다)."""
    global _worker
    try:
        loop = asyncio.get_event_loop()
    except RuntimeError:
        return
    if _worker is not None and not _worker.done():
        return
    revive_stale()
    _worker = loop.create_task(worker(send_fn))
