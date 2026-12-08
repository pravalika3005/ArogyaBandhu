@echo off
setlocal
 title AROGYABANDHU - OFFLINE
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  echo ERROR: Python environment not found.
  echo Run run_windows.bat once while internet is available to install the app.
  pause
  exit /b 1
)
.venv\Scripts\python.exe -c "import streamlit, sqlalchemy" 2>nul
if errorlevel 1 (
  echo ERROR: Core packages are missing from .venv.
  echo Run run_windows.bat once while internet is available.
  pause
  exit /b 1
)
set AROGYA_OFFLINE_MODE=1
.venv\Scripts\python.exe -m streamlit run app.py --server.address 127.0.0.1
pause
