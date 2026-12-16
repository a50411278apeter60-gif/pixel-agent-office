#!/usr/bin/env bash
set -e
echo "== Pixel Agent Office : Linux/macOS build =="
python3 -m pip install --upgrade pip >/dev/null
python3 -m pip install -r requirements.txt
python3 -m PyInstaller --noconfirm --clean pixel_agent_office.spec
echo "완료: dist/pixel_agent_office"
ls -lh dist/
