"""tools_extra — 실제 명령을 실행하는 도구 50종.

모든 도구는 셸 명령 하나로 끝난다(모의 응답 없음). 명령이 없거나 권한이 없으면
그 사실을 그대로 돌려준다. 앱(APK)에서도 같은 표를 쓰므로 Tools.java 를
tools/gen_tools_java.py 로 생성한다.
"""
from __future__ import annotations

import asyncio
import os
import shlex
from typing import Any, Dict, List

TIMEOUT = 40


def _q(v: Any, default: str = "") -> str:
    s = "" if v is None else str(v)
    s = s.strip()
    if s in ("", "값", "예", "선택", "없음", "none", "null", "-", "예시"):
        s = default
    return shlex.quote(s)


# (이름, 설명, 명령 템플릿, [(인자, 기본값, 설명)])
TOOLS: List[Dict[str, Any]] = [
    # ── 시스템 ──────────────────────────────────────────
    {"name": "sys_pwd", "desc": "현재 작업 폴더", "cmd": "pwd", "args": []},
    {"name": "sys_ls", "desc": "폴더 목록 보기", "cmd": "ls -la {path}", "args": [["path", ".", "폴더 경로"]]},
    {"name": "sys_tree", "desc": "하위 폴더 구조", "cmd": "find {path} -maxdepth 3 -print | head -120", "args": [["path", ".", "폴더 경로"]]},
    {"name": "sys_disk", "desc": "디스크 여유 공간", "cmd": "df -h", "args": []},
    {"name": "sys_mem", "desc": "메모리 사용량", "cmd": "cat /proc/meminfo | head -8", "args": []},
    {"name": "sys_cpu", "desc": "CPU 정보", "cmd": "nproc && cat /proc/cpuinfo | grep -m1 'model name'", "args": []},
    {"name": "sys_uptime", "desc": "가동 시간", "cmd": "uptime", "args": []},
    {"name": "sys_whoami", "desc": "현재 사용자", "cmd": "id", "args": []},
    {"name": "sys_env", "desc": "환경 변수", "cmd": "env | sort | head -40", "args": []},
    {"name": "sys_date", "desc": "현재 시각", "cmd": "date '+%Y-%m-%d %H:%M:%S %Z'", "args": []},
    # ── 파일 ────────────────────────────────────────────
    {"name": "file_find", "desc": "이름으로 파일 찾기", "cmd": "find {path} -name {pattern} | head -60",
     "args": [["path", ".", "폴더"], ["pattern", "*", "이름 패턴(예: *.py)"]]},
    {"name": "file_grep", "desc": "내용으로 검색", "cmd": "grep -rn --color=never {text} {path} | head -60",
     "args": [["text", "TODO", "찾을 문자열"], ["path", ".", "폴더"]]},
    {"name": "file_head", "desc": "앞부분 보기", "cmd": "head -n {lines} {file}",
     "args": [["file", "", "파일 경로"], ["lines", "20", "줄 수"]]},
    {"name": "file_tail", "desc": "뒷부분 보기", "cmd": "tail -n {lines} {file}",
     "args": [["file", "", "파일 경로"], ["lines", "20", "줄 수"]]},
    {"name": "file_wc", "desc": "줄·단어·글자 수", "cmd": "wc -l -w -c {file}", "args": [["file", "", "파일"]]},
    {"name": "file_stat", "desc": "파일 정보", "cmd": "stat {file}", "args": [["file", "", "파일"]]},
    {"name": "file_hash", "desc": "체크섬", "cmd": "sha256sum {file}", "args": [["file", "", "파일"]]},
    {"name": "file_type", "desc": "파일 형식 판별", "cmd": "file {file}", "args": [["file", "", "파일"]]},
    {"name": "file_tar", "desc": "폴더 압축", "cmd": "tar -czf {out} {path}",
     "args": [["path", "", "압축할 폴더"], ["out", "backup.tar.gz", "결과 파일"]]},
    {"name": "file_untar", "desc": "압축 풀기", "cmd": "tar -xzf {file} -C {dest}",
     "args": [["file", "", "압축 파일"], ["dest", ".", "풀 위치"]]},
    {"name": "file_mkdir", "desc": "폴더 만들기", "cmd": "mkdir -p {path}", "args": [["path", "", "폴더"]]},
    {"name": "file_copy", "desc": "복사", "cmd": "cp -r {src} {dst}", "args": [["src", "", "원본"], ["dst", "", "대상"]]},
    {"name": "file_move", "desc": "이동·이름변경", "cmd": "mv {src} {dst}", "args": [["src", "", "원본"], ["dst", "", "대상"]]},
    {"name": "file_remove", "desc": "삭제", "cmd": "rm -rf {path}", "args": [["path", "", "경로"]]},
    {"name": "file_chmod", "desc": "권한 변경", "cmd": "chmod {mode} {path}",
     "args": [["path", "", "경로"], ["mode", "644", "권한(예: 755)"]]},
    {"name": "file_touch", "desc": "빈 파일 만들기", "cmd": "touch {path}", "args": [["path", "", "경로"]]},
    {"name": "file_write", "desc": "파일 쓰기(덮어쓰기)", "cmd": "printf '%s' {text} > {path}",
     "args": [["path", "", "경로"], ["text", "", "내용"]]},
    {"name": "file_append", "desc": "파일 뒤에 추가", "cmd": "printf '%s\\n' {text} >> {path}",
     "args": [["path", "", "경로"], ["text", "", "내용"]]},
    {"name": "file_replace", "desc": "문자열 바꾸기", "cmd": "sed -i 's/{from}/{to}/g' {path}",
     "args": [["path", "", "경로"], ["from", "", "찾을 문자열"], ["to", "", "바꿀 문자열"]]},
    {"name": "file_sort_unique", "desc": "정렬 후 중복 제거", "cmd": "sort {file} | uniq", "args": [["file", "", "파일"]]},
    {"name": "file_du", "desc": "폴더 용량", "cmd": "du -sh {path}", "args": [["path", ".", "폴더"]]},
    {"name": "file_diff", "desc": "두 파일 비교", "cmd": "diff -u {a} {b}", "args": [["a", "", "파일1"], ["b", "", "파일2"]]},
    # ── git ─────────────────────────────────────────────
    {"name": "git_status", "desc": "변경 상태", "cmd": "git status --short --branch", "args": [["path", ".", "저장소"]]},
    {"name": "git_log", "desc": "최근 커밋", "cmd": "git log --oneline -n {n}", "args": [["path", ".", "저장소"], ["n", "10", "개수"]]},
    {"name": "git_diff", "desc": "변경 내용", "cmd": "git diff --stat && git diff | head -80", "args": [["path", ".", "저장소"]]},
    {"name": "git_branches", "desc": "브랜치 목록", "cmd": "git branch -a", "args": [["path", ".", "저장소"]]},
    {"name": "git_commit", "desc": "스테이징 후 커밋", "cmd": "git add -A && git commit -m {msg}",
     "args": [["path", ".", "저장소"], ["msg", "update", "커밋 메시지"]]},
    {"name": "git_checkout", "desc": "브랜치 이동·생성", "cmd": "git checkout {branch}", "args": [["path", ".", "저장소"], ["branch", "", "브랜치"]]},
    {"name": "git_stash", "desc": "변경 임시 보관", "cmd": "git stash push -u -m {msg}", "args": [["path", ".", "저장소"], ["msg", "wip", "메모"]]},
    {"name": "git_remote", "desc": "원격 저장소", "cmd": "git remote -v", "args": [["path", ".", "저장소"]]},
    {"name": "git_pull", "desc": "원격 변경 받기", "cmd": "git pull --ff-only", "args": [["path", ".", "저장소"]]},
    {"name": "git_push", "desc": "원격에 올리기", "cmd": "git push", "args": [["path", ".", "저장소"]]},
    # ── 실행·빌드 ───────────────────────────────────────
    {"name": "run_python", "desc": "파이썬 코드 실행", "cmd": "python3 -c {code}", "args": [["code", "print(1+1)", "코드"]]},
    {"name": "run_pip_list", "desc": "설치된 패키지", "cmd": "python3 -m pip list 2>/dev/null | head -40", "args": []},
    {"name": "run_node", "desc": "자바스크립트 실행", "cmd": "node -e {code}", "args": [["code", "console.log(1+1)", "코드"]]},
    {"name": "run_npm_install", "desc": "npm 설치", "cmd": "npm install --no-audit --no-fund", "args": [["path", ".", "프로젝트"]]},
    {"name": "run_pytest", "desc": "테스트 실행", "cmd": "python3 -m pytest -q 2>&1 | tail -30", "args": [["path", ".", "프로젝트"]]},
    {"name": "run_make", "desc": "make 빌드", "cmd": "make", "args": [["path", ".", "프로젝트"]]},
    {"name": "run_pybuild", "desc": "파이썬 패키지 빌드", "cmd": "python3 -m build 2>&1 | tail -20", "args": [["path", ".", "프로젝트"]]},
    # ── 네트워크 ────────────────────────────────────────
    {"name": "net_http_get", "desc": "HTTP GET", "cmd": "curl -sS -m 20 -o /dev/null -w 'HTTP %{http_code} %{time_total}s\\n' {url}", "args": [["url", "https://example.com", "주소"]]},
    {"name": "net_http_body", "desc": "HTTP 본문 보기", "cmd": "curl -sS -m 20 {url} | head -60", "args": [["url", "https://example.com", "주소"]]},
    {"name": "net_dns", "desc": "DNS 조회", "cmd": "getent hosts {host} || nslookup {host}", "args": [["host", "example.com", "호스트"]]},
    {"name": "net_port", "desc": "포트 열림 확인", "cmd": "curl -sS -m 5 -o /dev/null -w 'HTTP %{http_code}\\n' http://{host}:{port}/ || echo '연결 실패'",
     "args": [["host", "127.0.0.1", "호스트"], ["port", "80", "포트"]]},
    {"name": "net_ping", "desc": "핑", "cmd": "ping -c 3 -W 2 {host} 2>&1 | tail -6", "args": [["host", "1.1.1.1", "호스트"]]},
]

assert len(TOOLS) >= 50, len(TOOLS)


def build_command(name: str, args: Dict[str, Any] | None) -> str:
    """도구 이름과 인자로 실제 실행할 셸 명령을 만든다."""
    tool = next((t for t in TOOLS if t["name"] == name), None)
    if tool is None:
        raise KeyError("알 수 없는 도구: %s" % name)
    args = args or {}
    cmd = tool["cmd"]
    # format() 대신 인자 자리만 직접 치환한다 — curl 의 %{http_code} 같은 표기를 건드리지 않기 위해
    for arg, default, _desc in tool["args"]:
        cmd = cmd.replace("{" + arg + "}", _q(args.get(arg), default))
    return cmd


async def run_tool(name: str, args: Dict[str, Any] | None, cwd: str | None = None) -> Dict[str, Any]:
    """도구를 실제로 실행하고 출력·종료 코드를 돌려준다."""
    try:
        cmd = build_command(name, args)
    except KeyError as exc:
        return {"ok": False, "error": str(exc)}
    work = cwd if cwd and os.path.isdir(cwd) else None
    try:
        proc = await asyncio.create_subprocess_shell(
            cmd, cwd=work, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
            env={**os.environ, "PYTHONIOENCODING": "utf-8", "GIT_PAGER": "cat"},
        )
        out, _ = await asyncio.wait_for(proc.communicate(), timeout=TIMEOUT)
        text = (out or b"").decode("utf-8", "replace")
        return {"ok": proc.returncode == 0, "cmd": cmd, "code": proc.returncode, "output": text[-8000:]}
    except asyncio.TimeoutError:
        return {"ok": False, "cmd": cmd, "error": "%d초 안에 끝나지 않았습니다" % TIMEOUT}
    except Exception as exc:  # 실행 파일이 없는 경우 등
        return {"ok": False, "cmd": cmd, "error": "%s: %s" % (type(exc).__name__, exc)}


def catalog() -> List[Dict[str, Any]]:
    """도구 목록(이름·설명·인자)."""
    return [{"name": t["name"], "desc": t["desc"], "cmd": t["cmd"],
             "args": [{"name": a[0], "default": a[1], "desc": a[2]} for a in t["args"]]} for t in TOOLS]
