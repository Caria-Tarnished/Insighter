$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$venvPython = Join-Path $root ".venv\Scripts\python.exe"
$envFile = Join-Path $root ".env"
$templateEnv = Join-Path $root ".env.bak"
$logDir = Join-Path $root "logs"
$serverLog = Join-Path $logDir "server.log"
$clientLog = Join-Path $logDir "client.log"
$serverPort = 8001
$clientPort = 8501
$apiUrl = "http://localhost:$serverPort/video_insight_chat"

function Test-PortListening {
    param([int]$Port)

    try {
        $connection = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction Stop | Select-Object -First 1
        return $null -ne $connection
    }
    catch {
        return $false
    }
}

function Get-EnvValue {
    param(
        [string]$Path,
        [string]$Name
    )

    if (-not (Test-Path -LiteralPath $Path)) {
        return ""
    }

    $pattern = "^\s*" + [regex]::Escape($Name) + "\s*=\s*['""]?(.*?)['""]?\s*$"
    foreach ($line in Get-Content -LiteralPath $Path) {
        $match = [regex]::Match($line, $pattern)
        if ($match.Success) {
            return $match.Groups[1].Value.Trim()
        }
    }

    return ""
}

if (-not (Test-Path -LiteralPath $venvPython)) {
    throw "Virtual environment not found: $venvPython"
}

if ((-not (Test-Path -LiteralPath $envFile)) -and (Test-Path -LiteralPath $templateEnv)) {
    Copy-Item -LiteralPath $templateEnv -Destination $envFile
}

if (-not (Test-Path -LiteralPath $logDir)) {
    New-Item -ItemType Directory -Path $logDir | Out-Null
}

$key = Get-EnvValue -Path $envFile -Name "OPENAI_API_KEY"
$baseUrl = Get-EnvValue -Path $envFile -Name "OPENAI_BASE_URL"
$model = Get-EnvValue -Path $envFile -Name "model"
$provider = Get-EnvValue -Path $envFile -Name "LLM_PROVIDER"

if ([string]::IsNullOrWhiteSpace($model)) {
    $model = "gemma3:4b"
}

if ([string]::IsNullOrWhiteSpace($provider)) {
    $provider = "ollama"
}

$effectiveKey = $key
$placeholderMode = $false

if ($provider -ne "ollama" -and [string]::IsNullOrWhiteSpace($effectiveKey)) {
    $effectiveKey = "sk-placeholder"
    $placeholderMode = $true
}

if (-not (Test-PortListening -Port $serverPort)) {
    $serverCommand = @"
Set-Location '$root'
Remove-Item Env:HTTP_PROXY -ErrorAction SilentlyContinue
Remove-Item Env:HTTPS_PROXY -ErrorAction SilentlyContinue
Remove-Item Env:ALL_PROXY -ErrorAction SilentlyContinue
`$env:NO_PROXY = 'localhost,127.0.0.1,::1'
`$env:no_proxy = `$env:NO_PROXY
`$env:PYTHONIOENCODING = 'utf-8'
`$env:PYTHONUTF8 = '1'
`$env:PYTHONPATH = '$root'
`$env:OPENAI_API_KEY = '$effectiveKey'
`$env:OPENAI_BASE_URL = '$baseUrl'
`$env:model = '$model'
`$env:LLM_PROVIDER = '$provider'
`$env:VIDEO_INSIGHT_PORT = '$serverPort'
& '$venvPython' '$root\app\server.py' *>> '$serverLog'
"@

    Start-Process -FilePath "powershell.exe" `
        -ArgumentList @("-NoExit", "-ExecutionPolicy", "Bypass", "-Command", $serverCommand) `
        -WorkingDirectory $root

    Start-Sleep -Seconds 5
}

if (-not (Test-PortListening -Port $clientPort)) {
    $clientCommand = @"
Set-Location '$root'
Remove-Item Env:HTTP_PROXY -ErrorAction SilentlyContinue
Remove-Item Env:HTTPS_PROXY -ErrorAction SilentlyContinue
Remove-Item Env:ALL_PROXY -ErrorAction SilentlyContinue
`$env:NO_PROXY = 'localhost,127.0.0.1,::1'
`$env:no_proxy = `$env:NO_PROXY
`$env:PYTHONIOENCODING = 'utf-8'
`$env:PYTHONUTF8 = '1'
`$env:PYTHONPATH = '$root'
`$env:OPENAI_BASE_URL = '$baseUrl'
`$env:model = '$model'
`$env:LLM_PROVIDER = '$provider'
`$env:VIDEO_INSIGHT_API_URL = '$apiUrl'
& '$venvPython' -m streamlit run '$root\app\client.py' --server.headless true --server.address localhost *>> '$clientLog'
"@

    Start-Process -FilePath "powershell.exe" `
        -ArgumentList @("-NoExit", "-ExecutionPolicy", "Bypass", "-Command", $clientCommand) `
        -WorkingDirectory $root

    Start-Sleep -Seconds 7
}

Start-Process "http://localhost:$clientPort"

if ($placeholderMode) {
    Start-Process -FilePath "notepad.exe" -ArgumentList $envFile
}
