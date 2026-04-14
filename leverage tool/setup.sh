#!/bin/bash
# Leverage Tool — First-time setup script

set -e

echo ""
echo "======================================"
echo "  Leverage Tool — Setup"
echo "======================================"
echo ""

# 1. Create virtual environment
echo "[1/5] Creating virtual environment..."
python3 -m venv venv
source venv/bin/activate

# 2. Install dependencies
echo "[2/5] Installing Python dependencies..."
pip install --upgrade pip -q
pip install -r requirements.txt -q

# 3. Install Playwright browsers (only Chromium needed)
echo "[3/5] Installing Playwright Chromium..."
playwright install chromium

# 4. Create .env from example if it doesn't exist
if [ ! -f .env ]; then
    echo "[4/5] Creating .env from template..."
    cp .env.example .env
    echo ""
    echo "  ⚠️  IMPORTANT: Edit .env before running!"
    echo "  Add your TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, and LEADS_LOCATION"
    echo ""
else
    echo "[4/5] .env already exists — skipping"
fi

# 5. Check Ollama
echo "[5/5] Checking Ollama..."
if command -v ollama &> /dev/null; then
    echo "  Ollama found."
    echo "  Make sure you have a model pulled, e.g.:"
    echo "    ollama pull llama3.2"
else
    echo "  Ollama not found. Install it from: https://ollama.com"
    echo "  Then run: ollama pull llama3.2"
fi

echo ""
echo "======================================"
echo "  Setup complete!"
echo "======================================"
echo ""
echo "Next steps:"
echo "  1. Edit .env with your Telegram token, chat ID, and location"
echo "  2. Start Ollama: ollama serve"
echo "  3. Pull a model: ollama pull llama3.2"
echo "  4. Run: source venv/bin/activate && python main.py"
echo ""
