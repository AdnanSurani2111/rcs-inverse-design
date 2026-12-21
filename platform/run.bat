@echo off
REM Builds the interface (first run only), installs the backend packages and starts the platform.
cd /d "%~dp0"
if not exist backend\static\index.html (
    echo [1/3] Building the interface - needs Node.js 18 or newer ...
    pushd frontend
    call npm ci || goto :fail
    call npm run build || goto :fail
    popd
    xcopy /e /i /y frontend\dist backend\static >nul
)
cd backend
if not exist .venv\Scripts\python.exe (
    echo [2/3] Creating the Python environment ...
    py -3.12 -m venv .venv 2>nul || python -m venv .venv || goto :fail
    .venv\Scripts\python.exe -m pip install --upgrade pip
    .venv\Scripts\python.exe -m pip install -r requirements-windows.txt || goto :fail
)
echo [3/3] Platform at http://localhost:8000  (API documentation at /docs). Ctrl+C stops it.
start "" http://localhost:8000
.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000
exit /b 0
:fail
echo Start-up failed. See the messages above.
pause
exit /b 1
