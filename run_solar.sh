#!/bin/zsh
cd "/Users/ageudepetris/Desktop/sapo/solarForecast"

# start uvicorn in background (only if not already running)
if ! pgrep -f "uvicorn main:app" > /dev/null 2>&1; then
  ./\.venv/bin/uvicorn main:app --host 0.0.0.0 --port 8000 --reload --reload-exclude ".venv/*" &
  UVICORN_PID=$!
  echo "Started uvicorn with PID $UVICORN_PID"
else
  echo "Uvicorn already running, not starting another instance."
fi

# run one-shot fetch + save
./.venv/bin/python cli_fetch_and_save.py
