@echo off
chcp 65001 >nul
cd /d "%~dp0"

set PY_EXE=python
if exist ".venv\Scripts\python.exe" (
    set PY_EXE=.venv\Scripts\python.exe
)

echo ==================================================
echo ゲームテキスト OCR 読み上げツール - ビルド
echo ==================================================

"%PY_EXE%" -m PyInstaller --noconfirm --onedir --windowed ^
    --name "GameTextOCRReader" ^
    --collect-all "mss" ^
    --hidden-import "PIL._tkinter_finder" ^
    main.py

if errorlevel 1 (
    echo [エラー] ビルドに失敗しました。
    pause
    exit /b 1
)

if exist "config.json" (
    copy /Y "config.json" "dist\GameTextOCRReader\config.json" >nul
)

echo.
echo [完了] ビルドが完了しました。
echo 出力先: dist\GameTextOCRReader\GameTextOCRReader.exe
pause