#!/usr/bin/env bash
set -e

cd "$(dirname "$0")"

if ! command -v python3 >/dev/null 2>&1; then
  echo "Error: python3 is not installed. Please install Python 3 first."
  exit 1
fi

if [ ! -d ".venv" ]; then
  echo "Creating virtual environment..."
  python3 -m venv .venv
fi

if ! .venv/bin/python -c "import flask" >/dev/null 2>&1; then
  echo "Installing dependencies..."
  .venv/bin/pip install -r requirements.txt
fi

if command -v xdg-open >/dev/null 2>&1; then
  (sleep 1.5 && xdg-open "http://127.0.0.1:5000" >/dev/null 2>&1) &
fi

echo "Starting Parking Slot Desk at http://127.0.0.1:5000 ..."
echo "Press Ctrl+C to stop the server."
.venv/bin/python python_app.py
