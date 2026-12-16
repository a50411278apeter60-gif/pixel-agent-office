@echo off
chcp 65001 >nul
title Pixel Agent Office - EXE build
echo ============================================
echo  Pixel Agent Office : Windows EXE build
echo ============================================
where python >nul 2>nul || (echo [!] Python 이 설치되어 있지 않습니다. python.org 에서 설치 후 다시 실행하세요. & pause & exit /b 1)
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pip install --upgrade pyinstaller
echo.
echo [1/2] 빌드 중...
python -m PyInstaller --noconfirm --clean pixel_agent_office.spec
if errorlevel 1 (echo [!] 빌드 실패 & pause & exit /b 1)
echo.
echo [2/2] 완료!  dist\pixel_agent_office.exe
echo.
start "" explorer "dist"
pause
