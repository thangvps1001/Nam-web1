@echo off
rem Chạy riêng API (không giao diện). Đổi cổng/khoá ở dòng dưới nếu cần.
cd /d "%~dp0"
.venv\Scripts\python.exe -m voiceclone api --port 27526
pause
