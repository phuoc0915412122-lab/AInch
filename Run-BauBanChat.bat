@echo off
setlocal
cd /d "%~dp0"
set "PYTHON=%LOCALAPPDATA%\Python\pythoncore-3.10-64\python.exe"
if not exist "%PYTHON%" set "PYTHON=python"
echo Dang khoi dong Ban Ban Chat...
"%PYTHON%" -u app.py
if errorlevel 1 (
  echo.
  echo Ung dung dung do co loi. Kiem tra Python va cong 8765.
  pause
)
