#!/usr/bin/env python3
"""pixel-agents (Python rewrite) — 원본 server/ 의 전송 계층.

원본은 Node + WebSocket 으로 webview 와 통신한다. 여기서는 aiohttp WebSocket 으로
같은 메시지 이름(existingAgents, layoutLoaded, agentStatus …)을 주고받는다.

실행: python3 server.py --port 8760
"""
from __future__ import annotations

import argparse
import asyncio
import io
import json
import time
import pathlib

from aiohttp import WSMsgType, web

# exe(PyInstaller)로 묶였을 때: 코드·웹은 임시 번들에서, 데이터는 사용자 폴더에 쓴다
import os as _os
import sys as _sys

FROZEN = bool(getattr(_sys, "frozen", False))
# Windows 콘솔에서 한글 로그가 서버를 죽이지 않게 UTF-8 로 맞춘다
try:
    _sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
    _sys.stderr.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
except Exception:
    pass
_BUNDLE = pathlib.Path(getattr(_sys, "_MEIPASS", pathlib.Path(__file__).resolve().parent))
if FROZEN:
    _home = pathlib.Path(_os.environ.get("LOCALAPPDATA") or pathlib.Path.home()) / "PixelAgentOffice"
    (_home / "data").mkdir(parents=True, exist_ok=True)
    _os.environ.setdefault("PAO_ROOT", str(_home))
    _os.environ.setdefault("PAO_DATA", str(_home / "data"))
_os.environ.setdefault("PAO_BUNDLE", str(_BUNDLE))

# 실행 위치와 무관하게 core/ 모듈(ai_config, prompts …)을 찾을 수 있게 한다
import sys as _sys
_HERE = pathlib.Path(__file__).resolve().parent
for _p in (str(_HERE), str(_HERE / "core")):
    if _p not in _sys.path:
        _sys.path.insert(0, _p)

from core.office import Office
from core.runtime import Runtime
from core.mcp_tools import McpTools
from core import deliverables
from core import ui_settings
import ai_config, prompts, tools_extra, external_assets, assets

ROOT = pathlib.Path(_os.environ.get("PAO_ROOT") or pathlib.Path(__file__).parent)
WEB = (_BUNDLE / "web") if FROZEN else (ROOT / "web")
DATA = pathlib.Path(_os.environ.get("PAO_DATA") or (ROOT / "data"))
DATA.mkdir(parents=True, exist_ok=True)
def _seed_defaults() -> None:
    """번들에 들어 있는 기본 데이터를 사용자 폴더로 복사한다(없을 때만)."""
    src_dir = _BUNDLE / "data"
    for seed in ("layout.json", "character_profiles.json"):
        dst = DATA / seed
        if dst.exists():
            continue
        for src in (src_dir / seed, _BUNDLE / "web" / "assets" / ("default-" + seed)):
            try:
                if src.is_file():
                    dst.write_bytes(src.read_bytes())
                    break
            except Exception:
                pass
    # 테마 레이아웃(레이아웃 탭 목록)도 번들에서 한 번 복사한다
    src_lays = src_dir / "layouts"
    if src_lays.is_dir():
        dst_lays = DATA / "layouts"
        dst_lays.mkdir(parents=True, exist_ok=True)
        for f in sorted(src_lays.glob("*.json")):
            target = dst_lays / f.name
            if target.exists():
                continue
            try:
                target.write_bytes(f.read_bytes())
            except Exception:
                pass


if FROZEN:
    _seed_defaults()
AGENTS_PATH = DATA / "agents.json"
PROJECTS_DIR = DATA / "projects"
STATE_FILE = DATA / "layout.json"

OFFICE = Office()
if STATE_FILE.exists():
    try:
        from core.layout import Layout
        OFFICE.layout = Layout.from_dict(json.loads(STATE_FILE.read_text("utf-8")))
    except Exception:
        pass

CLIENTS: set[web.WebSocketResponse] = set()
RUNTIME = None
MCP = None


def seed() -> None:
    if OFFICE.agents:
        return
    for name, role in [("정우", "팀장"), ("민준", "백엔드 엔지니어"), ("서연", "프론트엔드 엔지니어"),
                       ("지호", "QA 엔지니어"), ("유나", "디자이너")]:
        OFFICE.add_agent(name, role)


def save_state() -> None:
    try:
        STATE_FILE.write_text(json.dumps(OFFICE.layout.to_dict(), ensure_ascii=False), "utf-8")
    except Exception:
        pass




SEED_AGENTS = [("김하늘", "개발"), ("이서준", "디자인"), ("박지우", "QA"), ("최민호", "기획"), ("정유나", "마케팅")]


def save_agents() -> None:
    """직원 명단을 data/agents.json 에 남긴다(재시작해도 유지)."""
    try:
        DATA.mkdir(parents=True, exist_ok=True)
        rows = [{"id": a.id, "name": a.profile.name, "role": a.profile.role,
                 "palette": a.profile.look.palette, "repeat": a.profile.look.repeat,
                 "seatId": a.seat_id, "col": a.col, "row": a.row}
                for a in OFFICE.agents.values()]
        AGENTS_PATH.write_text(json.dumps(rows, ensure_ascii=False, indent=2), "utf-8")
    except Exception:
        pass


def restore_agents(seed: bool = True) -> int:
    """저장된 직원 명단으로 되살린다(중복 방지를 위해 먼저 비운다)."""
    rows = []
    try:
        if AGENTS_PATH.is_file():
            rows = json.loads(AGENTS_PATH.read_text("utf-8"))
    except Exception:
        rows = []
    if rows:
        OFFICE.agents.clear()
        for r in rows:
            try:
                a = OFFICE.add_agent(str(r.get("name") or "직원"), r.get("role"),
                                     {"palette": int(r.get("palette") or 0),
                                      "repeat": int(r.get("repeat") or 0)})
                if r.get("seatId"):
                    a.seat_id = r["seatId"]
            except Exception:
                continue
    if not OFFICE.agents and seed:
        for name, role in SEED_AGENTS:
            OFFICE.add_agent(name, role)
    if OFFICE.agents:
        save_agents()
    return len(OFFICE.agents)




def layout_payload(office) -> dict:
    """UI 로 보내는 레이아웃(좌석·영역·카펫 포함). 적용 직후에도 원본과 같은 모양이 되게 한다.

    OFFICE.layout.to_dict() 만 보내면 areas 가 비고 seats 가 없어서, 레이아웃을 바꾼 순간
    캐릭터가 좌석을 잃고 한곳에 몰려 '사무실이 눌린' 것처럼 보였다.
    """
    raw = dict(office.layout_raw or {})
    try:
        d = office.layout.to_dict()
    except Exception:
        d = {}
    for k, v in d.items():
        if k in ("areas", "seats") and not v:
            continue                      # 빈 값이면 raw 의 값을 살린다
        raw[k] = v
    raw["seats"] = list(office.seats or [])
    raw.setdefault("carpets", [])
    raw.setdefault("areas", [])
    return raw


def agent_label_facts(ids, agents) -> list:
    """이름표용 메시지: 컨텍스트 사용량 게이지 + 작업 폴더·브랜치(원본 프로토콜)."""
    out = []
    try:
        max_tokens = int((ai_config.load() or {}).get("max_context_tokens") or 8192)
    except Exception:
        max_tokens = 8192
    for n, a in zip(ids, agents):
        try:
            used = int(getattr(a, "context_tokens", 0) or 0)
        except Exception:
            used = 0
        if used <= 0:
            try:
                _lite = ai_config.prompt_mode(ai_config.load()) == "lite"
            except Exception:
                _lite = False
            _sys = (prompts.build_system_lite(a.profile.name, a.profile.role, n) if _lite
                    else prompts.build_system(a.profile.name, a.profile.role, n))
            used = len(_sys) // 2
        used = max(0, min(used, max_tokens))
        out.append({"type": "agentContextUsage", "id": n,
                    "contextTokens": used, "maxContextTokens": max_tokens})
        folder = getattr(a, "project_dir", None) or "project"
        branch = getattr(a, "branch", None) or "main"
        out.append({"type": "agentWorktreeChanged", "id": n,
                    "worktree": {"name": folder, "branch": branch}})
    return out

def conversations_payload() -> list:
    """원본 왼쪽 사이드바(대화 목록)를 우리 직원·대화 기록으로 채운다.

    원본은 Claude Code 세션 목록을 받지만, 우리 앱에는 직원별 대화가 있으므로
    그 대화를 세션처럼 보여 준다(제목=마지막 사용자 메시지, 시각=파일 수정 시각).
    """
    chats = DATA / "chat"
    out = []
    for n, a in enumerate(OFFICE.agents.values(), 1):
        f = chats / ("agent-%d.jsonl" % n)
        if not f.is_file():
            continue
        try:
            mtime = int(f.stat().st_mtime * 1000)
        except Exception:
            mtime = 0
        title = ""
        try:
            lines = f.read_text("utf-8").splitlines()[-40:]
            for line in reversed(lines):
                j = json.loads(line)
                if j.get("role") == "user" and str(j.get("text") or "").strip():
                    title = str(j["text"]).strip().splitlines()[0][:60]
                    break
            if not title:
                for line in reversed(lines):
                    j = json.loads(line)
                    if str(j.get("text") or "").strip():
                        title = str(j["text"]).strip().splitlines()[0][:60]
                        break
        except Exception:
            pass
        look = getattr(a.profile, "look", None)
        out.append({
            "sessionId": "agent-%d" % n,
            "title": title or ("%s · %s" % (a.profile.name, a.profile.role or "직원")),
            "updatedAt": mtime,
            "palette": getattr(look, "palette", (n - 1) % 7) if look else (n - 1) % 7,
            "repeat": getattr(look, "repeat", 0) if look else 0,
            "agentId": n,
        })
    out.sort(key=lambda c: c.get("updatedAt") or 0, reverse=True)
    return [{"name": "프로젝트", "path": str(PROJECTS_DIR), "conversations": out}]

def directories_payload() -> list:
    PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
    return [{"name": "프로젝트", "path": str(PROJECTS_DIR), "source": "manual", "isRepo": False},
            {"name": "작업 공간", "path": str(DATA), "source": "manual", "isRepo": False}]


async def broadcast(messages) -> None:
    for m in messages:
        data = json.dumps(m, ensure_ascii=False)
        for ws in list(CLIENTS):
            if not ws.closed:
                await ws.send_str(data)


LOG_TYPES = True


def server_token() -> str:
    """이 오피스의 토큰(?token=). 브라우저판 가져오기·에셋 목록이 이걸 요구한다."""
    import secrets
    path = ROOT / "data" / "server_token.txt"
    try:
        if path.is_file():
            tok = path.read_text("utf-8").strip()
            if tok:
                return tok
    except Exception:
        pass
    tok = secrets.token_urlsafe(24)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(tok, "utf-8")
    except Exception:
        pass
    return tok


def profiles_with_agent_names(office):
    """캐릭터 프로필의 이름을 우리 직원 이름으로 바꾼다.

    원본 UI는 머리 위 이름표를 profile.name(팔레트 번호로 찾음)으로 그리기 때문에
    그대로 두면 Byte/Pip 같은 원본 이름이 뜬다. 팔레트가 같은 직원의 이름을 넣고,
    직원이 6명보다 많으면 프로필을 복제해 이름을 붙인다.
    """
    import copy as _copy
    base = _copy.deepcopy(office.profiles or [])
    if not base:
        return []
    agents = list(office.agents.values())
    by_palette = {}
    for a in agents:
        by_palette.setdefault(int(a.profile.look.palette or 0), a.profile.name)
    # 직원 수만큼 프로필 확보
    i = 0
    while len(base) < len(agents):
        extra = _copy.deepcopy(base[i % len(base)])
        extra["id"] = "char-%d" % len(base)
        base.append(extra)
        i += 1
    for idx, prof in enumerate(base):
        name = by_palette.get(idx % 6)
        if name is None and idx < len(agents):
            name = agents[idx].profile.name
        if name:
            prof["name"] = name
    return base


def snapshot_original(office):
    """원본 webview(React) 가 기대하는 정확한 모양으로 스냅샷을 만든다."""
    agents = list(office.agents.values())
    ids = list(range(1, len(agents) + 1))
    meta = {}
    for n, a in zip(ids, agents):
        lk = a.profile.look
        meta[str(n)] = {"palette": lk.palette, "repeat": lk.repeat, "seatId": a.seat_id}
    lay = layout_payload(office)
    # 사용자가 저장한 레이아웃·좌석이 있으면 그 값을 쓴다(재시작 후 유지)
    saved_lay = ui_settings.saved_layout()
    if isinstance(saved_lay, dict) and saved_lay.get("tiles"):
        lay = dict(saved_lay)
        lay.setdefault("seats", office.seats)
    saved_seats = ui_settings.saved_seats() or {}
    for n, a in zip(ids, agents):
        sv = saved_seats.get(str(n)) if isinstance(saved_seats, dict) else None
        if isinstance(sv, dict):
            if sv.get("palette") is not None:
                meta[str(n)]["palette"] = sv["palette"]
            if sv.get("repeat") is not None:
                meta[str(n)]["repeat"] = sv["repeat"]
            if sv.get("seatId"):
                meta[str(n)]["seatId"] = sv["seatId"]
    msgs = [
        # 원본 UI 의 + 카드는 이 메시지가 available=true 일 때만 눌린다.
        # 우리는 실제 셸 실행을 지원하므로 직원 추가를 열어 둔다.
        {"type": "terminalAvailability", "available": True},
        {"type": "directoriesLoaded", "directories": directories_payload()},
        {"type": "conversationsLoaded", "directories": conversations_payload()},
        {"type": "existingAgents", "agents": ids, "agentMeta": meta, "directoryNames": {},
         "externalAgents": {str(i): False for i in ids},
         "nicknames": {str(n): a.profile.name for n, a in zip(ids, agents)}},
        {"type": "layoutLoaded", "layout": lay},
        *agent_label_facts(ids, agents),
        {"type": "characterProfilesLoaded", "profiles": profiles_with_agent_names(office),
         "agentLooks": [{"id": int(n), "palette": m["palette"], "repeat": m["repeat"]} for n, m in meta.items()]},
        {"type": "areaMappingsLoaded", "mappings": {}},
        external_assets.loaded_message(),
    ]
    # 사이드바 설정값·카드 순서·영역 매핑 복원(저장된 것이 없으면 보내지 않는다)
    sl = ui_settings.settings_loaded()
    if sl:
        msgs.append(sl)
    msgs.extend(ui_settings.extra_loaded())
    saved_prof = ui_settings.saved_profiles()
    if isinstance(saved_prof, dict) and saved_prof.get("profiles"):
        for m in msgs:
            if m.get("type") == "characterProfilesLoaded":
                m["profiles"] = saved_prof["profiles"]
                if saved_prof.get("items") is not None:
                    m["items"] = saved_prof["items"]
    return msgs



_ASSET_CACHE = None



def _merge_external_furniture(catalog, sprites):
    """가져온 외부 에셋 팩의 가구를 카탈로그·스프라이트에 병합한다.

    같은 id(예: DESK_FRONT)면 번들 스프라이트를 덮어써서 테마 색 가구가 실제로 보이게 하고,
    새 id(테마 소품)면 카탈로그에 추가한다.
    """
    from core import asset_decode as ad
    root = getattr(external_assets, "ASSET_ROOT", None)
    if root is None or not root.is_dir():
        return catalog, sprites
    by_id = {c.get("id"): c for c in catalog}
    for manifest in sorted(root.rglob("manifest.json")):
        folder = manifest.parent
        pngs = sorted(folder.glob("*.png"))
        if not pngs:
            continue
        try:
            m = json.loads(manifest.read_text("utf-8"))
        except Exception:
            continue
        fid = str(m.get("id") or folder.name)
        png = pngs[0]
        try:
            data = ad.png_to_sprite_data(png, int(m.get("width") or 0) or None,
                                         int(m.get("height") or 0) or None)
        except Exception:
            continue
        sprites[fid] = data
        sprite_url = "/api/external-sprite/%s/%s.png" % (folder.parent.parent.name if folder.parent.parent.name else "pack", fid)
        entry = by_id.get(fid)
        if entry is None:
            entry = {
                "id": fid, "name": str(m.get("name") or fid), "label": str(m.get("name") or fid),
                "category": "misc", "file": png.name, "furniturePath": sprite_url,
                "width": int(m.get("width") or 16), "height": int(m.get("height") or 16),
                "footprintW": int(m.get("footprintW") or m.get("width") or 1),
                "footprintH": int(m.get("footprintH") or m.get("height") or 1),
                "isDesk": False, "canPlaceOnWalls": False, "canPlaceOnSurfaces": False,
                "backgroundTiles": 0, "groupId": fid,
            }
            catalog.append(entry); by_id[fid] = entry
        else:
            entry["file"] = png.name
            entry["furniturePath"] = sprite_url   # 원본 그림 대신 테마 그림을 그리게 한다
            if m.get("name"):
                entry["name"] = str(m.get("name"))
    return catalog, sprites

def asset_messages(office):
    """원본 assetMessages.ts 와 같은 순서/모양: 캐릭터 → 펫 → 타일 → 가구."""
    global _ASSET_CACHE
    if _ASSET_CACHE is None:
        from core import asset_decode as ad
        from pathlib import Path
        A = Path(WEB) / "assets"
        floors = ad.decode_floors(A)
        walls = ad.decode_walls(A)
        carpets = ad.decode_carpets(A)
        catalog = [dict(c) for c in office.catalog]
        sprites = ad.decode_furniture(A, catalog)
        catalog, sprites = _merge_external_furniture(catalog, sprites)
        pets, names = ad.decode_pets(A)
        _ASSET_CACHE = (floors, walls, carpets, catalog, sprites, pets, names)
        print("[assets] floors %d · walls %d · carpets %d · furniture %d · pets %d"
              % (len(floors), len(walls), len(carpets), len(sprites), len(pets)), flush=True)
    floors, walls, carpets, catalog, sprites, pets, names = _ASSET_CACHE
    return [
        {"type": "characterSpritesLoaded", "characters": []},
        {"type": "petSpritesLoaded", "pets": pets, "petNames": names},
        {"type": "floorTilesLoaded", "sprites": floors},
        {"type": "wallTilesLoaded", "sets": walls},
        {"type": "carpetTilesLoaded", "sets": carpets},
        {"type": "furnitureAssetsLoaded", "catalog": catalog, "sprites": sprites},
    ]








CHAT_DIR = DATA / "chat"


def chat_path(agent_id: int) -> Path:
    CHAT_DIR.mkdir(parents=True, exist_ok=True)
    return CHAT_DIR / ("agent-%d.jsonl" % int(agent_id))


def chat_append(agent_id: int, role: str, text: str) -> None:
    """대화 기록을 즉시 파일에 남긴다(앱을 꺼도 유지)."""
    try:
        with io.open(chat_path(agent_id), "a", encoding="utf-8") as f:
            f.write(json.dumps({"ts": time.time(), "role": role, "text": text}, ensure_ascii=False) + "\n")
    except Exception:
        pass


def chat_read(agent_id: int, limit: int = 200) -> list:
    p = chat_path(agent_id)
    if not p.is_file():
        return []
    out = []
    for line in p.read_text("utf-8").splitlines()[-limit:]:
        try:
            out.append(json.loads(line))
        except Exception:
            continue
    return out


async def autosave_loop(app: web.Application) -> None:
    """20초마다 직원·레이아웃·작업 상태를 디스크에 남긴다."""
    while True:
        await asyncio.sleep(20)
        try:
            save_agents()
            save_state()
            if RUNTIME:
                RUNTIME.save()
        except Exception:
            pass


async def start_autosave(app: web.Application) -> None:
    """자동 저장 루프를 백그라운드로 띄운다(스타트업을 붙잡지 않게)."""
    asyncio.create_task(autosave_loop(app))


async def on_shutdown(app: web.Application) -> None:
    try:
        save_agents()
        save_state()
        if RUNTIME:
            RUNTIME.save()
    except Exception:
        pass


async def api_agents(request: web.Request) -> web.Response:
    """직원 목록/추가/삭제."""
    if request.method == "GET":
        rows = [{"id": n, "key": a.id, "name": a.profile.name, "role": a.profile.role,
                 "status": a.status, "activity": a.activity, "seatId": a.seat_id,
                 "col": getattr(a, "col", None), "row": getattr(a, "row", None)}
                for n, a in enumerate(OFFICE.agents.values(), 1)]
        return web.json_response({"ok": True, "agents": rows, "count": len(rows)})
    if request.method == "POST":
        body = await request.json() if request.can_read_body else {}
        name = str(body.get("name") or "").strip() or ("직원%d" % (len(OFFICE.agents) + 1))
        ag = OFFICE.add_agent(name, body.get("role"))
        save_agents()
        num = list(OFFICE.agents).index(ag.id) + 1
        await broadcast([{"type": "agentCreated", "id": num, "palette": ag.profile.look.palette,
                          "repeat": ag.profile.look.repeat, "seatId": ag.seat_id, "nickname": ag.profile.name},
                         {"type": "terminalSessionOpened", "agentId": num}])
        return web.json_response({"ok": True, "id": num, "name": ag.profile.name,
                                  "role": ag.profile.role, "seatId": ag.seat_id})
    if request.method == "DELETE":
        try:
            body = await request.json()
        except Exception:
            body = {}
        idx = int(body.get("id") or 0)
        for n, a in enumerate(list(OFFICE.agents.values()), 1):
            if n == idx:
                OFFICE.close_agent(a.id)
                save_agents()
                await broadcast([{"type": "agentClosed", "id": idx}])
                return web.json_response({"ok": True, "closed": idx})
        return web.json_response({"ok": False, "error": "직원을 찾을 수 없습니다"}, status=404)
    return web.json_response({"ok": False, "error": "지원하지 않는 메서드"}, status=405)




async def api_prompts(request: web.Request) -> web.Response:
    """프롬프트 개인화 — 전체 공통 + 직원별 설정."""
    if request.method == "GET":
        data = prompts.load()
        return web.json_response({"ok": True, "global": data["global"], "agents": data["agents"],
                                  "base": prompts.BASE_RULES})
    body = await request.json()
    data = prompts.load()
    if "global" in body:
        data["global"] = str(body.get("global") or "")
    aid = body.get("agent_id")
    if aid is not None:
        key = str(int(aid))
        text = str(body.get("text") or "")
        if text.strip():
            data["agents"][key] = text
        else:
            data["agents"].pop(key, None)
    saved = prompts.save(data)
    return web.json_response({"ok": True, **saved})


def index_html_with_token() -> bytes:
    """index.html 의 <head> 뒤에 토큰을 심는다(스크립트보다 먼저 실행된다)."""
    text = (WEB / "index.html").read_text("utf-8")
    tag = "<script>history.replaceState(null,'','/index.html?token=%s')</script>" % server_token()
    i = text.find("<head>")
    return (text[:i + 6] + tag + text[i + 6:] if i >= 0 else tag + text).encode("utf-8")


async def index_with_token(request: web.Request) -> web.Response:
    """가져오기·설정은 토큰이 있어야 열린다. 페이지에 토큰을 심어 준다."""
    return web.Response(body=index_html_with_token(), content_type="text/html", charset="utf-8")


async def api_token(_: web.Request) -> web.Response:
    """이 오피스의 토큰. 페이지가 /index.html 로 열렸을 때 스스로 붙이러 온다."""
    return web.json_response({"token": server_token()})



async def api_layouts(request: web.Request) -> web.Response:
    """저장된 레이아웃 목록: 기본 + 가져온 것들(data/layouts/*.json)."""
    out = [{"name": "기본 사무실", "file": "", "builtin": True}]
    d = DATA / "layouts"
    if d.is_dir():
        for f in sorted(d.glob("*.json")):
            info = {"name": f.stem, "file": f.name, "builtin": False}
            try:
                j = json.loads(f.read_text("utf-8"))
                lay = j.get("layout") if isinstance(j.get("layout"), dict) else j
                info["cols"] = lay.get("cols")
                info["rows"] = lay.get("rows")
                info["furniture"] = len(lay.get("furniture") or [])
                info["areas"] = [a.get("label") for a in (lay.get("areas") or []) if isinstance(a, dict)]
            except Exception as exc:
                info["error"] = str(exc)
            out.append(info)
    # 지금 적용된 레이아웃의 이름을 알려준다
    cur = ""
    try:
        cur = str(getattr(OFFICE, "layout_name", "") or "")
    except Exception:
        pass
    return web.json_response({"ok": True, "layouts": out, "current": cur})


async def api_layout_apply(request: web.Request) -> web.Response:
    """선택한 레이아웃을 실제로 오피스에 적용한다."""
    body = await request.json() if request.can_read_body else {}
    name = str(body.get("name") or body.get("file") or "").strip()
    d = DATA / "layouts"
    if not name or name in ("기본 사무실", "default"):
        lay = json.loads((WEB / "assets" / "default-layout-1.json").read_text("utf-8"))
        label = "기본 사무실"
    else:
        f = d / (name if name.endswith(".json") else name + ".json")
        if not f.is_file():
            return web.json_response({"ok": False, "error": "레이아웃을 찾을 수 없습니다: " + name}, status=404)
        j = json.loads(f.read_text("utf-8"))
        lay = j.get("layout") if isinstance(j.get("layout"), dict) else j
        label = f.stem
    from core.layout import Layout as _Layout
    OFFICE.layout = _Layout.from_dict(lay)
    OFFICE.layout_raw = lay
    try:
        OFFICE.seats = assets.derive_seats(lay)
    except Exception:
        pass
    try:
        OFFICE.layout_name = label
    except Exception:
        pass
    (DATA / "layout.json").write_text(json.dumps(lay, ensure_ascii=False), "utf-8")
    await broadcast([{"type": "layoutLoaded", "layout": layout_payload(OFFICE), "changed": "select"}])
    print("[레이아웃] '%s' 적용 (바닥 %d칸, 가구 %d개)" % (label, len(lay.get("tiles") or []), len(lay.get("furniture") or [])))
    return web.json_response({"ok": True, "applied": label, "tiles": len(lay.get("tiles") or []),
                              "furniture": len(lay.get("furniture") or []),
                              "areas": [a.get("label") for a in (lay.get("areas") or []) if isinstance(a, dict)]})

async def api_external_import(request: web.Request) -> web.Response:
    """외부 에셋 가져오기(파일 탐색기·폴더 선택·드래그).

    원본 계약과 같은 본문 형식: 첫 줄 JSON 목록 + 파일 바이트들.
    """
    tok = request.query.get("token") or ""
    if tok != server_token():
        return web.json_response({"error": "이 페이지에서는 허용되지 않습니다"}, status=401)
    replace = request.query.get("replace") in ("1", "true", "yes")
    raw = await request.read()
    status, payload = external_assets.import_body(raw, replace=replace)
    if status == 200:
        # layout.json 같은 레이아웃 JSON 이면 오피스에 바로 적용한다
        lay = payload.get("layout")
        if isinstance(lay, dict):
            try:
                from core.layout import Layout as _Layout
                OFFICE.layout = _Layout.from_dict(lay)
                # 원본 레이아웃 원문(layout_raw)도 같이 바꿔야 get_layout·picture_layout 이 같은 것을 본다
                OFFICE.layout_raw = lay
                try:
                    OFFICE.seats = assets.derive_seats(lay)
                except Exception:
                    pass
                (DATA / "layout.json").write_text(json.dumps(lay, ensure_ascii=False), "utf-8")
                try:
                    OFFICE.layout_name = str(payload.get("layoutFile") or payload.get("name") or "가져온 레이아웃")
                except Exception:
                    pass
                await broadcast([{"type": "layoutLoaded", "layout": layout_payload(OFFICE), "changed": "import"}])
                print("[레이아웃] %s 적용 (바닥 %d칸, 가구 %d개)" % (payload.get("layoutFile"),
                      len(getattr(OFFICE.layout, "tiles", []) or []), len(getattr(OFFICE.layout, "furniture", []) or [])))
            except Exception as exc:
                print("[레이아웃] 적용 실패: %s: %s" % (type(exc).__name__, exc))
        global _ASSET_CACHE
        _ASSET_CACHE = None
        await broadcast(asset_messages(OFFICE))
        await broadcast([external_assets.loaded_message()])
        print("[외부 에셋] %s 가져옴 (%s)" % (payload.get("name"),
              payload.get("asset", {}).get("counts")))
    return web.json_response(payload, status=status)


async def api_tools(request: web.Request) -> web.Response:
    """실제 실행 도구 54종 목록."""
    if request.method == "GET":
        from core import devtools
        cat = tools_extra.catalog() + devtools.catalog()
        return web.json_response({"ok": True, "count": len(cat), "tools": cat})
    body = await request.json()
    name = str(body.get("name") or body.get("tool") or "")
    args = body.get("args") or {}
    if not args:
        # 앱(Java)처럼 평면 키로 보내는 경우도 받아 준다: {"name":"write_file","path":...,"content":...}
        args = {k: v for k, v in body.items() if k not in ("name", "tool", "cwd", "args")}
    if not name:
        return web.json_response({"ok": False, "error": "도구 이름이 없습니다"}, status=400)
    from core import devtools
    if name in devtools.NAMES:
        out = devtools.run(name, args or {})
        ok = not any(out.startswith(x) for x in ("실행 실패", "실행하지 못", "저장하지 못", "읽지 못",
                                                 "삭제하지 않", "만들지 못", "설치하지 않", "알 수 없는"))
        return web.json_response({"ok": ok, "tool": name, "output": out})
    res = await tools_extra.run_tool(name, args, body.get("cwd"))
    return web.json_response(res)


def clean_reply(text: str) -> str:
    """모델 원문 JSON(choices/tool_calls)이 답으로 새어 나오지 않게 한다."""
    t = (text or "").strip()
    if not t:
        return ""
    looks = ('"choices"' in t and t.startswith("{")) or '"tool_calls"' in t or '"finish_reason"' in t
    if not looks:
        return text
    try:
        j = json.loads(t)
        ch = j.get("choices") or []
        if ch:
            c = (ch[0].get("message") or {}).get("content") or ""
            if c and '"tool_calls"' not in c:
                return c
        if j.get("reply"):
            return str(j["reply"])
    except Exception:
        pass
    return "도구 실행 결과를 정리하지 못했어요. 다시 한 번 말씀해 주세요."


async def api_agent_chat(request: web.Request) -> web.Response:
    """직원과의 대화 — 기록은 data/chat/agent-N.jsonl 에 즉시 저장."""
    aid = int(request.match_info.get("aid", "1"))
    agents = list(OFFICE.agents.values())
    if not (1 <= aid <= len(agents)):
        return web.json_response({"ok": False, "error": "직원을 찾을 수 없습니다"}, status=404)
    ag = agents[aid - 1]
    if request.method == "GET":
        return web.json_response({"ok": True, "agent": ag.profile.name, "messages": chat_read(aid)})
    if request.method == "DELETE":
        # 대화 초기화: 이 직원의 기록 파일만 지운다
        try:
            cp = chat_path(aid)
            if cp.is_file():
                cp.unlink()
        except Exception as exc:
            return web.json_response({"ok": False, "error": "%s: %s" % (type(exc).__name__, exc)}, status=500)
        return web.json_response({"ok": True, "cleared": aid, "agent": ag.profile.name})
    body = await request.json()
    text = str(body.get("text") or "").strip()
    if not text:
        return web.json_response({"ok": False, "error": "메시지가 비어 있습니다"}, status=400)
    out = await run_chat(aid, text)
    if out.get("ok"):
        return web.json_response(out)
    return web.json_response({"ok": False, "error": out.get("error"),
                              "status": out.get("status"), "url": out.get("url")})


ai_config.MCP_REF = MCP   # 원본 오피스 도구를 모델이 쓸 수 있게 연결


async def run_chat(aid: int, text: str) -> dict:
    """직원 1명에게 메시지를 실제로 보내고 답을 기록한다(직접 호출·백그라운드 큐 공용)."""
    agents = list(OFFICE.agents.values())
    if not (1 <= aid <= len(agents)):
        return {"ok": False, "error": "직원을 찾을 수 없습니다"}
    ag = agents[aid - 1]
    # 재시도(큐) 때 같은 메시지가 또 쌓이지 않게: 마지막 기록이 같은 사용자 메시지면 건너뛴다
    # 마지막 '대화' 메시지(오류 기록 제외)가 같은 사용자 메시지면 다시 쌓지 않는다
    _conv = [m for m in chat_read(aid, 12) if m.get("role") in ("user", "assistant")]
    if not (_conv and _conv[-1].get("role") == "user" and str(_conv[-1].get("text") or "") == text):
        chat_append(aid, "user", text)
    hist = chat_read(aid, 20)
    _cfg = ai_config.load()
    _lite = ai_config.prompt_mode(_cfg) == "lite"
    _sys = (prompts.build_system_lite(ag.profile.name, ag.profile.role, aid) if _lite
            else prompts.build_system(ag.profile.name, ag.profile.role, aid))
    msgs = [{"role": "system", "content": _sys}]
    msgs += [{"role": m["role"], "content": m["text"]} for m in hist if m.get("role") in ("user", "assistant")]
    # 원본과 같은 실시간 말풍선: 도구 시작/끝, 상태, 대사(gist)를 즉시 방송한다
    import uuid as _uuid

    state = {"toolId": None}

    async def bubble(kind: str, data: dict) -> None:
        if kind == "tool_start":
            state["toolId"] = _uuid.uuid4().hex[:12]
            await broadcast([{
                "type": "agentToolStart", "id": aid, "toolId": state["toolId"],
                "toolName": str(data.get("tool") or ""),
                "status": ai_config.tool_activity(str(data.get("tool") or ""), data.get("args") or {}),
            }])
        elif kind == "tool_done":
            if state["toolId"]:
                await broadcast([{"type": "agentToolDone", "id": aid, "toolId": state["toolId"]}])
                state["toolId"] = None
        elif kind == "turn_end":
            await broadcast([{"type": "agentToolsClear", "id": aid}])

    await broadcast([{"type": "agentStatus", "id": aid, "status": "active"}])
    from core.agent_graph import run_agent_graph
    res = await run_agent_graph(msgs, _cfg, on_event=bubble, lite=_lite,
                               chat_with_tools=ai_config.chat_with_tools)
    await broadcast([{"type": "agentToolsClear", "id": aid},
                     {"type": "agentStatus", "id": aid, "status": "waiting"}])
    if res.get("ok"):
        reply = clean_reply(str(res.get("reply") or "").strip()) or ai_config._summarize(res.get("steps") or [])
        saved = None
        if "```" in reply:
            try:
                saved = deliverables.save(reply, text[:40], ag.profile.name, ag.profile.role, instruction=text)
                if saved.get("files"):
                    plain = deliverables.strip_code(reply) or "요청하신 결과물을 만들었습니다."
                    reply = plain + "\n\n결과물 %d개를 project/%s/ 에 저장했습니다 (%s)" % (
                        len(saved["files"]), saved["dir"], ", ".join(saved["files"][:8]))
                    chat_append(aid, "assistant", "[결과물] project/%s/ · %s" % (saved["dir"], ", ".join(saved["files"])))
            except Exception:
                saved = None
        chat_append(aid, "assistant", reply)
        if RUNTIME:
            RUNTIME.log_line(aid, "message", reply)
            for st in res.get("steps") or []:
                RUNTIME.log_line(aid, "tool", "%s → %s" % (st.get("tool"), str(st.get("output"))[:200]))
        gist = reply.strip().split("\n")[0][:80]
        await broadcast([{"type": "agentMessageShow", "fromId": aid, "toIds": [], "gist": gist}])
        return {"ok": True, "reply": reply, "model": res.get("model"),
                "steps": res.get("steps") or [], "deliverables": saved}
    err = str(res.get("error") or "")
    chat_append(aid, "error", err)
    return {"ok": False, "error": err, "status": res.get("status"), "url": res.get("url")}


async def _job_send(aid: int, text: str):
    """큐 워커가 쓰는 어댑터: run_chat 의 dict 결과를 (답변, 오류) 로 바꾼다."""
    out = await run_chat(aid, text)
    if out.get("ok"):
        return str(out.get("reply") or ""), ""
    return "", str(out.get("error") or "실패")


async def api_perm_stub(request: web.Request) -> web.Response:
    """웹/데스크톱은 저장 권한 개념이 없다 — 배너가 뜨지 않도록 항상 허용으로 답한다."""
    root = str(deliverables.PROJECT) if hasattr(deliverables, "PROJECT") else "project"
    return web.json_response({"ok": True, "public": True, "sdk": 0, "allFiles": True, "root": root,
                              "label": "project 폴더: " + root})


async def api_termux_stub(request: web.Request) -> web.Response:
    """웹/데스크톱에는 Termux 가 필요 없다(파이썬·git 이 이미 있음)."""
    import shutil
    return web.json_response({"ok": True, "installed": True, "permitted": True,
                              "abi": "desktop", "help": "",
                              "python": bool(shutil.which("python3")), "git": bool(shutil.which("git"))})


async def api_chat_enqueue(request: web.Request) -> web.Response:
    """화면은 요청만 넣고 빠진다 → 서버 백그라운드 작업이 이어서 처리(탭을 닫아도 유지)."""
    from core import jobs
    body = await request.json()
    try:
        aid = int(body.get("agent") or 1)
    except Exception:
        aid = 1
    text = str(body.get("text") or "").strip()
    if not text:
        return web.json_response({"ok": False, "error": "메시지가 비어 있습니다"}, status=400)
    jid = jobs.enqueue(aid, text)
    jobs.kick(_job_send)
    return web.json_response({"ok": True, "id": jid, "queued": jobs.pending()})


async def api_chat_jobs(request: web.Request) -> web.Response:
    from core import jobs
    if jobs.pending():            # 앱이 다시 켜졌을 때도 이어서 돌게
        jobs.kick(_job_send)
    if request.path.endswith("/job"):
        j = jobs.one(request.query.get("id", ""))
        if not j:
            return web.json_response({"ok": False, "error": "없는 작업입니다"}, status=404)
        return web.json_response({"ok": True, "job": j})
    return web.json_response({"ok": True, "jobs": jobs.list_jobs(), "pending": jobs.pending()})


async def api_chat_cancel(request: web.Request) -> web.Response:
    from core import jobs
    body = await request.json()
    return web.json_response({"ok": jobs.cancel(str(body.get("id") or ""))})


async def api_project(request: web.Request) -> web.Response:
    """project/ 폴더의 결과물 목록. GET /api/project, GET /api/project/file?path=..."""
    if request.path.endswith("/file"):
        rel = request.query.get("path", "")
        text = deliverables.read_file(rel)
        if text is None:
            return web.json_response({"ok": False, "error": "파일 없음"}, status=404)
        return web.json_response({"ok": True, "path": rel, "content": text})
    dirs = deliverables.listing()
    return web.json_response({"ok": True, "dirs": dirs, "count": sum(len(d["files"]) for d in dirs)})


async def api_ai_settings(request: web.Request) -> web.Response:
    """OpenAI 호환 AI 설정 조회/저장."""
    if request.method == "GET":
        cfg = ai_config.load()
        return web.json_response({"ok": True, "settings": ai_config.masked(cfg),
                                  "presets": ai_config.PRESETS})
    body = await request.json()
    cfg = ai_config.save(body)
    return web.json_response({"ok": True, "settings": ai_config.masked(cfg)})


async def api_ai_test(request: web.Request) -> web.Response:
    """설정한 모델로 실제 호출해 본다(오류는 그대로 반환)."""
    try:
        body = await request.json()
    except Exception:
        body = {}
    cfg = ai_config.load()
    for k in ("base_url", "api_key", "model"):
        if body.get(k):
            cfg[k] = body[k]
    res = await ai_config.test(cfg)
    return web.json_response(res)


async def api_ai_chat(request: web.Request) -> web.Response:
    """오피스 직원 대화용 프록시(OpenAI 호환)."""
    body = await request.json()
    msgs = body.get("messages") or [{"role": "user", "content": str(body.get("prompt") or "")}]
    res = await ai_config.chat(msgs)
    return web.json_response(res)


async def api_mcp_tools(request: web.Request) -> web.Response:
    """오피스 MCP 도구 목록 (원본 officeMcp.ts 의 도구 이름 그대로)."""
    return web.json_response({"ok": True, "count": len(MCP.tools), "tools": MCP.list_tools()})


async def api_mcp_call(request: web.Request) -> web.Response:
    """오피스 MCP 도구 실행: POST {name, args}."""
    try:
        body = await request.json()
    except Exception:
        body = {}
    name = str(body.get("name") or body.get("tool") or "").strip()
    if not name:
        return web.json_response({"ok": False, "error": "name 이 필요합니다"}, status=400)
    res = await MCP.call(name, body.get("args") or body.get("arguments") or {})
    return web.json_response(res)


async def api_tasks(request: web.Request) -> web.Response:
    """작업 목록/생성/취소. POST {agentId,title,cmd} → 실행 시작."""
    global RUNTIME
    if request.method == "POST":
        try:
            body = await request.json()
        except Exception:
            body = {}
        cmd = str(body.get("cmd") or "").strip()
        if not cmd:
            return web.json_response({"ok": False, "error": "cmd 가 비어 있습니다"}, status=400)
        t = RUNTIME.create(int(body.get("agentId") or 1), str(body.get("title") or ""), cmd)
        asyncio.create_task(RUNTIME.start(t))
        return web.json_response({"ok": True, "task": t.to_dict()})
    return web.json_response({"ok": True, "tasks": RUNTIME.summary()})


async def api_task_cancel(request: web.Request) -> web.Response:
    tid = request.match_info.get("tid", "")
    return web.json_response({"ok": RUNTIME.cancel(tid), "taskId": tid})


async def api_tool(request: web.Request) -> web.Response:
    """실제 도구 실행: 셸 명령을 파이썬 백엔드에서 실행한다 (원본의 도구 실행 대응)."""
    try:
        body = await request.json()
    except Exception:
        body = {}
    cmd = str(body.get("cmd") or "").strip()
    if not cmd:
        return web.json_response({"ok": False, "error": "cmd 가 비어 있습니다"}, status=400)
    cwd = str(body.get("cwd") or "").strip() or None
    timeout = float(body.get("timeout") or 60)
    agent_no = body.get("agentId")
    if agent_no:
        _tid = "tool-" + str(int(time.time() * 1000))
        await broadcast([{"type": "agentStatus", "id": int(agent_no), "status": "active"},
                         {"type": "agentToolStart", "id": int(agent_no), "toolId": _tid,
                          "toolName": "run_command",
                          "status": ai_config.tool_activity("run_command", {"cmd": cmd})}])
    try:
        proc = await asyncio.create_subprocess_shell(
            cmd, cwd=cwd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
        out, err = await asyncio.wait_for(proc.communicate(), timeout=timeout)
        res = {"ok": proc.returncode == 0, "code": proc.returncode,
               "stdout": out.decode("utf-8", "replace")[-8000:],
               "stderr": err.decode("utf-8", "replace")[-4000:]}
    except asyncio.TimeoutError:
        res = {"ok": False, "code": 124, "stdout": "", "stderr": "시간 초과 (" + str(timeout) + "s)"}
    except Exception as e:
        res = {"ok": False, "code": 1, "stdout": "", "stderr": str(e)}
    if agent_no:
        await broadcast([{"type": "agentToolDone", "id": int(agent_no), "toolId": _tid},
                         {"type": "agentToolsClear", "id": int(agent_no)},
                         {"type": "agentStatus", "id": int(agent_no), "status": "waiting"}])
    return web.json_response(res)


async def ws_handler(request: web.Request) -> web.WebSocketResponse:
    ws = web.WebSocketResponse(heartbeat=20)
    await ws.prepare(request)
    CLIENTS.add(ws)
    for m in (asset_messages(OFFICE) + snapshot_original(OFFICE)):
        await ws.send_str(json.dumps(m, ensure_ascii=False))
    try:
        async for msg in ws:
            if msg.type != WSMsgType.TEXT:
                continue
            try:
                payload = json.loads(msg.data)
            except Exception:
                await ws.send_str(json.dumps({"type": "error", "message": "JSON 파싱 실패"}))
                continue
            t = payload.get("type")
            # 왼쪽 대화 목록(사이드바)은 열릴 때마다 서버에 목록을 요청한다
            if t == "requestConversations":
                await ws.send_str(json.dumps(
                    {"type": "conversationsLoaded", "directories": conversations_payload()},
                    ensure_ascii=False))
                continue
            if t == "resumeConversation":
                # 과거 대화 이어보기: 해당 직원의 대화를 화면에 띄우게 알린다
                sid = str(payload.get("sessionId") or "")
                try:
                    aid = int(sid.split("-")[-1])
                except Exception:
                    aid = 0
                if aid:
                    await ws.send_str(json.dumps({"type": "agentSelected", "id": aid}, ensure_ascii=False))
                continue
            if t == "launchAgent":
                palette = payload.get("palette")
                names = [n for n, _ in SEED_AGENTS]
                used = {a.profile.name for a in OFFICE.agents.values()}
                name = next((n for n in names if n not in used), "직원%d" % (len(OFFICE.agents) + 1))
                role = dict(SEED_AGENTS).get(name)
                look = {"palette": int(palette)} if palette is not None else None
                ag = OFFICE.add_agent(name, role, look)
                num = list(OFFICE.agents).index(ag.id) + 1
                save_agents()
                await broadcast([
                    {"type": "agentCreated", "id": num, "palette": ag.profile.look.palette,
                     "repeat": ag.profile.look.repeat, "seatId": ag.seat_id,
                     "nickname": ag.profile.name,
                     "directoryName": (payload.get("directoryPath") or "").split("/")[-1] or "프로젝트"},
                    {"type": "terminalSessionOpened", "agentId": num},
                ])
                continue
            if t == "closeAgent":
                aid = payload.get("id")
                target = None
                for n, a in enumerate(OFFICE.agents.values(), 1):
                    if n == aid or a.id == aid:
                        target = a
                        break
                if target:
                    OFFICE.close_agent(target.id)
                    save_agents()
                    await broadcast([{"type": "agentClosed", "id": aid}])
                continue
            # 사이드바 설정·레이아웃·좌석·프로필은 파일에 저장해 재시작 후에도 남긴다
            if ui_settings.handles(t):
                ui_settings.apply(payload)
            out = OFFICE.handle(payload)
            if payload.get("type") in ("setTile", "placeFurniture", "removeFurniture", "importLayout"):
                save_state()
            await broadcast(out)
    finally:
        CLIENTS.discard(ws)
    return ws


async def index(_: web.Request) -> web.FileResponse:
    return web.FileResponse(WEB / "index.html")


async def static_any(request: web.Request) -> web.StreamResponse:
    if request.path in ("/index.html", "/"):
        return await index_with_token(request)
    """web/ 아래 정적 파일을 그대로 서빙한다 (원본 Vite 산출물: assets/*.js 등).
    파일이 없으면 SPA 폴백으로 index.html."""
    rel = request.match_info.get("path", "")
    target = (WEB / rel).resolve()
    try:
        target.relative_to(WEB.resolve())
    except Exception:
        raise web.HTTPNotFound()
    if rel and target.is_file():
        return web.FileResponse(target)
    return web.FileResponse(WEB / "index.html")


async def api_layout(_: web.Request) -> web.Response:
    return web.json_response(layout_payload(OFFICE), dumps=lambda o: json.dumps(o, ensure_ascii=False))



def build_app() -> web.Application:
    app = web.Application()
    app.router.add_get("/", index_with_token)
    app.router.add_get("/ws", ws_handler)
    app.router.add_get("/api/layout", api_layout)
    app.router.add_post("/api/tool", api_tool)
    app.router.add_route("*", "/api/tasks", api_tasks)
    app.router.add_get("/api/mcp/tools", api_mcp_tools)
    app.router.add_post("/api/mcp/call", api_mcp_call)
    app.router.add_route("*", "/api/agents", api_agents)
    app.router.add_route("*", "/api/project", api_project)
    app.router.add_route("GET", "/api/project/file", api_project)
    app.router.add_route("*", "/api/ai/settings", api_ai_settings)
    app.router.add_post("/api/ai/test", api_ai_test)
    app.router.add_post("/api/ai/chat", api_ai_chat)
    app.router.add_route("*", "/api/agents/{aid}/chat", api_agent_chat)
    app.router.add_route("*", "/api/prompts", api_prompts)
    app.router.add_route("*", "/api/tools", api_tools)
    app.router.add_post("/api/external-assets/import", api_external_import)

    async def api_external_sprite(request):
        """외부 에셋 팩의 PNG 를 서빙한다(카탈로그 furniturePath 가 이 주소를 가리킨다)."""
        pack = request.match_info["pack"]
        name = request.match_info["name"]
        stem = name[:-4] if name.lower().endswith(".png") else name
        root = external_assets.ASSET_ROOT
        cand = [root / pack / "assets" / stem / name, root / pack / "assets" / stem / (stem + ".png"),
                root / pack / name, root / pack / (stem + ".png"), root / name, root / (stem + ".png")]
        for c in cand:
            if c.is_file() and c.suffix.lower() == ".png":
                return web.Response(body=c.read_bytes(), content_type="image/png",
                                    headers={"Cache-Control": "no-cache"})
        for hit in root.rglob(name):
            if hit.is_file() and hit.suffix.lower() == ".png":
                return web.Response(body=hit.read_bytes(), content_type="image/png")
        return web.Response(status=404, text="not found")

    app.router.add_get("/api/external-sprite/{pack}/{name}", api_external_sprite)
    app.router.add_get("/api/external-assets", api_external_list)
    app.router.add_get("/api/layouts", api_layouts)
    app.router.add_post("/api/layouts/apply", api_layout_apply)
    app.router.add_get("/api/token", api_token)
    app.router.add_post("/api/tool/run", api_tools)
    app.router.add_get("/api/perm", api_perm_stub)
    app.router.add_get("/api/termux", api_termux_stub)
    app.router.add_post("/api/chat/enqueue", api_chat_enqueue)
    app.router.add_get("/api/chat/jobs", api_chat_jobs)
    app.router.add_get("/api/chat/job", api_chat_jobs)
    app.router.add_post("/api/chat/cancel", api_chat_cancel)
    app.router.add_post("/api/tasks/{tid}/cancel", api_task_cancel)
    app.router.add_get("/{path:.*}", static_any)
    app.on_startup.append(start_autosave)
    app.on_cleanup.append(on_shutdown)
    return app


def restore_layout() -> None:
    """가져온 레이아웃(data/layout.json)이 있으면 시작 시 적용한다."""
    p = DATA / "layout.json"
    if not p.is_file():
        return
    try:
        from core.layout import Layout as _Layout
        lay = json.loads(p.read_text("utf-8"))
        OFFICE.layout = _Layout.from_dict(lay)
        OFFICE.layout_raw = lay
        try:
            OFFICE.seats = assets.derive_seats(lay)
        except Exception:
            pass
        print("[레이아웃] 저장된 레이아웃 적용 (%d칸)" % len(lay.get("tiles") or []))
    except Exception as exc:
        print("[레이아웃] 복원 실패: %s: %s" % (type(exc).__name__, exc))


async def on_startup(app):
    """서버 시작 시 런타임을 만들고 미완료 작업을 자동 재개한다 (autoResume 대응)."""
    global RUNTIME, MCP
    RUNTIME = Runtime(OFFICE, broadcast)
    MCP = McpTools(OFFICE, RUNTIME, broadcast)
    restore_layout()
    n = restore_agents()
    print("[agents] %d명 준비" % n)
    n = await RUNTIME.resume()
    print("[runtime] tasks %d · resumed %d" % (len(RUNTIME.tasks), n), flush=True)
    # 앱이 꺼져 있는 동안 남은 AI 작업을 이어서 처리한다
    try:
        from core import jobs
        rv = jobs.revive_stale()
        if jobs.pending():
            jobs.kick(_job_send)
            print("[jobs] 남은 작업 %d건 이어서 시작(되살림 %d)" % (jobs.pending(), rv), flush=True)
    except Exception as exc:
        print("[jobs] 재개 실패: %s" % exc, flush=True)


async def api_external_list(request: web.Request) -> web.Response:
    """가져온 외부 에셋 목록(원본 UI 가 기대하는 필드 포함)."""
    return web.json_response(external_assets.loaded_message())


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8760)
    args = ap.parse_args()
    seed()
    print(f"pixel-agents(py) · http://{args.host}:{args.port}")
    app = build_app()
    app.on_startup.append(on_startup)
    web.run_app(app, host=args.host, port=args.port, print=None)


if __name__ == "__main__":
    main()
