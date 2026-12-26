"""external_assets — 외부 에셋 가져오기(파일 탐색기·폴더 선택·드래그).

원본 계약(server/src 의 import 라우트)과 같은 형식으로 받는다.
  POST /api/external-assets/import?token=..[&replace=1]
  본문 = 첫 줄 JSON {"files":[{"path","size"},..]}\n + 파일 바이트들을 순서대로
저장 위치: data/external_assets/<이름>/
"""
from __future__ import annotations

import json
import os
import pathlib
import re
from typing import Any, Dict, List, Tuple

ROOT = pathlib.Path(__file__).resolve().parent.parent
# exe(frozen)에서는 번들 폴더가 읽기 전용이므로 PAO_DATA(사용자 폴더)를 따른다
DATA = pathlib.Path(os.environ.get("PAO_DATA") or (ROOT / "data"))
ASSET_ROOT = DATA / "external_assets"
STORE = ASSET_ROOT
REGISTRY = DATA / "external_assets.json"

MAX_BYTES = 50 * 1024 * 1024
MAX_FILES = 2000


def _safe_rel(path: str) -> str | None:
    p = (path or "").replace("\\", "/").strip("/")
    if not p or p.startswith("/") or ".." in p.split("/"):
        return None
    if re.match(r"^[A-Za-z]:", p):
        return None
    return p


def _slug(name: str) -> str:
    s = re.sub(r"[^a-z0-9_-]+", "-", (name or "").lower()).strip("-")
    return s or "asset"


def _registry() -> List[Dict[str, Any]]:
    try:
        if REGISTRY.is_file():
            data = json.loads(REGISTRY.read_text("utf-8"))
            if isinstance(data, list):
                return data
    except Exception:
        pass
    return []


def _save_registry(items: List[Dict[str, Any]]) -> None:
    REGISTRY.parent.mkdir(parents=True, exist_ok=True)
    REGISTRY.write_text(json.dumps(items, ensure_ascii=False, indent=2), "utf-8")


def describe(folder: pathlib.Path, kind: str = "pack") -> Dict[str, Any]:
    """폴더 안에서 가구·캐릭터·펫을 세고, 문제가 있으면 적는다."""
    problems: List[str] = []
    furniture, characters, pets = [], [], []
    for manifest in folder.rglob("manifest.json"):
        try:
            m = json.loads(manifest.read_text("utf-8"))
            fid = str(m.get("id") or manifest.parent.name)
            furniture.append(fid)
            imgs = list(manifest.parent.glob("*.png"))
            if not imgs:
                problems.append("%s: 그림 파일 없음" % fid)
        except Exception as exc:
            problems.append("%s: manifest.json 을 읽지 못했습니다 (%s)" % (manifest.parent.name, exc))
    for png in folder.rglob("char_*.png"):
        m = re.search(r"char_(\d+)\.png$", png.name)
        if m:
            characters.append(int(m.group(1)))
    for png in folder.rglob("pet.png"):
        pets.append(str(png.parent.name))
    if not furniture and not characters and not pets:
        problems.append("인식된 에셋 없음(assets/furniture, char_N.png, pet.png 중 하나가 필요합니다)")
    return {
        "kind": kind,
        "origin": "imported",
        "counts": {"furniture": len(furniture), "characters": len(characters), "pets": len(pets)},
        "loaded": {"furniture": furniture, "characters": characters, "pets": pets},
        "problems": problems,
    }


def list_assets() -> List[Dict[str, Any]]:
    """등록 목록 + 폴더를 직접 넣은 팩까지 함께 돌려준다.

    PC(exe)에서는 탐색기로 data/external_assets/<팩>/ 를 그냥 복사해 넣는 게
    가장 빠른 길인데, 예전에는 등록 파일에 있는 것만 보여서 복사한 팩이 안 보였다.
    """
    raw = _registry()
    items = [i for i in raw
             if not (i.get("origin") == "folder"
                     and (str(i.get("name") or i.get("id")) in ("external_assets", "data", "chat", "layouts",
                                                               "pictures", "projects", "transcripts")
                          or not any((i.get("counts") or {}).get(k) for k in ("furniture", "characters", "pets"))))]
    if len(items) != len(raw):
        try:
            _save_registry(items)   # 잘못 등록된 항목은 파일에서도 지운다
        except Exception:
            pass
    known = {str(i.get("name") or i.get("id")) for i in items}
    root = ASSET_ROOT
    added = False
    if root.is_dir():
        for folder in sorted(p for p in root.iterdir() if p.is_dir()):
            if folder.name in known:
                continue
            try:
                info = describe(folder, kind="pack")
            except Exception:
                continue
            counts = info.get("counts") or {}
            if not any(counts.get(k) for k in ("furniture", "characters", "pets")):
                continue  # 팩이 아닌 폴더(대화·프로젝트 등)는 건너뛴다
            items.append({
                "name": folder.name, "id": folder.name, "origin": "folder",
                "kind": info.get("kind"), "counts": info.get("counts"),
                "problems": info.get("problems", []),
            })
            added = True
    if added:
        try:
            _save_registry(items)
        except Exception:
            pass
    return items


def _pack_name(paths: List[str], blobs: Dict[str, bytes]) -> str:
    """가져온 파일 묶음에 붙일 이름을 정한다(원본 규칙과 같은 결)."""
    # 1) 폴더 하나를 통째로 보낸 경우 그 폴더 이름
    tops = {p.split("/")[0] for p in paths}
    if len(tops) == 1 and any("/" in p for p in paths):
        return _slug(next(iter(tops)))
    # 2) manifest.json 이 있으면 그 id
    for p in paths:
        if p.endswith("manifest.json"):
            try:
                m = json.loads(blobs[p].decode("utf-8"))
                if m.get("id"):
                    return _slug(str(m["id"]))
            except Exception:
                pass
    # 3) char_N.png / pet.png
    for p in paths:
        n = pathlib.PurePosixPath(p).name
        if re.match(r"^(char_\d+|pet)\.png$", n):
            return _slug(pathlib.PurePosixPath(p).stem if n.startswith("char_") else pathlib.PurePosixPath(p).parent.name or "pet")
    return _slug(pathlib.PurePosixPath(paths[0]).stem)



LAYOUT_KEYS = ("tiles", "cols", "rows", "furniture", "carpets", "areas")


def layout_of(blobs: Dict[str, bytes]) -> Tuple[str, Dict[str, Any]] | Tuple[None, None]:
    """가져온 파일 중 layout.json 같은 레이아웃 JSON 을 찾아 (파일명, 레이아웃) 을 돌려준다."""
    for rel, blob in blobs.items():
        if not rel.lower().endswith(".json"):
            continue
        try:
            j = json.loads(blob.decode("utf-8"))
        except Exception:
            continue
        cand = j.get("layout") if isinstance(j, dict) and isinstance(j.get("layout"), dict) else j
        if not isinstance(cand, dict):
            continue
        if not any(k in cand for k in LAYOUT_KEYS):
            continue
        if "tiles" not in cand and "cols" not in cand:
            continue
        return rel, cand
    return None, None


def layout_dir() -> pathlib.Path:
    d = ROOT / "data" / "layouts" if "ROOT" in globals() else STORE.parent / "layouts"
    d.mkdir(parents=True, exist_ok=True)
    return d


def import_body(body: bytes, replace: bool = False) -> Tuple[int, Dict[str, Any]]:
    """가져오기 본문을 해석해 저장한다. (HTTP 상태, 응답 JSON) 을 돌려준다."""
    nl = body.find(b"\n")
    if nl < 0:
        return 400, {"error": "가져오기 형식이 아닙니다"}
    try:
        head = json.loads(body[:nl].decode("utf-8"))
        files = head.get("files") or []
    except Exception:
        return 400, {"error": "가져오기 목록을 읽지 못했습니다"}
    if not files:
        return 400, {"error": "가져올 파일이 없습니다"}
    if len(files) > MAX_FILES:
        return 413, {"error": "파일이 너무 많습니다(최대 %d개)" % MAX_FILES}

    paths: List[str] = []
    for f in files:
        rel = _safe_rel(str(f.get("path") or ""))
        if rel is None:
            return 400, {"error": "허용되지 않는 경로: %s" % f.get("path")}
        paths.append(rel)

    data = body[nl + 1:]
    total = sum(int(f.get("size") or 0) for f in files)
    if total > MAX_BYTES:
        return 413, {"error": "너무 큽니다(최대 50MB)"}
    if len(data) != total:
        return 400, {"error": "본문 길이가 목록과 다릅니다(%d != %d)" % (len(data), total)}

    blobs: Dict[str, bytes] = {}
    off = 0
    for f, rel in zip(files, paths):
        size = int(f.get("size") or 0)
        blobs[rel] = data[off:off + size]
        off += size

    name = _pack_name(paths, blobs)
    dest = STORE / name
    if dest.exists() and not replace:
        return 409, {"collision": name}
    if dest.exists():
        import shutil
        shutil.rmtree(dest, ignore_errors=True)
    dest.mkdir(parents=True, exist_ok=True)
    for rel, blob in blobs.items():
        out = dest / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(blob)

    lay_name, lay = layout_of(blobs)
    if lay is not None:
        # layout.json 같은 파일은 에셋이 아니라 '레이아웃'으로도 인식한다
        try:
            out = STORE.parent / "layouts" / (_slug(name) + ".json")
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(json.dumps(lay, ensure_ascii=False), "utf-8")
        except Exception:
            pass
    entry = {"id": name, "path": str(dest), **describe(dest, "layout" if lay is not None else "pack")}
    items = [a for a in _registry() if a.get("id") != name]
    items.append(entry)
    _save_registry(items)
    res = {"name": name, "asset": entry}
    if lay is not None:
        res["layout"] = lay
        res["layoutFile"] = lay_name
    return 200, res


def remove_asset(name: str) -> bool:
    import shutil
    dest = STORE / _slug(name)
    shutil.rmtree(dest, ignore_errors=True)
    items = [a for a in _registry() if a.get("id") != _slug(name)]
    _save_registry(items)
    return True


def _ui_entry(item: Dict[str, Any]) -> Dict[str, Any]:
    """원본 UI(ExternalAsset 타입)가 요구하는 필드를 모두 채운다.

    원본은 목록에서 asset.path.split(...) 을 호출하므로 path 가 없으면
    설정 화면이 통째로 죽는다(TypeError). counts/loaded/problems 도 필수.
    """
    name = str(item.get("name") or item.get("id") or "")
    folder = ASSET_ROOT / name
    counts = item.get("counts") or {"furniture": 0, "characters": 0, "pets": 0}
    loaded = item.get("loaded") or {"furniture": [], "characters": [], "pets": []}
    if (not item.get("counts")) and folder.is_dir():
        try:
            info = describe(folder, kind="pack")
            counts = info.get("counts") or counts
            loaded = info.get("loaded") or loaded
        except Exception:
            pass
    kind = item.get("kind") or "pack"
    return {
        "id": name,
        "name": name,
        "kind": kind if kind in ("pack", "furniture", "image") else "pack",
        "origin": item.get("origin") or "imported",
        "path": item.get("path") or str(folder),
        "counts": {"furniture": int(counts.get("furniture") or 0),
                   "characters": int(counts.get("characters") or 0),
                   "pets": int(counts.get("pets") or 0)},
        "loaded": {"furniture": list(loaded.get("furniture") or []),
                   "characters": list(loaded.get("characters") or []),
                   "pets": list(loaded.get("pets") or [])},
        "problems": list(item.get("problems") or []),
    }


def loaded_message() -> Dict[str, Any]:
    return {"type": "externalAssetsLoaded", "assets": [_ui_entry(a) for a in list_assets()]}
