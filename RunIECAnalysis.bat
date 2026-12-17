@echo off
cd /d "%~dp0"
python CalcoliNEMAperIEC.py
if errorlevel 1 (
    echo.
    echo Errore durante l'esecuzione.
)
pause
