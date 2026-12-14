@echo off
chcp 65001 >nul
cd /d "%~dp0"
if exist "%~dp0存储监控台.exe" (
  start "" "%~dp0存储监控台.exe" %*
  exit /b
)
echo 未找到 存储监控台.exe，改用源码方式启动 ...
python app.py %*
if errorlevel 1 (
  echo 启动失败：请先执行 pip install psutil pywebview
  pause
)
