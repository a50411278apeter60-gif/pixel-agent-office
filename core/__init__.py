"""pixel-agents (Python rewrite) — 원본 core/ 의 데이터 모델을 1:1로 옮긴 패키지."""
from .layout import TileType, ColorValue, PlacedFurniture, Layout
from .characters import Look, repeat_for, PALETTE_HUE, CharacterProfile
from .furniture import FURNITURE_CONDITIONS, FURNITURE, validate_furniture, label_for
from .messages import Msg, server_message, client_message
