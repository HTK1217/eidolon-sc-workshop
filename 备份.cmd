@echo off
setlocal
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0deploy\backup-local.ps1"
if errorlevel 1 (
  echo 备份失败，看上面的输出。
  pause
  exit /b 1
)
echo.
echo 备份完成。按任意键关闭。
pause >nul