# VisionGuard - open the console (or phone app) of the engine on the Jetson.
#
# Unlike launch.ps1 this starts NOTHING on this PC: no engine, camera, model,
# dev server or VisionGuard process. It only finds the Jetson and opens a
# window on it.
#
#     .\launch-jetson.ps1            the Jetson's console
#     .\launch-jetson.ps1 -Mobile    the phone app (needs the phone link)
#     .\launch-jetson.ps1 -Check     say which way would be used and why, open nothing
#
# Console: the site network address first, then the relay link (spec 020).
# Phone app: the Jetson does not serve it, so it opens the phone link, which
# comes from the console's Settings > Remote access.
#
# The saved settings live in %LOCALAPPDATA%\VisionGuard\jetson.json:
#     { "address": "192.168.1.10", "port": 8000, "relayLink": "", "phoneLink": "" }
#
# Re-create the desktop icons with:  .\tools\install-shortcut.ps1 -Jetson

[CmdletBinding()]
param(
    [switch]$Mobile,
    [switch]$Check
)

$ErrorActionPreference = 'Stop'
$DataDir = Join-Path $env:LOCALAPPDATA 'VisionGuard'
$SettingsFile = Join-Path $DataDir 'jetson.json'
$WindowProfile = Join-Path $DataDir 'jetson-window'
$ProbeSeconds = 2

$Title = if ($Mobile) { 'VisionGuard Jetson Mobile' } else { 'VisionGuard Jetson' }
$Host.UI.RawUI.WindowTitle = $Title

# ---------------------------------------------------------------------------
# Settings. Missing file: write the defaults and say so, so the address that
# is being used is never a secret.
# ---------------------------------------------------------------------------

function Read-Settings {
    $defaults = [ordered]@{
        address = '192.168.1.10'; port = 8000; relayLink = ''; phoneLink = ''
    }
    if (-not (Test-Path $SettingsFile)) {
        New-Item -ItemType Directory -Force -Path $DataDir | Out-Null
        $defaults | ConvertTo-Json | Set-Content -Path $SettingsFile -Encoding UTF8
        Write-Host "  Created $SettingsFile with the default address 192.168.1.10:8000." -ForegroundColor Yellow
        Write-Host '  Change the address there if the Jetson has another one.' -ForegroundColor Yellow
        return [pscustomobject]$defaults
    }
    try {
        $saved = Get-Content -Raw -Path $SettingsFile | ConvertFrom-Json
    } catch {
        throw "$SettingsFile is not valid JSON ($($_.Exception.Message)). Fix or delete it."
    }
    # A file written by an older copy may lack a key; fill it, never guess an address.
    foreach ($key in $defaults.Keys) {
        if ($null -eq $saved.$key) {
            $saved | Add-Member -NotePropertyName $key -NotePropertyValue $defaults[$key] -Force
        }
    }
    return $saved
}

# Ask once; the answer is a yes or a plain sentence saying why not.
function Test-Engine([string]$url) {
    try {
        $request = [System.Net.HttpWebRequest]::Create($url)
        $request.Timeout = $ProbeSeconds * 1000
        $request.AllowAutoRedirect = $false
        $response = $request.GetResponse()
        $status = [int]$response.StatusCode
        $response.Close()
        if ($status -eq 200) { return @{ ok = $true; reason = 'answered' } }
        return @{ ok = $false; reason = "answered with status $status, not 200" }
    } catch [System.Net.WebException] {
        $e = $_.Exception
        if ($e.Response) {
            $status = [int]$e.Response.StatusCode
            return @{ ok = $false; reason = "answered with status $status, not 200" }
        }
        switch ($e.Status) {
            'Timeout'               { $why = "no answer within $ProbeSeconds s" }
            'ConnectFailure'        { $why = 'connection refused or no route (the Jetson may be off, or its engine stopped)' }
            'NameResolutionFailure' { $why = 'the address could not be found' }
            default                 { $why = "could not connect ($($e.Status))" }
        }
        return @{ ok = $false; reason = $why }
    } catch {
        return @{ ok = $false; reason = $_.Exception.Message }
    }
}

function Test-WebLink([string]$link) {
    return $link -match '^https?://\S+$'
}

# ---------------------------------------------------------------------------
# Decide the route. Returns @{ url; how; tries } where url is empty when
# nothing works. `tries` is one line per attempt, with its reason.
# ---------------------------------------------------------------------------

function Find-Route($s) {
    $tries = @()
    if ($Mobile) {
        $link = "$($s.phoneLink)".Trim()
        if (Test-WebLink $link) {
            return @{ url = $link; how = 'Using the phone link'; tries = $tries }
        }
        $why = if ($link) { 'the saved phone link is not a web address' } else { 'not set up' }
        $tries += "phone link: $why"
        $tries += "The phone app is not served by the Jetson itself, so it needs the relay's phone link. Copy it from the console's Settings > Remote access into phoneLink in the settings file."
        return @{ url = ''; how = ''; tries = $tries }
    }

    $site = "http://$($s.address):$($s.port)"
    $probe = Test-Engine "$site/healthz"
    if ($probe.ok) {
        return @{ url = "$site/"; how = 'Using the site network'; tries = $tries }
    }
    $tries += "site network $($s.address):$($s.port): $($probe.reason)"

    $relay = "$($s.relayLink)".Trim()
    if (Test-WebLink $relay) {
        return @{ url = $relay; how = 'Using the relay link'; tries = $tries }
    }
    $tries += 'relay link: ' + $(if ($relay) { 'the saved link is not a web address' } else { 'not set up' })
    return @{ url = ''; how = ''; tries = $tries }
}

function Show-Failure($tries) {
    $what = if ($Mobile) { 'the phone app' } else { 'the Jetson' }
    $lines = @("VisionGuard cannot open $what.", '', 'What was tried:')
    $lines += ($tries | ForEach-Object { "  - $_" })
    $lines += ''
    $lines += "If the Jetson's address has changed, it is saved in:"
    $lines += "  $SettingsFile"
    $lines += ''
    $lines += 'Nothing was started on this PC.'
    $text = $lines -join "`r`n"
    Write-Host ''
    Write-Host $text -ForegroundColor Red
    try {
        Add-Type -AssemblyName System.Windows.Forms
        [void][System.Windows.Forms.MessageBox]::Show($text, $Title, 'OK', 'Error')
    } catch {
        # No dialog available: the text above is the message.
    }
}

# An app-style window (no tabs) on the page, in its own profile so it never
# touches the user's browser. Falls back to the default browser.
function Open-Window([string]$url) {
    $candidates = @(
        "${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe",
        "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe",
        "$env:ProgramFiles\Google\Chrome\Application\chrome.exe",
        "${env:ProgramFiles(x86)}\Google\Chrome\Application\chrome.exe",
        "$env:LOCALAPPDATA\Google\Chrome\Application\chrome.exe"
    )
    foreach ($exe in $candidates) {
        if ($exe -and (Test-Path $exe)) {
            New-Item -ItemType Directory -Force -Path $WindowProfile | Out-Null
            Start-Process -FilePath $exe -ArgumentList @(
                "--app=$url", "--user-data-dir=$WindowProfile",
                '--no-first-run', '--no-default-browser-check')
            return
        }
    }
    Start-Process $url
}

# ---------------------------------------------------------------------------

Write-Host ''
Write-Host "  $Title" -ForegroundColor Cyan
$settings = Read-Settings
$route = Find-Route $settings

foreach ($t in $route.tries) { Write-Host "  [ no ] $t" -ForegroundColor DarkYellow }

if (-not $route.url) {
    if ($Check) {
        Write-Host '  No way to reach it.' -ForegroundColor Red
        exit 1
    }
    Show-Failure $route.tries
    exit 1
}

Write-Host "  [ ok ] $($route.how): $($route.url)" -ForegroundColor Green
if ($Check) { exit 0 }

Open-Window $route.url
