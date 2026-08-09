@echo off
title Friday Assistant
cd /d "c:\Users\aswal\.gemini\antigravity\scratch\friday_assistant"
echo Starting Friday Assistant...
call .venv\Scripts\activate.bat
python friday.py
pause
