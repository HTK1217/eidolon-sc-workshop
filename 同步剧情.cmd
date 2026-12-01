@echo off
chcp 65001 >nul
setlocal
set "PATH=C:\Program Files\Git\cmd;%LOCALAPPDATA%\Microsoft\WinGet\Links;C:\Program Files\nodejs;%PATH%"
set "PYTHONIOENCODING=utf-8"
set "ROOT=%~dp0"

netstat -ano | findstr /R /C:":7897 .*LISTENING" >nul
if errorlevel 1 (
  echo [提示] 7897 上没有代理在监听。
  echo        剧情同步要连 GitHub 和 ShinyColorsDB，没有代理多半会失败。
  echo        请先打开代理，再运行本脚本。
  echo.
  pause
  exit /b 1
)

echo 开始同步剧情库（增量：只拉新内容、只向量化新的部分）
echo 日志：logs\story-sync.log
echo 首次之后通常几分钟完成，可以最小化窗口。
echo.

set "EIDOLON_SYNC_DIRECT=1"
pushd "%ROOT%"
"C:\Program Files\Git\bin\sh.exe" deploy/story-sync.sh
set "CODE=%ERRORLEVEL%"
popd

echo.
echo ===== 退出码 %CODE% =====
powershell -NoProfile -Command "Get-Content -LiteralPath '%ROOT%logs\story-sync.log' -Encoding UTF8 -Tail 12"
echo.
pause
