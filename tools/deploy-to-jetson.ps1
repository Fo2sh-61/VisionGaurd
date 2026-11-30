# Copy this PC's VisionGuard changes to the Jetson (spec 034 / 033).
#
# YOU run this, from this PC. It is a DRY RUN until you add -Go: without -Go it only
# prints what it would copy. It never touches engine.yaml (the Jetson keeps its own
# relay settings), never restarts anything, and never runs a command on the Jetson.
#
#     .\tools\deploy-to-jetson.ps1                 list what would be copied
#     .\tools\deploy-to-jetson.ps1 -Go             copy it (asks nothing; use after reading the list)
#     .\tools\deploy-to-jetson.ps1 -Go -Console    also build the console here and copy web/dist
#
# The Jetson's copy is not a git checkout (it records its commit in INSTALLED_COMMIT),
# so the list is "everything changed since that commit", taken from git here.
# After copying, the script prints the few commands to run ON the Jetson.

[CmdletBinding()]
param(
    [string]$Address = '192.168.1.10',
    [string]$User = 'visionguard',
    [string]$Since = 'a0e4526',
    [switch]$Go,
    [switch]$Console
)

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$Target = "$User@$Address"
$Dir = '/home/' + $User + '/visionguard'

# Only what a box runs. Never: tests, specs, the website, the directory service,
# the phone app, design files, and above all not engine/engine.yaml.
$Include = @('engine/vg', 'engine/tools', 'tools', 'deploy', 'launch.sh', 'assets/visionguard.png', 'assets/visionguard-control.png')
# The developer console and its Supabase client belong on the owner's PC only (spec 032).
$Exclude = @('engine/tools/dev_console.py', 'engine/vg/developer/accounts.py', 'engine/engine.yaml', 'tools/deploy-to-jetson.ps1', 'tools/install_brand_icons.py',
             'tools/install-shortcut.ps1', 'tools/build_website.mjs', 'tools/phone_audit.js',
             'tools/check_parity.py', 'tools/p2p-test.html')

$changed = @(git diff --name-only $Since -- @Include) + @(git ls-files --others --exclude-standard -- @Include)
$files = $changed | Where-Object { $_ -and ($Exclude -notcontains $_) -and (Test-Path $_) -and ($_ -notmatch '__pycache__|\.pyc$') } | Sort-Object -Unique

Write-Host ''
Write-Host "  Jetson: $Target   (changes since $Since)" -ForegroundColor Cyan
foreach ($f in $files) { Write-Host "    $f" }
Write-Host "  $($files.Count) files." -ForegroundColor Cyan
if ($Console) { Write-Host '    + web/dist (the console, built here with the default base path)' }

if (-not $Go) {
    Write-Host ''
    Write-Host '  Dry run. Nothing was copied. Add -Go to copy.' -ForegroundColor Yellow
    exit 0
}

foreach ($f in $files) {
    $remote = "$Dir/$f"
    $remoteDir = $remote.Substring(0, $remote.LastIndexOf('/'))
    & ssh $Target "mkdir -p '$remoteDir'"
    if ($LASTEXITCODE -ne 0) { throw "could not create $remoteDir on the Jetson" }
    & scp -q $f "${Target}:$remote"
    if ($LASTEXITCODE -ne 0) { throw "copy failed for $f" }
}

if ($Console) {
    Push-Location (Join-Path $Root 'web')
    try {
        # npm writes its chunk-size warning to stderr; with 'Stop' that would abort a good build.
        $ErrorActionPreference = 'Continue'
        & npm.cmd run build 2>&1 | Out-Host
        $built = $LASTEXITCODE
        $ErrorActionPreference = 'Stop'
        if ($built -ne 0) { throw 'the console build failed' }
    } finally { Pop-Location }
    & ssh $Target "mkdir -p '$Dir/web/dist'"
    & scp -q -r (Join-Path $Root 'web/dist/*') "${Target}:$Dir/web/dist/"
    if ($LASTEXITCODE -ne 0) { throw 'copying web/dist failed' }
}

Write-Host ''
Write-Host '  Copied. Now, ON the Jetson:' -ForegroundColor Green
Write-Host '    cd ~/visionguard'
Write-Host '    chmod +x launch.sh tools/*.sh'
Write-Host '    tools/install-control.sh                 # adds the "VisionGuard Control" icon + the start/stop permission'
Write-Host '    sudo systemctl restart visionguard       # so the engine reports where it runs, and the website link'
