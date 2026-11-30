# Keep the local JunqiaoAI Flask app and Cloudflare tunnel alive.
# Run at logon (scheduled task) or launch hidden once.
$ErrorActionPreference = 'Continue'

$Root = Split-Path -Parent $PSScriptRoot
$Python = 'C:\Users\user\AppData\Local\Programs\Python\Python313\python.exe'
$Cloudflared = 'C:\Program Files (x86)\cloudflared\cloudflared.exe'
$TunnelConfig = 'C:\Users\user\.cloudflared\unu.yml'
$LogDir = Join-Path $Root 'logs'
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null

function Test-LocalFlask {
    $client = New-Object System.Net.Sockets.TcpClient
    try {
        $client.Connect('127.0.0.1', 8000)
        return $true
    } catch {
        return $false
    } finally {
        $client.Close()
    }
}

function Test-TunnelProcess {
    $procs = Get-CimInstance Win32_Process -Filter "Name='cloudflared.exe'" -ErrorAction SilentlyContinue
    foreach ($p in $procs) {
        if ($p.CommandLine -and $p.CommandLine -like "*$TunnelConfig*") { return $true }
    }
    return $false
}

function Start-Flask {
    $out = Join-Path $LogDir 'flask.out.log'
    $err = Join-Path $LogDir 'flask.err.log'
    Start-Process -FilePath $Python `
        -ArgumentList @((Join-Path $Root 'scripts\run_flask.py')) `
        -WorkingDirectory $Root -WindowStyle Hidden `
        -RedirectStandardOutput $out -RedirectStandardError $err | Out-Null
}

function Start-Tunnel {
    $out = Join-Path $LogDir 'cloudflared.out.log'
    $err = Join-Path $LogDir 'cloudflared.err.log'
    Start-Process -FilePath $Cloudflared `
        -ArgumentList @('--config', $TunnelConfig, 'tunnel', 'run') `
        -WorkingDirectory $Root -WindowStyle Hidden `
        -RedirectStandardOutput $out -RedirectStandardError $err | Out-Null
}

# One-time start; the loop below is the watchdog.
while ($true) {
    if (-not (Test-LocalFlask)) {
        Start-Flask
        Start-Sleep -Seconds 3
    }
    if (-not (Test-TunnelProcess)) {
        Start-Tunnel
        Start-Sleep -Seconds 3
    }
    Start-Sleep -Seconds 20
}
