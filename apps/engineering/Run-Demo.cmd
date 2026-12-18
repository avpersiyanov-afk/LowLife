@echo off
cd /d "%~dp0"
start "LowLife Engineering" "%~dp0LowLifeServer.exe" --demo
timeout /t 3 /nobreak >nul
start "" http://127.0.0.1:8765/
