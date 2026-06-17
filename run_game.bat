@echo off
REM 차트 미래시 게임 실행 (Tier 2 예측)
set PYTHONUTF8=1
cd /d C:\Coding\projects\bell-chartgame
..\_venvs\closingbell-py312\Scripts\streamlit.exe run ui_streamlit\app.py
pause
