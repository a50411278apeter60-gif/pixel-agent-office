"""
settings.py -- AI 백엔드 설정 저장 (~/.pixel_agent_office_ai.json)
API 키는 로컬 파일에만 저장되며 외부로 전송되지 않습니다.
"""

from __future__ import annotations

import json
import os

try:
    import paths as _paths
    AI_CONFIG_PATH = str(_paths.AI_PATH)
except Exception:                                              # noqa: BLE001
    AI_CONFIG_PATH = os.path.join(os.path.expanduser("~"), ".pixel_agent_office_ai.json")

# provider id -> 표시 이름 / 기본 모델 / 키 필요 여부
PROVIDERS = [
    ("embedded", "내장 모델 (앱이 직접 실행)", "-", False),
    ("ollama", "Ollama (외부 서버 · 고급)", "llama3.2", False),
    ("lmstudio", "LM Studio (외부 서버 · 고급)", "local-model", False),
    ("llamacpp", "llama.cpp 서버 (외부 · 고급)", "local-model", False),
    ("groq", "Groq (무료 등급)", "llama-3.3-70b-versatile", True),
    ("gemini", "Google Gemini (무료 등급)", "gemini-2.0-flash", True),
    ("openrouter", "OpenRouter (무료 모델)", "meta-llama/llama-3.3-70b-instruct:free", True),
    ("offline", "오프라인 (규칙 기반 대체 응답)", "-", False),
]

PROVIDER_IDS = [p[0] for p in PROVIDERS]


def defaults() -> dict:
    return {
        "provider": "embedded",      # embedded = 앱이 직접 모델을 띄운다
        "local_model": "qwen2.5-1.5b",
        "model": "",                 # 비어 있으면 provider 기본 모델
        "api_key": "",               # Groq/Gemini/OpenRouter 용
        "ollama_url": "http://127.0.0.1:11434",
        "lmstudio_url": "http://127.0.0.1:1234",
        "llamacpp_url": "http://127.0.0.1:8080",
        "timeout": 60,
    }


def load() -> dict:
    cfg = defaults()
    try:
        with open(AI_CONFIG_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            for k in cfg:
                if k in data and data[k] not in (None, ""):
                    cfg[k] = data[k]
    except Exception:
        pass
    # 환경변수 우선
    if os.environ.get("OLLAMA_HOST"):
        cfg["ollama_url"] = os.environ["OLLAMA_HOST"].rstrip("/")
        if not cfg["ollama_url"].startswith("http"):
            cfg["ollama_url"] = "http://" + cfg["ollama_url"]
    for env, key in (("GROQ_API_KEY", "api_key"), ("GEMINI_API_KEY", "api_key"),
                     ("GOOGLE_API_KEY", "api_key"), ("OPENROUTER_API_KEY", "api_key")):
        if os.environ.get(env) and not cfg["api_key"]:
            cfg["api_key"] = os.environ[env]
    if os.environ.get("PIXEL_OFFICE_PROVIDER"):
        cfg["provider"] = os.environ["PIXEL_OFFICE_PROVIDER"]
    if os.environ.get("PIXEL_OFFICE_MODEL"):
        cfg["model"] = os.environ["PIXEL_OFFICE_MODEL"]
    return cfg


def save(cfg: dict) -> bool:
    try:
        with open(AI_CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
        return True
    except Exception:
        return False


def default_model(provider: str) -> str:
    for pid, _, model, _ in PROVIDERS:
        if pid == provider:
            return model
    return ""


def label(provider: str) -> str:
    for pid, name, _, _ in PROVIDERS:
        if pid == provider:
            return name
    return provider


def needs_key(provider: str) -> bool:
    for pid, _, _, nk in PROVIDERS:
        if pid == provider:
            return nk
    return False
