# VisionGuard developer console - this PC only (spec 032).
#
#   .\launch-dev-console.ps1            # build the page if needed, start, open it
#   .\launch-dev-console.ps1 -Rebuild   # build the page again first
#   .\launch-dev-console.ps1 -NoBrowser
#
# The console listens on 127.0.0.1:8765 only. It signs every command with
# ~/.visionguard/developer_signing_key.pem and keeps the box list in
# ~/.visionguard/boxes.json. It is never installed on a box. Closing this
# window stops it.

param(
    [switch]$Rebuild,
    [switch]$NoBrowser,
    [int]$Port = 8765
)

$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$page = Join-Path $root 'web\dist-dev\dev-console.html'

if ($Rebuild -or -not (Test-Path $page)) {
    Write-Host 'Building the console page (web\dist-dev)...'
    Push-Location (Join-Path $root 'web')
    try { npm.cmd run build:dev-console; if ($LASTEXITCODE -ne 0) { throw 'the page did not build' } }
    finally { Pop-Location }
}

$keyFile = Join-Path $HOME '.visionguard\developer_signing_key.pem'
if (-not (Test-Path $keyFile)) {
    Write-Warning "No developer key file at $keyFile. The console opens, but cannot reach any box."
    Write-Warning 'Make it once with: python engine\tools\make_developer_key.py new-signing-key'
}

$url = "http://127.0.0.1:$Port/"
if (-not $NoBrowser) {
    # Open the page once the server answers, without holding this window up.
    Start-Job -ArgumentList $url -ScriptBlock {
        param($u)
        for ($i = 0; $i -lt 60; $i++) {
            try { Invoke-WebRequest $u -UseBasicParsing -TimeoutSec 1 | Out-Null; break } catch { Start-Sleep -Milliseconds 500 }
        }
        Start-Process $u
    } | Out-Null
}

Write-Host "VisionGuard developer console on $url (this PC only). Close this window to stop it."
python (Join-Path $root 'engine\tools\dev_console.py') --port $Port
