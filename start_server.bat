@echo off
echo ===================================================
echo   Aura FX AI - Server Startup
echo ===================================================
echo.

if not exist venv\Scripts\activate.bat (
    echo Error: Virtual environment not found! 
    echo Please run setup.bat first.
    pause
    exit /b
)

call venv\Scripts\activate.bat

echo Starting the Aura FX AI Brain (FastAPI)...
echo Make sure your MT5 EA is attached to the chart!
echo.
python main.py

echo.
echo Server has stopped or crashed.
pause
