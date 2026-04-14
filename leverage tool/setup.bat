@echo off
echo.
echo ======================================
echo   Leverage Tool - Windows Setup
echo ======================================
echo.

echo [1/5] Creating virtual environment...
python -m venv venv
call venv\Scripts\activate

echo [2/5] Installing Python dependencies...
pip install --upgrade pip -q
pip install -r requirements.txt -q

echo [3/5] Installing Playwright Chromium...
playwright install chromium

echo [4/5] Creating .env from template...
if not exist .env (
    copy .env.example .env
    echo.
    echo   WARNING: Open .env and fill in your values before running!
    echo.
) else (
    echo   .env already exists - skipping
)

echo [5/5] Checking Ollama...
where ollama >nul 2>&1
if %errorlevel% == 0 (
    echo   Ollama found.
    echo   Make sure to pull a model:  ollama pull llama3.2
) else (
    echo   Ollama not found. Download it from: https://ollama.com
    echo   Then run: ollama pull llama3.2
)

echo.
echo ======================================
echo   Setup complete!
echo ======================================
echo.
echo Next steps:
echo   1. Edit .env with your Telegram token, chat ID, and city
echo   2. Start Ollama:   ollama serve
echo   3. Pull a model:   ollama pull llama3.2
echo   4. Set up Opal:    python setup_opal.py
echo   5. Run the system: python main.py
echo.
pause
