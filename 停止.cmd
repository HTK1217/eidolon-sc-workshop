@echo off
setlocal enabledelayedexpansion
set "FOUND="
for %%p in (8000 3000) do (
  for /f "tokens=5" %%a in ('netstat -ano ^| findstr /R /C:":%%p .*LISTENING"') do (
    if not defined K_%%a (
      set "K_%%a=1"
      set "FOUND=1"
      echo 结束端口 %%p 上的进程 PID %%a
      powershell -NoProfile -Command "Stop-Process -Id %%a -Force -ErrorAction SilentlyContinue"
    )
  )
)
if not defined FOUND (
  echo 3000 和 8000 上都没有在监听，服务可能已经停了。
) else (
  echo.
  echo 已停止。
)
ping -n 4 127.0.0.1 >nul