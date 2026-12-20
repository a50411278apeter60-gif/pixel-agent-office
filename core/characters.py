"""core/characters — 원본 core/src/paletteUtils.ts · characterProfiles.ts 대응.

Look{palette, repeat}: palette 는 캐릭터(스프라이트) 종류, repeat 은 같은 캐릭터의
몇 번째 복제인지. repeat 이 다르면 옷 색이 달라져 두 직원이 같아 보이지 않는다.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable, Any

# 원본의 캐릭터 팔레트를 옷 색조(도) 로 옮긴 값
PALETTE_HUE = [0, 28, -32, 62, -74, 120, 180]
PALETTE_NAMES = ["기본", "노을", "청록", "금색", "보라", "초록", "하늘"]

ROLES = [
    "백엔드 엔지니어", "프론트엔드 엔지니어", "QA 엔지니어", "ML 엔지니어",
    "데이터 분석가", "디자이너", "DevOps 엔지니어", "보안 엔지니어",
    "모바일 엔지니어", "PM", "테크 리드", "문서 담당", "리서처", "인턴",
    "플랫폼 엔지니어", "SRE", "게임 개발자", "자동화 엔지니어", "팀장",
]


@dataclass
class Look:
    palette: int = 0
    repeat: int = 0
    skin: int = 0
    hair: int = 0
    shirt: int = 0
    acc: int = 1
    hair_style: int = 0
    outfit: int = 0

    def to_dict(self) -> dict[str, int]:
        return {
            "palette": self.palette, "repeat": self.repeat, "skin": self.skin, "hair": self.hair,
            "shirt": self.shirt, "acc": self.acc, "hair_style": self.hair_style, "outfit": self.outfit,
        }

    @staticmethod
    def from_dict(d: dict[str, Any] | None) -> "Look":
        d = d or {}
        return Look(
            palette=int(d.get("palette", 0)) % len(PALETTE_HUE),
            repeat=max(0, int(d.get("repeat", 0))),
            skin=int(d.get("skin", 0)) % 6, hair=int(d.get("hair", 0)) % 6,
            shirt=int(d.get("shirt", 0)) % 8, acc=int(d.get("acc", 0)) % 6,
            hair_style=int(d.get("hair_style", 0)) % 6, outfit=int(d.get("outfit", 0)) % 4,
        )


def repeat_for(palette: int, worn: Iterable[Any]) -> int:
    """원본 repeatFor(): 그 팔레트에서 아무도 쓰지 않은 가장 낮은 복제 번호."""
    taken = set()
    for look in worn:
        p = look.get("palette") if isinstance(look, dict) else getattr(look, "palette", None)
        r = look.get("repeat", 0) if isinstance(look, dict) else getattr(look, "repeat", 0)
        if p == palette:
            taken.add(int(r or 0))
    n = 0
    while n in taken:
        n += 1
    return n


@dataclass
class CharacterProfile:
    """원본 characterProfiles.ts 의 캐릭터 프로필."""
    name: str
    role: str
    look: Look = field(default_factory=Look)

    def to_dict(self) -> dict[str, Any]:
        return {"name": self.name, "role": self.role, "look": self.look.to_dict()}

    @staticmethod
    def from_dict(d: dict[str, Any]) -> "CharacterProfile":
        return CharacterProfile(str(d.get("name", "직원")), str(d.get("role", ROLES[0])), Look.from_dict(d.get("look")))
