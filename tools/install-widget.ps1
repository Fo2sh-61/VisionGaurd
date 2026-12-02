# VisionGuard widget - the small card at the top right of the Windows desktop.
#
#   .\tools\install-widget.ps1           build it, start it now and at every sign-in
#   .\tools\install-widget.ps1 -Remove   stop it and take it back off (nothing else changes)
#
# The Windows counterpart of the Jetson's control app (tools/vg-control.sh).
# Built here with the C# compiler that ships with Windows - nothing to install.
# The program goes to %LOCALAPPDATA%\VisionGuard\widget\, never into the repo.
# Sign-in start is one value under HKCU\...\Run, for this user only.

[CmdletBinding()]
param([switch]$Remove)

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$OutDir = Join-Path $env:LOCALAPPDATA 'VisionGuard\widget'
$Exe = Join-Path $OutDir 'VisionGuardWidget.exe'
$RunKey = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run'
$RunName = 'VisionGuard widget'

function Stop-Widget {
    Get-Process -Name 'VisionGuardWidget' -ErrorAction SilentlyContinue |
        ForEach-Object { try { $_.Kill(); $_.WaitForExit(3000) | Out-Null } catch {} }
}

if ($Remove) {
    Stop-Widget
    Remove-ItemProperty -Path $RunKey -Name $RunName -ErrorAction SilentlyContinue
    if (Test-Path $OutDir) { Remove-Item -Recurse -Force $OutDir }
    Write-Host '  [ ok ] widget removed. The engine and its icons are untouched.' -ForegroundColor Green
    exit 0
}

$fw = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319'
$csc = Join-Path $fw 'csc.exe'
if (-not (Test-Path $csc)) { throw "The C# compiler that comes with Windows was not found at $csc" }

New-Item -ItemType Directory -Force $OutDir | Out-Null
Stop-Widget   # a running copy holds the .exe open

$refs = @(
    (Join-Path $fw 'WPF\PresentationFramework.dll'),
    (Join-Path $fw 'WPF\PresentationCore.dll'),
    (Join-Path $fw 'WPF\WindowsBase.dll'),
    (Join-Path $fw 'System.Xaml.dll'),
    (Join-Path $fw 'System.Management.dll')
) | ForEach-Object { "/reference:$_" }

$icon = Join-Path $Root 'assets\brand\1-app\windows\visionguard.ico'
$src = Join-Path $Root 'tools\widget\VisionGuardWidget.cs'
$cscArgs = @('/nologo', '/target:winexe', '/optimize+', "/out:$Exe", "/win32icon:$icon") + $refs + @($src)
$built = & $csc @cscArgs 2>&1
if ($LASTEXITCODE -ne 0) {
    $built | ForEach-Object { Write-Host "  $_" -ForegroundColor Red }
    throw 'The widget did not build; nothing was installed.'
}
Write-Host "  [ ok ] built $Exe" -ForegroundColor Green

$cmd = '"{0}" --root "{1}" --signin' -f $Exe, $Root
New-ItemProperty -Path $RunKey -Name $RunName -Value $cmd -PropertyType String -Force | Out-Null
Write-Host '  [ ok ] the widget opens at every sign-in (this user only)' -ForegroundColor Green

Start-Process -FilePath $Exe -ArgumentList @('--root', "`"$Root`"")
Write-Host '  [ ok ] widget started - top right of the desktop' -ForegroundColor Green
