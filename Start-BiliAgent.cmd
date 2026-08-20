@echo off
setlocal
cd /d "%~dp0"

powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Start-BiliAgent.ps1"
if errorlevel 1 (
    echo.
    echo Video Insight failed to start. Check the PowerShell output and logs\server.log or logs\client.log.
    pause
)

endlocal
