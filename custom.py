"""
custom.py -- 캐릭터 커스터마이징 데이터 (이름/직책/피부/머리/옷/액세서리) + 저장
설정 파일: ~/.pixel_agent_office.json  (없으면 기본값)
"""

from __future__ import annotations

import json
import os

try:
    import paths as _paths
    CONFIG_PATH = str(_paths.LOOKS_PATH)
except Exception:                                              # noqa: BLE001
    CONFIG_PATH = os.path.join(os.path.expanduser("~"), ".pixel_agent_office.json")

# ---- 팔레트 (웹 버전과 동일한 색) ----
SKIN = [(240, 205, 170), (226, 186, 148), (196, 148, 110), (150, 106, 78)]
SKIN_NAMES = ["밝은 살구", "살구", "구릿빛", "다크"]

HAIR = [(46, 38, 40), (92, 60, 40), (168, 118, 60), (206, 176, 120), (60, 70, 96), (196, 96, 120)]
HAIR_NAMES = ["검정", "갈색", "금발", "백발", "남색", "핑크"]

SHIRT = [
    (86, 132, 196), (196, 92, 96), (110, 178, 130), (196, 156, 84),
    (150, 110, 190), (90, 176, 190), (222, 226, 232), (70, 74, 92),
]
SHIRT_NAMES = ["파랑", "빨강", "초록", "노랑", "보라", "청록", "흰색", "차콜"]

ACC = [0, 1, 2, 3, 4, 5]  # 없음/안경/헤드폰/모자/마스크/선글라스
ACC_NAMES = ["없음", "안경", "헤드폰", "모자", "마스크", "선글라스"]

HAIR_STYLE = [0, 1, 2, 3, 4, 5]
HAIR_STYLE_NAMES = ["짧은 머리", "긴 머리", "포니테일", "번 헤어", "삐죽 머리", "곱슬"]

OUTFIT = [0, 1, 2, 3]
OUTFIT_NAMES = ["반팔 티", "후디", "셔츠+넥타이", "재킷"]

ROLES = [
    ("백엔드 엔지니어", "차분하고 논리적이며 버그 얘기를 좋아한다"),
    ("프론트엔드 엔지니어", "밝고 수다스럽고 UI 디테일에 집착한다"),
    ("PM", "정리하는 걸 좋아하고 일정 얘기를 자주 한다"),
    ("데이터 분석가", "숫자와 지표로 말하는 걸 좋아한다"),
    ("QA 엔지니어", "엣지케이스를 집요하게 파고든다"),
    ("디자이너", "색과 여백에 민감하다"),
    ("DevOps", "배포와 모니터링을 사랑한다"),
    ("인턴", "열정 가득하고 뭐든 물어본다"),
    ("모바일 개발자", "작은 화면과 배터리 얘기를 자주 한다"),
    ("ML 엔지니어", "모델 성능과 데이터 품질을 늘 생각한다"),
    ("보안 엔지니어", "권한과 로그를 먼저 확인한다"),
    ("마케터", "문장과 지표로 사람을 움직이려 한다"),
    ("HR 매니저", "사람의 컨디션과 성장을 챙긴다"),
    ("테크니컬 라이터", "문서가 곧 제품이라고 믿는다"),
    ("고객지원", "사용자의 말을 끝까지 듣는다"),
    ("리서처", "근거 자료를 찾아 인용한다"),
    ("영업", "고객의 문제를 먼저 묻는다"),
    ("사운드 디자이너", "소리의 결로 분위기를 만든다"),
    ("상사(팀장)", "지시하고 조율하는 걸 좋아한다. 팀원에게 일을 나눠 맡긴다"),
]
BOSS_ROLE = 18

DEFAULT_LOOKS = [
    {"name": "민준", "role": 0, "skin": 0, "hair": 0, "shirt": 0, "acc": 1, "hair_style": 0, "outfit": 2},
    {"name": "서연", "role": 1, "skin": 1, "hair": 1, "shirt": 1, "acc": 0, "hair_style": 2, "outfit": 0},
    {"name": "지호", "role": 2, "skin": 2, "hair": 4, "shirt": 2, "acc": 2, "hair_style": 4, "outfit": 1},
    {"name": "하늘", "role": 3, "skin": 3, "hair": 5, "shirt": 3, "acc": 0, "hair_style": 1, "outfit": 3},
    {"name": "도윤", "role": 4, "skin": 0, "hair": 2, "shirt": 4, "acc": 5, "hair_style": 5, "outfit": 0},
    {"name": "유나", "role": 5, "skin": 1, "hair": 3, "shirt": 5, "acc": 3, "hair_style": 3, "outfit": 2},
    {"name": "정우", "role": 18, "skin": 2, "hair": 0, "shirt": 7, "acc": 1, "hair_style": 0, "outfit": 3},
]


# 원본 pixel-agents Look{palette, repeat} 이식
PALETTE_HUE = [0, 28, -32, 62, -74, 120, 180]


def repeat_for(palette: int, worn) -> int:
    taken = {(w.get("palette", 0), w.get("repeat", 0)) for w in worn}
    r = 0
    while (palette, r) in taken:
        r += 1
    return r


def shift_color(rgb, dh: float, dl: float = 0.0):
    """RGB 튜플의 색조(hue)·밝기를 이동한다 (원본 ColorValue 방식)."""
    try:
        r, g, b = [max(0.0, min(1.0, v / 255.0)) for v in rgb[:3]]
        mx, mn = max(r, g, b), min(r, g, b)
        l = (mx + mn) / 2
        s = 0.0 if mx == mn else (d / (2 - mx - mn) if l > 0.5 else d / (mx + mn)) if (d := mx - mn) else 0.0
        h = 0.0
        if mx != mn:
            d = mx - mn
            if mx == r:
                h = ((g - b) / d + (6 if g < b else 0)) / 6
            elif mx == g:
                h = ((b - r) / d + 2) / 6
            else:
                h = ((r - g) / d + 4) / 6
        h = ((h + dh / 360.0) % 1.0 + 1.0) % 1.0
        l = max(0.06, min(0.94, l + dl / 100.0))
        q = l * (1 + s) if l < 0.5 else l + s - l * s
        p_ = 2 * l - q

        def f(t):
            t = (t % 1.0 + 1.0) % 1.0
            if t < 1 / 6:
                return p_ + (q - p_) * 6 * t
            if t < 0.5:
                return q
            if t < 2 / 3:
                return p_ + (q - p_) * (2 / 3 - t) * 6
            return p_

        return tuple(int(round(255 * v)) for v in (f(h + 1 / 3), f(h), f(h - 1 / 3)))
    except Exception:
        return tuple(rgb[:3])


def clamp_look(d: dict, idx: int) -> dict:
    base = dict(DEFAULT_LOOKS[idx % len(DEFAULT_LOOKS)])
    base.update({k: v for k, v in (d or {}).items() if k in base})
    base["name"] = (str(base["name"]).strip() or f"에이전트{idx + 1}")[:10]
    base["role"] = int(base["role"]) % len(ROLES)
    base["skin"] = int(base["skin"]) % len(SKIN)
    base["hair"] = int(base["hair"]) % len(HAIR)
    base["shirt"] = int(base["shirt"]) % len(SHIRT)
    base["acc"] = int(base["acc"]) % len(ACC)
    base["hair_style"] = int(base.get("hair_style", 0)) % len(HAIR_STYLE)
    base["outfit"] = int(base.get("outfit", 0)) % len(OUTFIT)
    base["palette"] = int(base.get("palette", idx % len(PALETTE_HUE))) % len(PALETTE_HUE)
    base["repeat"] = max(0, int(base.get("repeat", 0)))
    return base


def load(count: int = 5) -> list[dict]:
    looks = [dict(DEFAULT_LOOKS[i % len(DEFAULT_LOOKS)]) for i in range(count)]
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        saved = data.get("looks") or []
        for i in range(count):
            if i < len(saved):
                looks[i] = clamp_look(saved[i], i)
    except Exception:
        pass
    return looks


def save(looks: list[dict]) -> bool:
    try:
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump({"version": 1, "looks": looks}, f, ensure_ascii=False, indent=2)
        return True
    except Exception:
        return False


def reset_file() -> None:
    try:
        if os.path.exists(CONFIG_PATH):
            os.remove(CONFIG_PATH)
    except Exception:
        pass
