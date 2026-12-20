#!/usr/bin/env bash
# pixel-agents 파이썬 백엔드 실행
set -e
cd "$(dirname "$0")"
python3 -m pip install -q -r requirements.txt 2>/dev/null || true
exec python3 server.py --port "${1:-8760}"
