@echo off
setlocal
set "ROOT=%~dp0"
set "PATH=%LOCALAPPDATA%\Microsoft\WinGet\Links;C:\Program Files\Git\cmd;C:\Program Files\nodejs;%PATH%"

netstat -ano | findstr /R /C:":7897 .*LISTENING" >nul
if errorlevel 1 (
  echo [提示] 7897 上没有代理在监听。
  echo        剧情同步要连 GitHub 和 ShinyColorsDB，没有代理会失败。
  echo        请先打开代理，再运行本脚本。
  echo.
  pause
  exit /b 1
)

echo 开始同步剧情库（增量：只拉新内容，只向量化新的部分）
echo 日志：logs\story-sync.log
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