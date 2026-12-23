@echo off
chcp 65001 >nul
title Tram Phan Tich YouTube - localhost:8000
cd /d "%~dp0"

if not exist "venv\Scripts\python.exe" (
  echo [1/2] Tao moi truong ao venv...
  python -m venv venv
  echo [2/2] Cai thu vien...
  venv\Scripts\python.exe -m pip install -r requirements.txt
)

echo Dang khoi dong server tai http://localhost:8000 ...
start "" /b cmd /c "timeout /t 3 >nul & start http://localhost:8000"
venv\Scripts\python.exe server.py
pause
