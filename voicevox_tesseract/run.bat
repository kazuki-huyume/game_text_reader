@echo off
chcp 65001 >nul
cd /d "%~dp0"

if not exist "main.py" (
    echo [エラー] main.py が見つかりません: "%~dp0main.py"
    pause
    exit /b 1
)

if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" main.py
) else (
    python main.py
)

if errorlevel 1 (
    echo.
    echo [エラー] アプリケーションの実行中に問題が発生しました。
    pause
    exit /b 1
)