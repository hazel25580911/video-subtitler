#!/bin/bash
# Video Subtitler - start script for macOS and Linux. First run sets everything up.
cd "$(dirname "$0")" || exit 1
VENV=".venv"
MARK="$VENV/installed-1.txt"
PY=$(command -v python3 || command -v python)
if [ ! -x "$VENV/bin/python" ]; then
  if [ -z "$PY" ]; then
    echo "Python 3.9+ was not found. Install it from https://www.python.org/downloads/ and run this again."
    echo "找不到 Python，請先安裝後再執行。"
    read -r -p "Press Enter to close" _; exit 1
  fi
  echo "First run: setting up Video Subtitler (a few minutes)..."
  echo "第一次執行：正在安裝所需套件，需要幾分鐘。"
  "$PY" -m venv "$VENV" || { read -r -p "Could not create the environment. Press Enter" _; exit 1; }
fi
if [ ! -f "$MARK" ]; then
  "$VENV/bin/python" -m pip install --disable-pip-version-check -q --upgrade pip
  "$VENV/bin/python" -m pip install --disable-pip-version-check -r app/requirements.txt \
    || { echo "Installing packages failed. 套件安裝失敗。"; read -r -p "Press Enter" _; exit 1; }
  echo ok > "$MARK"
fi
exec "$VENV/bin/python" app/server.py "$@"
