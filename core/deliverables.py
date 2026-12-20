"""AI 응답의 코드블록을 project/<번호>-<제목>/ 에 실제 파일로 저장한다(앱 Collab.saveDeliverables 와 동일 규칙)."""
from __future__ import annotations

import re
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROJECT = ROOT / "project"

DEFAULT = {
    "html": "index.html", "css": "style.css", "js": "app.js", "javascript": "app.js",
    "jsx": "App.jsx", "ts": "main.ts", "tsx": "main.tsx", "python": "main.py", "py": "main.py",
    "json": "data.json", "markdown": "README.md", "md": "README.md", "bash": "run.sh",
    "sh": "run.sh", "shell": "run.sh", "sql": "schema.sql", "yml": "config.yml",
    "yaml": "config.yml", "java": "Main.java", "kt": "Main.kt", "xml": "config.xml",
}
EXT = {
    "javascript": "js", "python": "py", "markdown": "md", "bash": "sh", "shell": "sh",
    "typescript": "ts", "yaml": "yml", "text": "txt",
}

BLOCK = re.compile(r"```([A-Za-z0-9_+#.\-]*)[ \t]*\r?\n(.*?)```", re.S)
NAME_IN = re.compile(
    r"^\s*(?:<!--|//|#|/\*)?\s*([A-Za-z0-9_.\-]{1,40}\.(?:html|css|js|jsx|ts|tsx|py|java|kt|json|yml|yaml|md|sh|sql|xml|txt))"
)


def slug(text: str) -> str:
    t = re.sub(r"[^0-9a-z가-힣]+", "-", (text or "").strip().lower())
    t = t.strip("-")[:30]
    return t or "task"


def ext_for(lang: str) -> str:
    l = (lang or "").strip().lower()
    return EXT.get(l, l if 0 < len(l) <= 5 else "txt")


def save(reply: str, title: str, agent: str = "", role: str = "", task_id: int | None = None,
         instruction: str = "") -> dict:
    """응답에서 코드블록을 뽑아 저장하고 목록을 돌려준다."""
    PROJECT.mkdir(parents=True, exist_ok=True)
    num = task_id
    if num is None:
        used = [int(p.name.split("-")[0]) for p in PROJECT.iterdir() if p.is_dir() and p.name.split("-")[0].isdigit()]
        num = (max(used) + 1) if used else 1
    dirname = "%d-%s" % (num, slug(title))
    base = PROJECT / dirname
    base.mkdir(parents=True, exist_ok=True)
    saved: list[str] = []
    counts: dict[str, int] = {}
    for m in BLOCK.finditer(reply or ""):
        ext = ext_for(m.group(1))
        body = m.group(2) or ""
        nm = NAME_IN.match(body)
        name = nm.group(1) if nm else None
        if not name:
            n = counts.get(ext, 0) + 1
            counts[ext] = n
            name = DEFAULT.get(ext, "index." + ext) if n == 1 else "part%d.%s" % (n, ext)
        path = base / name
        k = 2
        while path.exists():
            path = base / ("v%d-%s" % (k, name))
            k += 1
        path.write_text(body, encoding="utf-8")
        saved.append(path.name)
    report = ["# %s" % (title or "업무"), ""]
    if agent:
        report.append("- 담당: %s%s" % (agent, (" (%s)" % role) if role else ""))
    report.append("- 저장 위치: project/%s/" % dirname)
    report.append("- 완료 시각: %s" % time.strftime("%Y-%m-%d %H:%M:%S"))
    if instruction:
        report += ["", "## 지시서", "", instruction]
    report += ["", "## 결과", "", reply or "", "", "## 파일", ""]
    report += ["- " + f for f in saved] if saved else ["- (코드 산출물 없음 — 결과 본문만 저장)"]
    (base / "REPORT.md").write_text("\n".join(report), encoding="utf-8")
    return {"dir": dirname, "files": saved}


def listing() -> list[dict]:
    out: list[dict] = []
    if not PROJECT.exists():
        return out
    for d in sorted(PROJECT.iterdir()):
        if not d.is_dir():
            continue
        files = [{"name": f.name, "size": f.stat().st_size} for f in sorted(d.iterdir()) if f.is_file()]
        out.append({"name": d.name, "files": files})
    return out


def read_file(rel: str) -> str | None:
    if not rel or ".." in rel:
        return None
    p = PROJECT / rel
    if not p.is_file():
        return None
    return p.read_text(encoding="utf-8", errors="replace")[:200000]


def strip_code(text: str) -> str:
    """답변에서 코드블록을 걷어낸 사람 말만 남긴다(파일로 저장한 뒤 말풍선에 원문이 붙지 않게)."""
    import re
    out = re.sub(r"```[A-Za-z0-9_+#.-]*[ \t]*\r?\n.*?```", "", text or "", flags=re.S)
    lines = [ln for ln in out.splitlines() if ln.strip()]
    return "\n".join(lines).strip()
