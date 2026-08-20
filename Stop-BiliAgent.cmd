@echo off
setlocal
set "ROOT=%~dp0"

powershell.exe -NoProfile -ExecutionPolicy Bypass -Command ^
  "$root = ([IO.Path]::GetFullPath($env:ROOT)).TrimEnd([char]0x5c);" ^
  "$listeners = @(netstat -ano -p tcp | Select-String '127\.0\.0\.1:(8001|8501)\s+.*LISTENING\s+\d+$');" ^
  "foreach ($listener in $listeners) { $parts = ($listener.ToString() -split '\s+'); $processId = [int]$parts[-1]; Stop-Process -Id $processId -Force -ErrorAction SilentlyContinue; }" ^
  "$processes = @(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue);" ^
  "foreach ($process in $processes) { if ($process.CommandLine -and $process.CommandLine.Contains($root) -and ($process.CommandLine -match 'app\\server\.py|streamlit.*app\\client\.py')) { Stop-Process -Id $process.ProcessId -Force -ErrorAction SilentlyContinue; } }" ^
  "Write-Host 'Video Insight frontend and backend stopped.'"

if errorlevel 1 (
    echo Failed to stop the project processes.
    pause
)

endlocal
