"""
paths.py -- 앱이 쓰는 모든 폴더를 한 곳에서 정한다.
=====================================================
원칙: **앱을 나가거나 업데이트해도 데이터가 남는다.**

  <앱 폴더>/data/          대화 기록 · 설정 · 캐릭터 · 모델 · 로그
      models/              GGUF 모델
      runtime/             llama-server 런타임
      state.json           사무실 상태(업무/메모/회의)
      chat_history.json    직원별 대화 기록
      looks.json           캐릭터 설정
      ai.json              AI 백엔드 설정
  <앱 폴더>/project/       도구들이 실제로 쓰는 작업 폴더

앱 폴더가 쓰기 불가(예: Program Files)면 ~/.pixel_agent_office 로 자동 대체한다.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path


def _app_home() -> Path:
    """실행 파일(또는 main.py)이 있는 폴더."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def _writable(d: Path) -> bool:
    try:
        d.mkdir(parents=True, exist_ok=True)
        probe = d / ".write_test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return True
    except Exception:                                          # noqa: BLE001
        return False


APP_HOME = _app_home()
_DATA = APP_HOME / "data"
if not _writable(_DATA):
    APP_HOME = Path(os.path.expanduser("~")) / ".pixel_agent_office"
    _DATA = APP_HOME / "data"
    _writable(_DATA)

DATA_DIR = _DATA
MODEL_DIR = DATA_DIR / "models"
RUNTIME_DIR = DATA_DIR / "runtime"
LOG_DIR = DATA_DIR / "logs"
PROJECT_DIR = APP_HOME / "project"

for _d in (DATA_DIR, MODEL_DIR, RUNTIME_DIR, LOG_DIR, PROJECT_DIR):
    try:
        _d.mkdir(parents=True, exist_ok=True)
    except Exception:                                          # noqa: BLE001
        pass

# 파일 경로들
LOOKS_PATH = DATA_DIR / "looks.json"
AI_PATH = DATA_DIR / "ai.json"
STATE_PATH = DATA_DIR / "state.json"
CHAT_PATH = DATA_DIR / "chat_history.json"
LOG_PATH = LOG_DIR / "llama-server.log"

# 예전 위치(마이그레이션용)
LEGACY = [
    (Path(os.path.expanduser("~")) / ".pixel_agent_office.json", LOOKS_PATH),
    (Path(os.path.expanduser("~")) / ".pixel_agent_office_ai.json", AI_PATH),
    (Path(os.path.expanduser("~")) / ".pixel_agent_office" / "models", MODEL_DIR),
    (Path(os.path.expanduser("~")) / ".pixel_agent_office" / "runtime", RUNTIME_DIR),
]


def migrate() -> list[str]:
    """예전 경로의 파일을 data/ 로 옮긴다. 옮긴 항목 이름을 돌려준다."""
    moved: list[str] = []
    for src, dst in LEGACY:
        try:
            if not src.exists():
                continue
            if dst.exists() and dst.is_dir():
                # 폴더: 안의 파일 단위로 옮긴다
                for f in src.iterdir():
                    t = dst / f.name
                    if not t.exists():
                        f.replace(t)
                        moved.append(f.name)
            elif dst.exists():
                continue
            else:
                dst.parent.mkdir(parents=True, exist_ok=True)
                src.replace(dst)
                moved.append(dst.name)
        except Exception:                                      # noqa: BLE001
            continue
    return moved


def describe() -> str:
    return (f"데이터: {DATA_DIR}\n작업 폴더: {PROJECT_DIR}")
