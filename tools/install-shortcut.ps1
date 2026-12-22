# Put a VisionGuard shortcut on the desktop.
#
# Run once. Run it again after moving the repo, or after re-generating the
# icon - a .lnk stores absolute paths, so it does not follow the folder.
#
#     .\tools\install-shortcut.ps1
#     .\tools\install-shortcut.ps1 -Mobile     the phone app's, beside it
#     .\tools\install-shortcut.ps1 -Remove     (add -Mobile for that one)
#     .\tools\install-shortcut.ps1 -Jetson     opens the Jetson's console, starts nothing here
#     .\tools\install-shortcut.ps1 -Jetson -Mobile   the same for the phone app
#     .\tools\install-shortcut.ps1 -Developer  the developer console (owner's PC only)
#
# The shortcut points at `launch.ps1`, which is the file to change if you want
# different behaviour. Nothing about the launcher lives in the .lnk except
# where to find it and what to draw.
#
# Icons, chosen by the owner: VisionGuard is the plain mark (from the pack,
# 1-app/windows), VisionGuard Mobile is that mark on a tall phone-shaped tile
# (made by tools/install_brand_icons.py), and the Jetson pair use the dark
# version of the same. The sliders icon belongs to Control; its dark version
# to VisionGuard Developer, the owner's console for every box.
# Windows caches a shortcut's picture by file path: give a changed icon a new
# file name, never overwrite one in place, or the desktop keeps the old picture.

[CmdletBinding()]
param(
    [switch]$Remove,
    # The phone app's shortcut instead: "VisionGuard Mobile", with the
    # phone-shaped icon, running `launch.ps1 -Mobile`.
    [switch]$Mobile,
    # The Jetson's shortcuts instead ("VisionGuard Jetson", and with -Mobile
    # "VisionGuard Jetson Mobile"), running `launch-jetson.ps1`.
    [switch]$Jetson,
    # The developer console instead: "VisionGuard Developer", in its own window
    # with no terminal (engine\tools\dev_console_window.py). Owner's PC only (spec 032).
    [switch]$Developer,
    # Where to put it. Defaults to the desktop of whoever runs this; nothing
    # is written anywhere else and no administrator rights are needed.
    [string]$Directory = [Environment]::GetFolderPath('Desktop')
)

$ErrorActionPreference = 'Stop'

$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$Launcher = Join-Path $Root 'launch.ps1'
if ($Developer) {
    $Launcher = Join-Path $Root 'engine\tools\dev_console_window.py'
    $Icon = Join-Path $Root 'assets\brand\2-console\dark\visionguard-console-dark.ico'
    $Link = Join-Path $Directory 'VisionGuard Developer.lnk'
    $Flags = ''
    $What = 'Open the VisionGuard developer console (this PC only)'
} elseif ($Jetson) {
    # Starts nothing on this PC; it only opens a window on the Jetson.
    $Launcher = Join-Path $Root 'launch-jetson.ps1'
    if ($Mobile) {
        $Icon = Join-Path $Root 'assets\visionguard-phone-tile-dark.ico'
        $Link = Join-Path $Directory 'VisionGuard Jetson Mobile.lnk'
        $Flags = ' -Mobile'
        $What = 'Open the VisionGuard phone app on the Jetson (starts nothing on this PC)'
    } else {
        $Icon = Join-Path $Root 'assets\brand\1-app\dark\windows\visionguard-dark.ico'
        $Link = Join-Path $Directory 'VisionGuard Jetson.lnk'
        $Flags = ''
        $What = 'Open the VisionGuard console on the Jetson (starts nothing on this PC)'
    }
} elseif ($Mobile) {
    $Icon = Join-Path $Root 'assets\visionguard-phone-tile.ico'
    $Link = Join-Path $Directory 'VisionGuard Mobile.lnk'
    $Flags = ' -Mobile'
    $What = 'Start the VisionGuard engine, console and phone app'
} else {
    $Icon = Join-Path $Root 'assets\brand\1-app\windows\visionguard.ico'
    $Link = Join-Path $Directory 'VisionGuard.lnk'
    $Flags = ''
    $What = 'Start the VisionGuard engine and console'
}

if ($Remove) {
    if (Test-Path $Link) {
        Remove-Item $Link -Force
        Write-Host "  removed $Link" -ForegroundColor Green
    } else {
        Write-Host "  nothing to remove at $Link" -ForegroundColor DarkGray
    }
    exit 0
}

# Checked rather than assumed: a shortcut to a file that is not there fails
# with a Windows dialog that says nothing useful about which file.
foreach ($required in @($Launcher, $Icon)) {
    if (-not (Test-Path $required)) {
        Write-Host "  [FAIL] missing $required" -ForegroundColor Red
        if ($required -eq $Icon) {
            Write-Host '         make it with: python tools/install_brand_icons.py' -ForegroundColor DarkGray
        }
        exit 1
    }
}

$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut($Link)

# powershell.exe rather than pwsh: it is on every Windows machine, and this
# launcher uses nothing newer than it provides.
$shortcut.TargetPath = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'

# -NoProfile so a slow or noisy user profile cannot delay or clutter the
# start. -ExecutionPolicy Bypass because a fresh Windows refuses to run any
# local .ps1 at all, and this one is in the repo the user already trusts.
$shortcut.Arguments = "-NoProfile -ExecutionPolicy Bypass -File `"$Launcher`"$Flags"

if ($Developer) {
    # pythonw: the same Python with no terminal window.
    $Python = (Get-Command python -ErrorAction Stop).Source
    $Windowless = Join-Path (Split-Path -Parent $Python) 'pythonw.exe'
    if (-not (Test-Path $Windowless)) {
        Write-Host "  [FAIL] missing $Windowless" -ForegroundColor Red
        exit 1
    }
    $shortcut.TargetPath = $Windowless
    $shortcut.Arguments = "`"$Launcher`""
}

# So relative paths inside the scripts resolve, and so `npm run dev` starts in
# a folder that has the project in it.
$shortcut.WorkingDirectory = $Root
$shortcut.IconLocation = "$Icon,0"
$shortcut.Description = $What
$shortcut.WindowStyle = 1
$shortcut.Save()
# Ask Explorer to drop cached pictures, so a new pack shows without a sign-out.
& (Join-Path $env:SystemRoot 'System32\ie4uinit.exe') -show

Write-Host ''
Write-Host '  VisionGuard' -ForegroundColor Cyan
Write-Host "  [ ok ] shortcut  $Link" -ForegroundColor Green
Write-Host "  [ ok ] runs      $Launcher$Flags" -ForegroundColor Green
Write-Host "  [ ok ] icon      $Icon" -ForegroundColor Green
Write-Host ''
if ($Jetson) {
    Write-Host '  Double-click it. It starts nothing here; closing the window stops nothing.' -ForegroundColor DarkGray
} else {
    Write-Host '  Double-click it. Closing the window stops everything.' -ForegroundColor DarkGray
}
Write-Host ''
