@echo off
chcp 65001 >nul
setlocal
set "PATH=C:\Program Files\Git\cmd;%LOCALAPPDATA%\Microsoft\WinGet\Links;C:\Program Files\nodejs;%PATH%"
set "PYTHONIOENCODING=utf-8"
set "ROOT=%~dp0"

echo 启动 Eidolon-SC ...
echo   后端 http://localhost:8000
echo   前端 http://localhost:3000
echo.

start "eidolon 后端 :8000" cmd /k "cd /d %ROOT%backend && uv run --env-file=..\.env eidolon serve"
timeout /t 4 >nul
start "eidolon 前端 :3000" cmd /k "cd /d %ROOT%frontend && set BACKEND_URL=http://localhost:8000 && npm run start"

echo 两个窗口都开着了，关掉窗口即停止。
timeout /t 3 >nul
