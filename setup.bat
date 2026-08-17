@echo off
echo ===================================================
echo   Aura FX AI - Environment Setup
echo ===================================================
echo.
echo Step 1: Creating Python Virtual Environment...
python -m venv venv

echo.
echo Step 2: Activating Virtual Environment...
call venv\Scripts\activate.bat

echo.
echo Step 3: Upgrading pip and Installing Dependencies...
python -m pip install --upgrade pip
pip install google-genai pandas fastapi uvicorn pydantic python-dotenv numpy

echo.
if not exist .env (
    echo Creating .env file from .env.example...
    copy .env.example .env
)

echo.
echo ===================================================
echo Setup Complete! 
echo You can now double-click start_server.bat to run the AI.
echo ===================================================
pause
