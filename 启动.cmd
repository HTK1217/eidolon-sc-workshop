@echo off
setlocal
set "ROOT=%~dp0"
set "PATH=%LOCALAPPDATA%\Microsoft\WinGet\Links;C:\Program Files\Git\cmd;C:\Program Files\nodejs;%PATH%"

where uv >nul 2>&1 || (
  echo [错误] 找不到 uv，请确认它装在 %LOCALAPPDATA%\Microsoft\WinGet\Links
  pause
  exit /b 1
)
where npm >nul 2>&1 || (
  echo [错误] 找不到 npm，请确认 Node.js 装在 C:\Program Files\nodejs
  pause
  exit /b 1
)

echo.
echo   Eidolon-SC
echo   后端 http://localhost:8000
echo   前端 http://localhost:3000
echo.

start "eidolon backend :8000" /D "%ROOT%backend" cmd /k uv run --env-file=../.env eidolon serve
ping -n 6 127.0.0.1 >nul
start "eidolon frontend :3000" /D "%ROOT%frontend" cmd /k "set BACKEND_URL=http://localhost:8000&& npm run start"

echo 两个窗口已打开。关闭窗口即停止服务，或用 停止.cmd。
ping -n 4 127.0.0.1 >nul