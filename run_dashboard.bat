@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ================================================
echo   마케팅 통합 대시보드를 시작합니다...
echo   브라우저가 자동으로 열립니다. 종료하려면 이 창에서 Ctrl+C
echo ================================================
python -m streamlit run app.py
pause
