#!/usr/bin/env bash
# Builds the interface (first run only), installs the backend packages and starts the platform.
set -e
cd "$(dirname "$0")"
if [ ! -f backend/static/index.html ]; then
    echo "[1/3] Building the interface (needs Node.js 18 or newer) ..."
    (cd frontend && npm ci && npm run build)
    rm -rf backend/static && cp -r frontend/dist backend/static
fi
cd backend
if [ ! -x .venv/bin/python ]; then
    echo "[2/3] Creating the Python environment ..."
    python3 -m venv .venv
    .venv/bin/python -m pip install --upgrade pip
    .venv/bin/python -m pip install -r requirements.txt
fi
echo "[3/3] Platform at http://localhost:8000  (API documentation at /docs). Ctrl+C stops it."
exec .venv/bin/python -m uvicorn main:app --host 127.0.0.1 --port 8000
