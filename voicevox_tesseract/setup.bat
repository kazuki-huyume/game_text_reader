@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo ==================================================
echo ゲームテキスト OCR 読み上げツール - 環境構築
echo ==================================================

where python >nul 2>nul
if errorlevel 1 (
    echo [エラー] Python が見つかりません。Python 3.10 以上をインストールして PATH を通してください。
    pause
    exit /b 1
)

if not exist ".venv" (
    echo 仮想環境 .venv を作成しています...
    python -m venv .venv
    if errorlevel 1 (
        echo [エラー] 仮想環境の作成に失敗しました。
        pause
        exit /b 1
    )
)

echo パッケージをインストールしています...
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install mss pillow numpy pytesseract pyinstaller

if errorlevel 1 (
    echo [エラー] パッケージのインストールに失敗しました。
    pause
    exit /b 1
)

echo.
echo [完了] 環境構築が完了しました。
echo ※ VOICEVOX（または VOICEVOX ENGINE）を起動した状態で実行してください。
echo ※ Tesseract-OCR 本体（および日本語データ jpn.traineddata）のパスと hotkeys 設定も config.json でご確認ください。
pause