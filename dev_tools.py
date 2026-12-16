"""
dev_tools.py -- 개발용 실전 도구 40개 (데스크톱 앱 전용)
=========================================================
파일 · 코드 · 웹(헤드리스 브라우저) · 실행(명령어/파이썬/pip) · Git · 팀 · 미리보기 · 유틸.

원칙:
  * 전부 **실제로 동작**한다. 시뮬레이션이 아니다.
  * 결과는 짧게 요약해 말풍선/로그로 돌려주고, 자세한 출력은 .agent_workspace/ 에 남긴다.
  * 위험한 동작(삭제/덮어쓰기)은 대상 경로를 결과에 명시한다.
  * 모든 도구는 예외를 밖으로 던지지 않고 ToolResult(False, 이유) 로 돌려준다.
"""

from __future__ import annotations

import base64
import csv
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path

from tools import Param, ToolResult, World, _ag, _say, tool

# --------------------------------------------------------------------------
# 공용
# --------------------------------------------------------------------------
try:
    import paths as _paths
    _default_ws = _paths.PROJECT_DIR
except Exception:                                              # noqa: BLE001
    _default_ws = Path.home() / ".pixel_agent_office" / "workspace"
WORKSPACE = Path(os.environ.get("PAO_WORKSPACE") or _default_ws)
WORKSPACE.mkdir(parents=True, exist_ok=True)

MAX_OUT = 1200          # 말풍선/로그에 넣을 최대 글자 수


APP_DIR = Path(__file__).resolve().parent


def _p(path: str, find_existing: bool = False) -> Path:
    """상대경로는 워크스페이스 기준. 없으면 앱 폴더에서도 찾는다."""
    if not path or not str(path).strip():
        return WORKSPACE
    q = Path(os.path.expanduser(str(path).strip()))
    if q.is_absolute():
        return q
    in_ws = WORKSPACE / q
    if find_existing and not in_ws.exists() and (APP_DIR / q).exists():
        return APP_DIR / q
    return in_ws


def _clip(s: str, n: int = MAX_OUT) -> str:
    s = (s or "").strip()
    return s if len(s) <= n else s[:n] + f" …(+{len(s) - n}자)"


def _run(cmd, cwd=None, timeout: int = 40, env=None) -> tuple[int, str]:
    try:
        p = subprocess.run(cmd, cwd=str(cwd or WORKSPACE), timeout=timeout,
                           capture_output=True, text=True, errors="replace",
                           shell=isinstance(cmd, str),
                           env={**os.environ, **(env or {})})
        out = (p.stdout or "") + (("\n[stderr]\n" + p.stderr) if (p.stderr or "").strip() else "")
        return p.returncode, out
    except subprocess.TimeoutExpired:
        return 124, f"시간 초과({timeout}s)"
    except FileNotFoundError as e:
        return 127, f"실행 파일 없음: {e}"
    except Exception as e:                                    # noqa: BLE001
        return 1, f"{type(e).__name__}: {e}"


def _log(a, name: str, text: str) -> Path:
    """도구 출력을 워크스페이스 로그로 남긴다."""
    d = WORKSPACE / ".logs"
    d.mkdir(parents=True, exist_ok=True)
    f = d / f"{time.strftime('%m%d_%H%M%S')}_{name}.log"
    try:
        f.write_text(text or "", encoding="utf-8")
    except Exception:                                          # noqa: BLE001
        pass
    return f


# ==========================================================================
# 파일 (9)
# ==========================================================================
@tool("file_read", "파일", "파일 내용을 읽는다 (앞부분 200줄)",
      [Param("path", "str", "파일 경로", True), Param("lines", "int", "읽을 줄 수", False, 200)],
      triggers=(r"(?P<path>[\w./\-]+\.(?:py|js|html|md|txt|json|csv|yml|yaml|css|log|toml|ini))"
                r"\s*(?:읽|열어|보여|내용)",),
      usage="main.py 읽어줘", native=True)
def t_file_read(w: World, a, path="", lines=200, **_):
    f = _p(path, True)
    if not f.exists() or f.is_dir():
        return ToolResult(False, f"파일이 없어요: {path}")
    try:
        raw = f.read_text(encoding="utf-8", errors="replace").splitlines()
    except Exception as e:                                     # noqa: BLE001
        return ToolResult(False, f"읽기 실패: {e}")
    n = max(1, min(int(lines or 200), 2000))
    body = "\n".join(raw[:n])
    _say(a, f"{f.name} {len(raw)}줄 중 {min(n, len(raw))}줄 읽었어요.")
    return ToolResult(True, _clip(f"{f.name} ({len(raw)}줄)\n{body}"),
                      {"path": str(f), "lines": len(raw)})


@tool("file_write", "파일", "파일을 새로 쓰거나 덮어쓴다",
      [Param("path", "str", "파일 경로", True), Param("content", "str", "내용", True)],
      triggers=(r"(?P<path>[\w./\-]+\.[a-z]{2,4})\s*(?:에|로)?\s*(?:저장|써|작성)",),
      usage="notes.md 에 '회의 정리' 저장해", native=True)
def t_file_write(w: World, a, path="", content="", **_):
    f = _p(path)
    try:
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(str(content), encoding="utf-8")
    except Exception as e:                                     # noqa: BLE001
        return ToolResult(False, f"쓰기 실패: {e}")
    _say(a, f"{f.name} 저장했어요 ({len(str(content))}자)")
    return ToolResult(True, f"저장 완료: {f} ({len(str(content))}자)", {"path": str(f)})


@tool("file_append", "파일", "파일 끝에 내용을 덧붙인다",
      [Param("path", "str", "파일 경로", True), Param("content", "str", "덧붙일 내용", True)],
      triggers=(r"(?P<path>[\w./\-]+\.[a-z]{2,4})\s*(?:에|뒤에)?\s*추가",),
      usage="log.txt 에 '빌드 성공' 추가해", native=True)
def t_file_append(w: World, a, path="", content="", **_):
    f = _p(path)
    try:
        f.parent.mkdir(parents=True, exist_ok=True)
        with f.open("a", encoding="utf-8") as fp:
            fp.write(str(content) + "\n")
    except Exception as e:                                     # noqa: BLE001
        return ToolResult(False, f"추가 실패: {e}")
    return ToolResult(True, f"{f.name} 에 내용을 덧붙였어요.")


@tool("file_list", "파일", "폴더 안의 파일 목록",
      [Param("path", "str", "폴더 경로", False, ".")],
      triggers=(r"(?:파일|폴더|디렉터리)\s*(?:목록|리스트)", r"ls\s*(?P<path>[\w./\-]*)"),
      usage="파일 목록 보여줘", native=True)
def t_file_list(w: World, a, path=".", **_):
    d = _p(path)
    if not d.exists():
        return ToolResult(False, f"폴더가 없어요: {path}")
    rows = []
    for it in sorted(d.iterdir(), key=lambda x: (x.is_file(), x.name.lower()))[:80]:
        size = f"{it.stat().st_size:,}B" if it.is_file() else "DIR"
        rows.append(f"{'📄' if it.is_file() else '📁'} {it.name}  ({size})")
    return ToolResult(True, _clip(f"{d} · {len(rows)}개\n" + "\n".join(rows)), {"dir": str(d)})


@tool("file_mkdir", "파일", "폴더를 만든다",
      [Param("path", "str", "폴더 경로", True)],
      triggers=(r"(?P<path>[\w./\-]+)\s*폴더\s*(?:만들|생성)",),
      usage="build 폴더 만들어", native=True)
def t_file_mkdir(w: World, a, path="", **_):
    d = _p(path)
    try:
        d.mkdir(parents=True, exist_ok=True)
    except Exception as e:                                     # noqa: BLE001
        return ToolResult(False, f"생성 실패: {e}")
    return ToolResult(True, f"폴더 생성: {d}")


@tool("file_delete", "파일", "파일/폴더를 삭제한다",
      [Param("path", "str", "대상 경로", True)],
      triggers=(r"(?P<path>[\w./\-]+)\s*(?:삭제|지워)",),
      usage="temp.txt 삭제해", native=True)
def t_file_delete(w: World, a, path="", **_):
    f = _p(path)
    if not f.exists():
        return ToolResult(False, f"없는 경로예요: {path}")
    try:
        if f.is_dir():
            shutil.rmtree(f)
        else:
            f.unlink()
    except Exception as e:                                     # noqa: BLE001
        return ToolResult(False, f"삭제 실패: {e}")
    return ToolResult(True, f"삭제 완료: {f}")


@tool("file_move", "파일", "파일을 이동/이름변경한다",
      [Param("src", "str", "원본", True), Param("dst", "str", "대상", True)],
      triggers=(r"(?P<src>[\w./\-]+)\s*(?:을|를)?\s*(?P<dst>[\w./\-]+)\s*(?:로|으로)\s*이동",),
      usage="a.txt 를 archive/a.txt 로 이동해", native=True)
def t_file_move(w: World, a, src="", dst="", **_):
    s, d = _p(src), _p(dst)
    if not s.exists():
        return ToolResult(False, f"원본이 없어요: {src}")
    try:
        d.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(s), str(d))
    except Exception as e:                                     # noqa: BLE001
        return ToolResult(False, f"이동 실패: {e}")
    return ToolResult(True, f"이동: {s.name} → {d}")


@tool("file_copy", "파일", "파일을 복사한다",
      [Param("src", "str", "원본", True), Param("dst", "str", "대상", True)],
      triggers=(r"(?P<src>[\w./\-]+)\s*(?:을|를)?\s*(?P<dst>[\w./\-]+)\s*(?:로|으로)\s*복사",),
      usage="main.py 를 main_backup.py 로 복사", native=True)
def t_file_copy(w: World, a, src="", dst="", **_):
    s, d = _p(src), _p(dst)
    if not s.exists():
        return ToolResult(False, f"원본이 없어요: {src}")
    try:
        d.parent.mkdir(parents=True, exist_ok=True)
        if s.is_dir():
            shutil.copytree(s, d, dirs_exist_ok=True)
        else:
            shutil.copy2(s, d)
    except Exception as e:                                     # noqa: BLE001
        return ToolResult(False, f"복사 실패: {e}")
    return ToolResult(True, f"복사: {s.name} → {d}")


@tool("file_info", "파일", "파일 크기·수정시각·줄 수",
      [Param("path", "str", "경로", True)],
      triggers=(r"(?P<path>[\w./\-]+\.[a-z]{2,4})\s*(?:정보|크기|몇 줄)",),
      usage="tools.py 정보 보여줘", native=True)
def t_file_info(w: World, a, path="", **_):
    f = _p(path, True)
    if not f.exists():
        return ToolResult(False, f"없는 경로예요: {path}")
    st = f.stat()
    lines = ""
    if f.is_file() and st.st_size < 2_000_000:
        try:
            lines = f" · {len(f.read_text(encoding='utf-8', errors='replace').splitlines())}줄"
        except Exception:                                      # noqa: BLE001
            pass
    when = time.strftime("%Y-%m-%d %H:%M", time.localtime(st.st_mtime))
    return ToolResult(True, f"{f.name} · {st.st_size:,}B{lines} · 수정 {when}")


# ==========================================================================
# 코드/검색 (7)
# ==========================================================================
@tool("grep_files", "코드", "폴더에서 문자열/정규식 검색",
      [Param("pattern", "str", "찾을 문자열", True), Param("path", "str", "폴더", False, ".")],
      triggers=(r"(?:코드|파일|폴더)\s*(?:에서)?\s*(?P<pattern>[\w가-힣_]+)\s*(?:검색|찾아)",
                r"grep\s+(?P<pattern>\S+)"),
      usage="TODO 검색해", native=True)
def t_grep_files(w: World, a, pattern="", path=".", **_):
    root = _p(path)
    if not root.exists():
        return ToolResult(False, f"폴더가 없어요: {path}")
    hits = []
    try:
        rx = re.compile(pattern, re.I)
    except re.error:
        rx = re.compile(re.escape(pattern), re.I)
    exts = {".py", ".js", ".ts", ".html", ".css", ".md", ".txt", ".json", ".yml", ".yaml", ".toml", ".ini", ".sh", ".bat"}
    for dirpath, dirnames, files in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in {".git", "__pycache__", "node_modules", "build", "dist", ".venv"}]
        for fn in files:
            if Path(fn).suffix.lower() not in exts:
                continue
            fp = Path(dirpath) / fn
            try:
                if fp.stat().st_size > 1_000_000:
                    continue
                for i, line in enumerate(fp.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                    if rx.search(line):
                        hits.append(f"{fp.relative_to(root)}:{i}: {line.strip()[:90]}")
                        if len(hits) >= 40:
                            raise StopIteration
            except StopIteration:
                break
            except Exception:                                  # noqa: BLE001
                continue
    if not hits:
        return ToolResult(True, f"'{pattern}' 결과가 없어요.")
    return ToolResult(True, _clip(f"'{pattern}' {len(hits)}건\n" + "\n".join(hits)))


@tool("find_todos", "코드", "TODO/FIXME 주석을 모아 보여준다",
      [Param("path", "str", "폴더", False, ".")],
      triggers=(r"(?:todo|fixme|할일\s*주석)",),
      usage="TODO 모아줘", native=True)
def t_find_todos(w: World, a, path=".", **_):
    root = _p(path)
    out = []
    for dirpath, dirnames, files in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in {".git", "__pycache__", "node_modules", "build", "dist"}]
        for fn in files:
            if Path(fn).suffix not in {".py", ".js", ".ts", ".html", ".css", ".md"}:
                continue
            fp = Path(dirpath) / fn
            try:
                for i, line in enumerate(fp.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                    if re.search(r"\b(TODO|FIXME|XXX|HACK)\b", line):
                        out.append(f"{fp.relative_to(root)}:{i}: {line.strip()[:90]}")
            except Exception:                                  # noqa: BLE001
                continue
    if not out:
        return ToolResult(True, "TODO/FIXME 주석이 없어요. 깔끔하네요.")
    return ToolResult(True, _clip(f"TODO {len(out)}건\n" + "\n".join(out[:40])))


@tool("count_lines", "코드", "파일/폴더의 코드 줄 수를 센다",
      [Param("path", "str", "경로", False, ".")],
      triggers=(r"(?:줄\s*수|loc|코드\s*규모)",),
      usage="코드 줄 수 세줘", native=True)
def t_count_lines(w: World, a, path=".", **_):
    root = _p(path)
    files = [root] if root.is_file() else [p for p in root.rglob("*") if p.is_file()]
    total = blank = 0
    per = []
    for f in files[:400]:
        if f.suffix.lower() not in {".py", ".js", ".html", ".css", ".md", ".json"}:
            continue
        try:
            lines = f.read_text(encoding="utf-8", errors="replace").splitlines()
        except Exception:                                      # noqa: BLE001
            continue
        n = len(lines)
        total += n
        blank += sum(1 for l in lines if not l.strip())
        per.append((n, f.name))
    per.sort(reverse=True)
    top = " · ".join(f"{n} {name}" for n, name in per[:5])
    return ToolResult(True, f"총 {total:,}줄 (빈 줄 {blank:,}) · 파일 {len(per)}개\n{top}")


@tool("check_syntax", "코드", "파이썬 문법을 검사한다",
      [Param("path", "str", "파일 경로", True)],
      triggers=(r"(?P<path>[\w./\-]+\.py)\s*(?:문법|syntax|검사)",),
      usage="main.py 문법 검사해", native=True)
def t_check_syntax(w: World, a, path="", **_):
    import ast
    f = _p(path, True)
    if not f.exists():
        return ToolResult(False, f"파일이 없어요: {path}")
    try:
        ast.parse(f.read_text(encoding="utf-8", errors="replace"))
    except SyntaxError as e:
        return ToolResult(False, f"{f.name} 문법 오류 {e.lineno}행: {e.msg}")
    except Exception as e:                                     # noqa: BLE001
        return ToolResult(False, f"검사 실패: {e}")
    return ToolResult(True, f"{f.name} 문법 OK")


@tool("format_python", "코드", "파이썬 코드를 정리한다 (black 있으면 사용)",
      [Param("path", "str", "파일 경로", True)],
      triggers=(r"(?P<path>[\w./\-]+\.py)\s*(?:포맷|정리|black)",),
      usage="tools.py 포맷해", native=True)
def t_format_python(w: World, a, path="", **_):
    f = _p(path)
    if not f.exists():
        return ToolResult(False, f"파일이 없어요: {path}")
    code, out = _run([sys.executable, "-m", "black", "-q", str(f)], timeout=60)
    if code == 0:
        return ToolResult(True, f"{f.name} black 포맷 완료")
    # black 이 없으면 최소 정리(탭→스페이스, 뒤 공백 제거)
    try:
        src = f.read_text(encoding="utf-8")
        fixed = "\n".join(l.rstrip().replace("\t", "    ") for l in src.splitlines()) + "\n"
        f.write_text(fixed, encoding="utf-8")
    except Exception as e:                                     # noqa: BLE001
        return ToolResult(False, f"정리 실패: {e}")
    return ToolResult(True, f"{f.name} 기본 정리 완료 (black 미설치)")


@tool("json_pretty", "코드", "JSON 을 예쁘게 정리한다",
      [Param("path", "str", "JSON 파일", True)],
      triggers=(r"(?P<path>[\w./\-]+\.json)\s*(?:정리|pretty|포맷)",),
      usage="config.json 정리해", native=True)
def t_json_pretty(w: World, a, path="", **_):
    f = _p(path)
    if not f.exists():
        return ToolResult(False, f"파일이 없어요: {path}")
    try:
        obj = json.loads(f.read_text(encoding="utf-8"))
        f.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception as e:                                     # noqa: BLE001
        return ToolResult(False, f"JSON 오류: {e}")
    return ToolResult(True, f"{f.name} 정리 완료")


@tool("csv_preview", "코드", "CSV 앞부분을 표로 보여준다",
      [Param("path", "str", "CSV 파일", True), Param("rows", "int", "행 수", False, 5)],
      triggers=(r"(?P<path>[\w./\-]+\.csv)\s*(?:미리보기|보여|앞부분)",),
      usage="data.csv 앞부분 보여줘", native=True)
def t_csv_preview(w: World, a, path="", rows=5, **_):
    f = _p(path, True)
    if not f.exists():
        return ToolResult(False, f"파일이 없어요: {path}")
    try:
        with f.open(encoding="utf-8", errors="replace", newline="") as fp:
            rd = list(csv.reader(fp))
    except Exception as e:                                     # noqa: BLE001
        return ToolResult(False, f"CSV 읽기 실패: {e}")
    n = max(1, min(int(rows or 5), 20))
    head = " | ".join(rd[0]) if rd else ""
    body = "\n".join(" | ".join(r) for r in rd[1:1 + n])
    return ToolResult(True, _clip(f"{f.name} · {len(rd) - 1}행\n{head}\n{body}"))


# ==========================================================================
# 웹 (5) -- 실제 헤드리스 브라우저/HTTP
# ==========================================================================
def _chrome() -> str | None:
    for c in ("google-chrome", "chromium", "chromium-browser", "chrome",
              r"C:\Program Files\Google\Chrome\Application\chrome.exe",
              r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"):
        if os.path.sep in c:
            if os.path.exists(c):
                return c
        elif shutil.which(c):
            return shutil.which(c)
    return None


def _http_get(url: str, timeout: int = 20) -> str:
    import urllib.request
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (compatible; PixelAgentOffice/2.0)",
        "Accept-Language": "ko,en;q=0.8"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read()
    for enc in ("utf-8", "cp949", "euc-kr", "latin-1"):
        try:
            return raw.decode(enc)
        except Exception:                                      # noqa: BLE001
            continue
    return raw.decode("utf-8", "replace")


def _text_of(html: str) -> str:
    html = re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", html)
    html = re.sub(r"(?s)<[^>]+>", " ", html)
    html = (html.replace("&nbsp;", " ").replace("&amp;", "&").replace("&lt;", "<")
                .replace("&gt;", ">").replace("&quot;", '"').replace("&#39;", "'"))
    return re.sub(r"[ \t\r\f\v]+", " ", html).strip()


@tool("fetch_url", "웹", "URL 내용을 가져와 텍스트로 요약",
      [Param("url", "str", "주소", True)],
      triggers=(r"(?:fetch|가져와|읽어줘)\s*(?P<url>https?://\S+)", r"(?P<url>https?://\S+)"),
      usage="https://example.com 가져와", native=True)
def t_fetch_url(w: World, a, url="", **_):
    if not re.match(r"^https?://", url or ""):
        return ToolResult(False, "http(s) 주소가 필요해요.")
    try:
        html = _http_get(url)
    except Exception as e:                                     # noqa: BLE001
        return ToolResult(False, f"가져오기 실패: {e}")
    txt = _text_of(html)
    _say(a, f"{url.split('/')[2]} 읽었어요 ({len(txt):,}자)")
    return ToolResult(True, _clip(f"{url}\n{txt}", 900), {"chars": len(txt)})


@tool("search_web", "웹", "웹 검색 (DuckDuckGo HTML)",
      [Param("query", "str", "검색어", True)],
      triggers=(r"(?:웹|인터넷|구글)\s*(?:에서)?\s*(?P<query>.+?)\s*(?:검색|찾아)",
                r"search\s+(?P<query>.+)"),
      usage="파이게임 튜토리얼 검색해", native=True)
def t_search_web(w: World, a, query="", **_):
    q = str(query or "").strip()
    if not q:
        return ToolResult(False, "검색어가 필요해요.")
    try:
        html = _http_get("https://html.duckduckgo.com/html/?q=" + __import__("urllib.parse", fromlist=["quote"]).quote(q))
    except Exception as e:                                     # noqa: BLE001
        return ToolResult(False, f"검색 실패: {e}")
    rows = []
    for m in re.finditer(r'<a[^>]+class="result__a"[^>]+href="([^"]+)"[^>]*>(.*?)</a>', html, re.S):
        link, title = m.group(1), _text_of(m.group(2))
        if link.startswith("//duckduckgo.com/l/?uddg="):
            import urllib.parse as up
            link = up.unquote(link.split("uddg=")[1].split("&")[0])
        rows.append(f"· {title[:70]}\n  {link[:110]}")
        if len(rows) >= 6:
            break
    if not rows:
        return ToolResult(True, f"'{q}' 검색 결과를 못 찾았어요.")
    _say(a, f"'{q}' 검색 결과 {len(rows)}건 찾았어요.")
    return ToolResult(True, _clip(f"'{q}' 검색 결과\n" + "\n".join(rows)), {"count": len(rows)})


@tool("browse_page", "웹", "헤드리스 브라우저로 페이지를 실제로 열어 본다",
      [Param("url", "str", "주소", True), Param("chars", "int", "가져올 글자 수", False, 800)],
      triggers=(r"브라우저로\s*(?P<url>https?://\S+)", r"헤들리스\s*(?P<url>https?://\S+)"),
      usage="브라우저로 https://news.ycombinator.com 열어봐", native=True)
def t_browse_page(w: World, a, url="", chars=800, **_):
    if not re.match(r"^https?://", url or ""):
        return ToolResult(False, "http(s) 주소가 필요해요.")
    ch = _chrome()
    if ch:
        code, out = _run([ch, "--headless=new", "--no-sandbox", "--disable-gpu",
                          "--virtual-time-budget=6000", "--dump-dom", url], timeout=60)
        if code == 0 and out.strip():
            txt = _text_of(out)
            _say(a, "헤드리스 브라우저로 열었어요.")
            return ToolResult(True, _clip(f"[headless] {url}\n{txt}", int(chars or 800)),
                              {"engine": "chrome"})
    try:
        txt = _text_of(_http_get(url))
    except Exception as e:                                     # noqa: BLE001
        return ToolResult(False, f"페이지 열기 실패: {e}")
    return ToolResult(True, _clip(f"[http] {url}\n{txt}", int(chars or 800)), {"engine": "http"})


@tool("screenshot_url", "웹", "페이지 스크린샷을 찍어 파일로 저장",
      [Param("url", "str", "주소", True), Param("name", "str", "저장 이름", False, "shot")],
      triggers=(r"(?:스크린샷|캡처)\s*(?P<url>https?://\S+)", r"(?P<url>https?://\S+)\s*(?:스크린샷|캡처)"),
      usage="https://example.com 스크린샷 찍어", native=True)
def t_screenshot_url(w: World, a, url="", name="shot", **_):
    if not re.match(r"^https?://", url or ""):
        return ToolResult(False, "http(s) 주소가 필요해요.")
    ch = _chrome()
    if not ch:
        return ToolResult(False, "크롬이 없어 스크린샷을 못 찍어요.")
    out_dir = WORKSPACE / "shots"
    out_dir.mkdir(parents=True, exist_ok=True)
    safe = re.sub(r"[^\w.-]", "_", str(name or "shot"))[:40]
    fn = out_dir / f"{safe}_{int(time.time())}.png"
    code, out = _run([ch, "--headless=new", "--no-sandbox", "--disable-gpu", "--hide-scrollbars",
                      "--window-size=1280,800", f"--screenshot={fn}", url], timeout=70)
    if not fn.exists():
        return ToolResult(False, f"스크린샷 실패: {_clip(out, 200)}")
    _say(a, "스크린샷 저장했어요 📸")
    return ToolResult(True, f"스크린샷 저장: {fn}", {"path": str(fn)})


@tool("extract_links", "웹", "페이지의 링크를 뽑아낸다",
      [Param("url", "str", "주소", True)],
      triggers=(r"(?:링크|link)\s*(?:뽑|추출|모아)",),
      usage="https://example.com 링크 뽑아줘", native=True)
def t_extract_links(w: World, a, url="", **_):
    if not re.match(r"^https?://", url or ""):
        return ToolResult(False, "http(s) 주소가 필요해요.")
    try:
        html = _http_get(url)
    except Exception as e:                                     # noqa: BLE001
        return ToolResult(False, f"가져오기 실패: {e}")
    links = []
    for m in re.finditer(r'<a[^>]+href="([^"#]+)"[^>]*>(.*?)</a>', html, re.S | re.I):
        href, label = m.group(1), _text_of(m.group(2))[:60]
        if href.startswith("/"):
            href = url.split("/")[0] + "//" + url.split("/")[2] + href
        links.append(f"{label or '(제목없음)'} → {href}")
        if len(links) >= 25:
            break
    return ToolResult(True, _clip(f"{len(links)}개 링크\n" + "\n".join(links)))


# ==========================================================================
# 실행 (5) -- 명령어 / 파이썬 / pip / pytest / 환경
# ==========================================================================
@tool("run_command", "실행", "셸 명령을 실제로 실행한다",
      [Param("cmd", "str", "명령어", True), Param("timeout", "int", "제한 초", False, 40)],
      triggers=(r"(?:명령어?|터미널|셸)\s*(?:실행|돌려)\s*[:：]?\s*(?P<cmd>.+)", r"^\s*(?P<cmd>(?:ls|pwd|cat|echo|python|pip|git)\b.*)"),
      usage="명령어 실행: ls -la", native=True)
def t_run_command(w: World, a, cmd="", timeout=40, **_):
    cmd = str(cmd or "").strip()
    if not cmd:
        return ToolResult(False, "실행할 명령어가 없어요.")
    t0 = time.time()
    code, out = _run(cmd, timeout=max(3, min(int(timeout or 40), 300)))
    ms = (time.time() - t0) * 1000
    log = _log(a, "command", f"$ {cmd}\n\n{out}")
    head = f"$ {cmd}\n(exit {code} · {ms:.0f}ms)\n"
    _say(a, ("명령 실행 완료" if code == 0 else f"명령 실패(exit {code})"))
    return ToolResult(code == 0, _clip(head + out), {"exit": code, "log": str(log)})


@tool("run_python", "실행", "파이썬 코드를 실제로 실행한다 (파일 IO 가능)",
      [Param("code", "str", "실행할 코드", True), Param("timeout", "int", "제한 초", False, 60)],
      triggers=(r"파이썬(?:으로)?\s*(?:실행|돌려)\s*[:：]?\s*(?P<code>.+)", r"python\s+run\s*[:：]\s*(?P<code>.+)"),
      usage="파이썬 실행: print(sum(range(10)))", native=True)
def t_run_python(w: World, a, code="", timeout=60, **_):
    code = str(code or "").strip()
    if not code:
        return ToolResult(False, "실행할 코드가 없어요.")
    d = WORKSPACE / ".runs"
    d.mkdir(parents=True, exist_ok=True)
    f = d / f"run_{int(time.time() * 1000) % 1000000}.py"
    try:
        f.write_text(code, encoding="utf-8")
    except Exception as e:                                     # noqa: BLE001
        return ToolResult(False, f"코드 저장 실패: {e}")
    code_rc, out = _run([sys.executable, str(f)], timeout=max(5, min(int(timeout or 60), 600)))
    _say(a, "파이썬 코드 실행 완료" if code_rc == 0 else f"파이썬 오류(exit {code_rc})")
    return ToolResult(code_rc == 0, _clip(f"[python exit {code_rc}]\n{out}"),
                      {"file": str(f), "exit": code_rc})


@tool("pip_install", "실행", "pip 으로 패키지를 설치한다",
      [Param("package", "str", "패키지 이름", True)],
      triggers=(r"(?:pip|패키지)\s*(?:설치|인스톨)\s*[:：]?\s*(?P<package>[\w.\-=<>]+)",),
      usage="pip 설치 requests", native=True)
def t_pip_install(w: World, a, package="", **_):
    pkg = str(package or "").strip()
    if not re.match(r"^[\w.\-=<>\[\],]+$", pkg):
        return ToolResult(False, "패키지 이름이 올바르지 않아요.")
    code, out = _run([sys.executable, "-m", "pip", "install", pkg], timeout=300)
    _say(a, f"{pkg} 설치 {'완료' if code == 0 else '실패'}")
    tail = out.strip().splitlines()[-4:]
    return ToolResult(code == 0, _clip(f"pip install {pkg} (exit {code})\n" + "\n".join(tail)),
                      {"exit": code})


@tool("run_pytest", "실행", "pytest 를 돌린다",
      [Param("path", "str", "테스트 경로", False, ".")],
      triggers=(r"(?:pytest|유닛\s*테스트)\s*(?:돌려|실행)?",),
      usage="pytest 돌려", native=True)
def t_run_pytest(w: World, a, path=".", **_):
    code, out = _run([sys.executable, "-m", "pytest", "-q", str(_p(path))], timeout=300)
    _say(a, "pytest 완료" if code == 0 else "pytest 실패")
    return ToolResult(code == 0, _clip(f"pytest (exit {code})\n{out}"), {"exit": code})


@tool("env_info", "실행", "파이썬/OS/작업폴더 정보",
      [],
      triggers=(r"(?:환경|버전)\s*(?:정보|알려)", r"python\s*(?:버전|version)"),
      usage="환경 정보 알려줘", native=True)
def t_env_info(w: World, a, **_):
    import platform
    return ToolResult(True,
                      f"{platform.system()} {platform.release()} · Python {platform.python_version()} · "
                      f"{os.cpu_count()}코어\n작업폴더: {WORKSPACE}")


# ==========================================================================
# Git (3)
# ==========================================================================
@tool("git_status", "깃", "현재 저장소 상태",
      [Param("path", "str", "저장소 경로", False, ".")],
      triggers=(r"git\s*(?:상태|status)", r"깃\s*상태"),
      usage="git 상태 보여줘", native=True)
def t_git_status(w: World, a, path=".", **_):
    code, out = _run(["git", "status", "--short", "--branch"], cwd=_p(path), timeout=30)
    return ToolResult(code == 0, _clip(f"git status\n{out or '(변경 없음)'}"))


@tool("git_diff", "깃", "변경 내용(diff) 확인",
      [Param("path", "str", "저장소 경로", False, ".")],
      triggers=(r"git\s*diff", r"깃\s*(?:변경|diff)"),
      usage="git diff 보여줘", native=True)
def t_git_diff(w: World, a, path=".", **_):
    code, out = _run(["git", "diff", "--stat"], cwd=_p(path), timeout=30)
    return ToolResult(code == 0, _clip(f"git diff --stat\n{out or '(변경 없음)'}"))


@tool("git_commit", "깃", "변경을 커밋한다",
      [Param("message", "str", "커밋 메시지", True), Param("path", "str", "저장소 경로", False, ".")],
      triggers=(r"커밋\s*[:：]?\s*(?P<message>.+)", r"git\s*commit\s+(?P<message>.+)"),
      usage="커밋: 도구 40개 추가", native=True)
def t_git_commit(w: World, a, message="", path=".", **_):
    msg = str(message or "").strip() or "update"
    repo = _p(path)
    _run(["git", "add", "-A"], cwd=repo, timeout=60)
    code, out = _run(["git", "commit", "-m", msg], cwd=repo, timeout=60)
    _say(a, "커밋 완료" if code == 0 else "커밋 실패")
    return ToolResult(code == 0, _clip(f"git commit: {msg}\n{out}"), {"exit": code})


# ==========================================================================
# 팀 / 병렬 작업 (7)
# ==========================================================================
@tool("assign_to_agent", "팀", "특정 직원에게 일을 배정한다 (병렬 처리)",
      [Param("agent", "str", "직원 이름", True), Param("title", "str", "업무", True),
       Param("priority", "enum", "우선순위", False, "보통", ("낮음", "보통", "높음", "긴급"))],
      triggers=(r"(?P<agent>[\w가-힣]+)\s*(?:에게|한테)\s*(?P<title>.+?)\s*(?:배정|할당|맡겨|시키)",),
      usage="서연에게 '로그인 화면 QA' 배정해", native=True)
def t_assign_to_agent(w: World, a, agent="", title="", priority="보통", **_):
    tgt = _ag(w, agent, None)
    if tgt is None:
        return ToolResult(False, f"'{agent}' 직원을 찾지 못했어요.")
    task = {"id": w._task_no, "title": str(title or "새 업무")[:60], "priority": priority,
            "owner": tgt.name, "done": False, "by": a.name}
    w._task_no += 1
    w.tasks.append(task)
    tgt.assign_task(task)
    _say(a, f"{tgt.name}님, '{task['title']}' 부탁드려요.")
    _say(tgt, f"네, {task['title']} 맡을게요.")
    return ToolResult(True, f"{tgt.name} ← #{task['id']} {task['title']} ({priority})",
                      {"task": task})


@tool("team_workload", "팀", "직원별 진행 중 업무 수",
      [],
      triggers=(r"(?:업무량|워크로드|누가\s*바쁜)",),
      usage="업무량 보여줘", native=True)
def t_team_workload(w: World, a, **_):
    rows = []
    for ag in w.agents:
        mine = [t for t in w.tasks if t.get("owner") == ag.name and not t.get("done")]
        rows.append(f"{ag.name}({ag.role}): {len(mine)}건")
    return ToolResult(True, _clip("팀 업무량\n" + "\n".join(rows)))


@tool("broadcast_task", "팀", "여러 직원에게 같은 업무를 동시에 배정",
      [Param("title", "str", "업무", True), Param("count", "int", "인원", False, 2)],
      triggers=(r"(?P<title>.+?)\s*(?:전원|모두|다같이)\s*(?:배정|할당)",),
      usage="'코드 리뷰' 모두에게 배정해", native=True)
def t_broadcast_task(w: World, a, title="", count=2, **_):
    n = max(1, min(int(count or 2), len(w.agents)))
    picked = w.agents[:n]
    ids = []
    for ag in picked:
        task = {"id": w._task_no, "title": str(title or "공동 업무")[:60], "priority": "보통",
                "owner": ag.name, "done": False, "by": a.name}
        w._task_no += 1
        w.tasks.append(task)
        ag.assign_task(task)
        ids.append(f"#{task['id']} {ag.name}")
    w.notify(f"공동 업무 배정: {title}", 5)
    return ToolResult(True, f"{n}명에게 동시 배정: " + ", ".join(ids))


@tool("spawn_agent", "팀", "새 직원을 사무실에 추가한다",
      [Param("name", "str", "이름", True), Param("role", "str", "직책", False)],
      triggers=(r"(?P<name>[\w가-힣]{1,10})\s*(?:라는)?\s*(?:직원|동료|에이전트)\s*(?:추가|뽑아|입사)",),
      usage="'수민' 이라는 직원 추가해", native=True)
def t_spawn_agent(w: World, a, name="", role="", **_):
    if not name:
        return ToolResult(False, "이름이 필요해요.")
    fn = getattr(w, "on_spawn", None)
    if fn is None:
        return ToolResult(False, "지금은 직원을 추가할 수 없어요(사무실이 준비되지 않음).")
    ag = fn(str(name)[:10], str(role or ""))
    if ag is None:
        return ToolResult(False, "직원 추가에 실패했어요.")
    _say(a, f"{ag.name}님 어서 오세요!")
    return ToolResult(True, f"{ag.name}({ag.role}) 입사 완료 · 현재 {len(w.agents)}명")


@tool("set_agent_role", "팀", "직원의 직책을 바꾼다",
      [Param("agent", "str", "직원", True), Param("role", "str", "새 직책", True)],
      triggers=(r"(?P<agent>[\w가-힣]+)\s*(?:직책|직업|롤)\s*(?:을|를)?\s*(?P<role>[\w가-힣 ]+)\s*(?:로|으로)\s*변경",),
      usage="도윤 직책을 보안 엔지니어로 변경", native=True)
def t_set_agent_role(w: World, a, agent="", role="", **_):
    tgt = _ag(w, agent, None)
    if tgt is None:
        return ToolResult(False, f"'{agent}' 직원을 찾지 못했어요.")
    import custom
    names = [r[0] for r in custom.ROLES]
    new = str(role or "").strip()
    if new not in names:
        cand = [n for n in names if new and new in n]
        if not cand:
            return ToolResult(False, f"'{new}' 직책이 없어요. 예: {', '.join(names[:6])} …")
        new = cand[0]
    tgt.look["role"] = names.index(new)   # role 은 읽기 전용 property
    return ToolResult(True, f"{tgt.name} → {new}")


@tool("pause_agent", "팀", "직원을 잠시 쉬게 한다",
      [Param("agent", "str", "직원", True)],
      triggers=(r"(?P<agent>[\w가-힣]+)\s*(?:쉬게|일\s*멈춰|휴가)",),
      usage="지호 쉬게 해", native=True)
def t_pause_agent(w: World, a, agent="", **_):
    tgt = _ag(w, agent, None)
    if tgt is None:
        return ToolResult(False, f"'{agent}' 직원을 찾지 못했어요.")
    tgt.paused = True
    tgt.set_state("휴식")
    return ToolResult(True, f"{tgt.name} 업무 일시정지")


@tool("resume_agent", "팀", "쉬던 직원을 다시 일하게 한다",
      [Param("agent", "str", "직원", True)],
      triggers=(r"(?P<agent>[\w가-힣]+)\s*(?:복귀|다시\s*일해)",),
      usage="지호 복귀시켜", native=True)
def t_resume_agent(w: World, a, agent="", **_):
    tgt = _ag(w, agent, None)
    if tgt is None:
        return ToolResult(False, f"'{agent}' 직원을 찾지 못했어요.")
    tgt.paused = False
    tgt.set_state("집중")
    return ToolResult(True, f"{tgt.name} 업무 복귀")


# ==========================================================================
# 미리보기 (2)
# ==========================================================================
@tool("preview_html", "미리보기", "HTML 을 만들어 브라우저로 바로 보여준다",
      [Param("html", "str", "HTML 코드", True), Param("name", "str", "파일 이름", False, "preview")],
      triggers=(r"(?:html|페이지)\s*미리보기", r"미리보기\s*[:：]\s*(?P<html>.+)"),
      usage="미리보기: <h1>안녕</h1>", native=True)
def t_preview_html(w: World, a, html="", name="preview", **_):
    import webbrowser
    code = str(html or "")
    if "<" not in code:
        code = f"<!doctype html><meta charset='utf-8'><pre>{code}</pre>"
    d = WORKSPACE / "preview"
    d.mkdir(parents=True, exist_ok=True)
    safe = re.sub(r"[^\w.-]", "_", str(name or "preview"))[:30]
    f = d / f"{safe}.html"
    try:
        f.write_text(code, encoding="utf-8")
    except Exception as e:                                     # noqa: BLE001
        return ToolResult(False, f"저장 실패: {e}")
    opened = False
    try:
        opened = webbrowser.open(f.as_uri())
    except Exception:                                          # noqa: BLE001
        opened = False
    _say(a, "미리보기 열었어요" if opened else "미리보기 파일을 만들었어요")
    return ToolResult(True, f"미리보기: {f}" + ("" if opened else " (브라우저 자동 열기 실패)"),
                      {"path": str(f), "opened": opened})


@tool("preview_file", "미리보기", "이미지/문서 파일을 기본 앱으로 연다",
      [Param("path", "str", "파일 경로", True)],
      triggers=(r"(?P<path>[\w./\-]+\.(?:png|jpg|jpeg|pdf|html))\s*(?:열어|미리보기)",),
      usage="shot.png 열어줘", native=True)
def t_preview_file(w: World, a, path="", **_):
    import webbrowser
    f = _p(path, True)
    if not f.exists():
        return ToolResult(False, f"파일이 없어요: {path}")
    try:
        ok = webbrowser.open(f.as_uri())
    except Exception:                                          # noqa: BLE001
        ok = False
    return ToolResult(True, f"{'열었어요' if ok else '열기 실패'}: {f}")


# ==========================================================================
# 유틸 (2)
# ==========================================================================
@tool("hash_text", "유틸", "문자열 해시(sha256/md5)",
      [Param("text", "str", "대상", True), Param("algo", "enum", "알고리즘", False, "sha256", ("sha256", "md5", "sha1"))],
      triggers=(r"(?:해시|hash)\s*(?P<text>.+)",),
      usage="'hello' 해시 구해", native=True)
def t_hash_text(w: World, a, text="", algo="sha256", **_):
    h = hashlib.new(algo)
    h.update(str(text or "").encode("utf-8"))
    return ToolResult(True, f"{algo}({str(text)[:20]}) = {h.hexdigest()}")


@tool("base64_codec", "유틸", "base64 인코딩/디코딩",
      [Param("text", "str", "대상", True), Param("mode", "enum", "방향", False, "encode", ("encode", "decode"))],
      triggers=(r"base64\s*(?P<mode>인코딩|디코딩|encode|decode)\s*[:：]?\s*(?P<text>.+)",),
      usage="base64 인코딩: hello", native=True)
def t_base64_codec(w: World, a, text="", mode="encode", **_):
    try:
        if mode in ("decode", "디코딩"):
            return ToolResult(True, base64.b64decode(str(text)).decode("utf-8", "replace"))
        return ToolResult(True, base64.b64encode(str(text).encode("utf-8")).decode())
    except Exception as e:                                     # noqa: BLE001
        return ToolResult(False, f"변환 실패: {e}")
