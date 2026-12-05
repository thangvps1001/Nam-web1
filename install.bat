@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
echo ==== Cài đặt Nam Voice Studio ====
where py >nul 2>nul
if errorlevel 1 (
  echo Chưa có Python. Hãy cài Python 3.12 từ https://www.python.org/downloads/ ^(tích "Add python.exe to PATH"^) rồi chạy lại.
  pause & exit /b 1
)
if not exist .venv (
  py -3.12 -m venv .venv 2>nul || py -3 -m venv .venv
)
call .venv\Scripts\activate.bat || (echo Không tạo được môi trường Python & pause & exit /b 1)
python -m pip install --upgrade pip
nvidia-smi >nul 2>nul
if errorlevel 1 (
  echo Không thấy card NVIDIA - cài bản CPU.
  pip install -r requirements.txt || goto :fail
) else (
  echo Thấy card NVIDIA - cài bản GPU ^(tải khoảng 3 GB^).
  pip install -r requirements-gpu.txt || goto :fail
)
echo.
echo ==== Cài xong. Bấm đúp run.bat để mở ứng dụng. ====
echo Lần đầu mở, ứng dụng sẽ tải mô hình giọng nói ^(khoảng 1-2 GB^).
pause
exit /b 0
:fail
echo Cài đặt lỗi. Kiểm tra kết nối mạng rồi chạy lại install.bat
pause
exit /b 1
