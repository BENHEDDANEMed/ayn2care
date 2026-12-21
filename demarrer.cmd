@echo off
rem Lance AYN2 Care : API, interface, navigateur. Voir demarrer.py
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  echo Environnement Python absent. Lancer : python -m venv .venv
  echo puis : .venv\Scripts\pip install -r requirements.txt -r api/requirements.txt
  pause
  exit /b 1
)
.venv\Scripts\python demarrer.py %*
if errorlevel 1 pause
