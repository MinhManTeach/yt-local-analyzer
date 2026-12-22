@echo off
setlocal
chcp 65001 >nul
title Tram Phan Tich YouTube - Local Server

cd /d "%~dp0"

echo ==================================================
echo   TRAM PHAN TICH YOUTUBE (vidIQ Local Studio)
echo ==================================================
echo.

if not exist "venv\Scripts\python.exe" (
    echo [1/3] Chua co moi truong ao venv. Dang tao moi...
    python -m venv venv
    if errorlevel 1 (
        echo [LOI] Khong tim thay Python. Vui long cai Python 3.10+ truoc!
        pause
        exit /b 1
    )
    echo [2/3] Dang cai dat cac thu vien trong requirements.txt...
    venv\Scripts\pip.exe install -r requirements.txt
    if errorlevel 1 (
        echo [LOI] Cai dat thu vien that bai!
        pause
        exit /b 1
    )
)

netstat -ano | findstr ":8000 " | findstr "LISTENING" >nul
if %errorlevel%==0 (
    echo [THONG BAO] May chu dang chay san tai http://localhost:8000
    start "" "http://localhost:8000"
    timeout /t 3 >nul
    exit /b 0
)

echo [3/3] Dang khoi chay may chu tai http://localhost:8000 ...
echo (Giu cua so nay mo khi su dung. Nhan Ctrl + C de tat may chu)
echo.

start "" /b cmd /c "timeout /t 2 /nobreak >nul && start http://localhost:8000"
venv\Scripts\uvicorn.exe server:app --host 127.0.0.1 --port 8000

pause
