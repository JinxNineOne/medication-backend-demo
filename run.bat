@echo off
REM Double-click to start the backend demo.
REM Keep this window open while using it.
REM Open http://127.0.0.1:8000/docs after the server starts.
cd /d %~dp0
if not exist .venv (
    echo Creating virtual environment, please wait...
    py -m venv .venv
    if errorlevel 1 (
        echo py command failed, trying python...
        python -m venv .venv
    )
)
.venv\Scripts\pip install -q -r requirements.txt
echo Starting server. Wait for "Application startup complete", then open http://127.0.0.1:8000/docs
.venv\Scripts\uvicorn main:app --reload --port 8000
pause
