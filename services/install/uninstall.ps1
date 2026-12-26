# Removes what install.ps1 put on this machine.
#
#   powershell -ExecutionPolicy Bypass -File uninstall.ps1 [-All] [-Yes]
#
# Without -All it removes the window app, Dactyl's files and the Start menu entry, and leaves
# dactyl-core and your terminals running. -All also stops dactyl-core, which ends its terminals,
# and removes it and the window's settings (%USERPROFILE%\.herdr-app-dactyl). Other files in
# dactyl-core's folder stay. Without -All, a dactyl-core folder of your own choice stays recorded
# in release.json, so a later -All finds it. It asks first unless -Yes is given. Nothing of Herdr's is touched.
param([switch]$All, [switch]$Yes)
$ErrorActionPreference = "Stop"

$share = Join-Path $env:LOCALAPPDATA "Programs\dactyl"
$usualDir = Join-Path $env:LOCALAPPDATA "Programs\dactyl-core"
$coreDir = if ($env:DC_INSTALL_DIR) { $env:DC_INSTALL_DIR } else { $usualDir }
$record = $null
try { $record = [IO.File]::ReadAllText("$share\release.json") | ConvertFrom-Json } catch { }
if ($record.core_dir -and -not $env:DC_INSTALL_DIR) { $coreDir = $record.core_dir }
$appHome = Join-Path $env:USERPROFILE ".herdr-app-dactyl"
$shortcut = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs\Dactyl.lnk"

$running = Get-Process herdr-app -ErrorAction SilentlyContinue | Where-Object { $_.Path -and $_.Path.StartsWith($share, [StringComparison]::OrdinalIgnoreCase) }
if ($running) { throw "dactyl: the Dactyl window is open; close it and run this again" }

if ($All -and -not $Yes) {
    Write-Host "This stops dactyl-core, which ends every terminal it runs, and removes:"
    Write-Host "  $share"
    Write-Host "  $appHome"
    Write-Host "  dactyl-core's own files in $coreDir (any other file there stays)"
    # with its input closed Read-Host gives nothing at all, which -notmatch does not count as a no
    if (-not ((Read-Host "Continue? [y/N]") -match "^[yY]")) { Write-Host "nothing removed"; exit 0 }
}

function Sha256($path) {
    $stream = [IO.File]::OpenRead($path)
    try { return -join ([Security.Cryptography.SHA256]::Create().ComputeHash($stream) | ForEach-Object { $_.ToString("x2") }) } finally { $stream.Close() }
}

if (Test-Path $shortcut) { Remove-Item -Force $shortcut }
if (Test-Path "$coreDir\dactyl.cmd") { Remove-Item -Force "$coreDir\dactyl.cmd" }
if (Test-Path $share) { Remove-Item -Recurse -Force $share }
if ($coreDir -ne $usualDir -and (Test-Path -LiteralPath $coreDir)) {
    # no version in it: install.ps1 and update.ps1 take that as nothing installed
    New-Item -ItemType Directory -Force $share | Out-Null
    [IO.File]::WriteAllText("$share\release.json", (@{ core_dir = $coreDir } | ConvertTo-Json) + "`n", (New-Object Text.UTF8Encoding $false))
}
Write-Host "removed the window app and Dactyl's files"

if ($All) {
    $exe = Join-Path $coreDir "dactyl-core.exe"
    if (Test-Path $exe) {
        # under "Stop", 5.1 turns a line on its error output into an error of its own
        $ErrorActionPreference = "Continue"
        & $exe server stop 2>&1 | Out-Null
        $ErrorActionPreference = "Stop"
    }
    # dcore.exe is a link to dactyl-core.exe, unless another program put its own there
    $dcore = Join-Path $coreDir "dcore.exe"
    if ((Test-Path -LiteralPath $dcore) -and (Test-Path -LiteralPath $exe) -and (Sha256 $dcore) -eq (Sha256 $exe)) { Remove-Item -Force -LiteralPath $dcore }
    # the folder can hold other programs: only what core/distribution/install.ps1 and dactyl-core's updater put there goes
    $files = "dactyl-core.exe", ".update.lock", "conpty\conpty.dll", "conpty\x64\OpenConsole.exe", "THIRD-PARTY-NOTICES\dactyl-core.txt",
        "THIRD-PARTY-NOTICES\Microsoft.Windows.Console.ConPTY-LICENSE.txt", "THIRD-PARTY-NOTICES\Microsoft.Windows.Console.ConPTY-NOTICE.md"
    foreach ($file in $files) {
        $path = Join-Path $coreDir $file
        if (Test-Path -LiteralPath $path) { Remove-Item -Force -LiteralPath $path }
    }
    $aside = "\A(dactyl-core\.exe|dcore\.exe|conpty\.dll|OpenConsole\.exe)\.(old|new|failed|keep)-[0-9]+-[0-9a-f]{32}\z"
    foreach ($folder in "$coreDir\conpty\x64", "$coreDir\conpty", "$coreDir\THIRD-PARTY-NOTICES", $coreDir) {
        if (-not (Test-Path -LiteralPath $folder)) { continue }
        Get-ChildItem -Force -LiteralPath $folder | Where-Object { $_.Name -match $aside } | Remove-Item -Force
        if (-not (Get-ChildItem -Force -LiteralPath $folder)) { Remove-Item -Force -LiteralPath $folder }
    }
    if (Test-Path $appHome) { Remove-Item -Recurse -Force $appHome }
    if (Test-Path -LiteralPath $coreDir) {
        Write-Host "left $coreDir and its PATH entry: other files are in it"
    } else {
        $key = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey("Environment", $true)
        $raw = [string]$key.GetValue("Path", "", [Microsoft.Win32.RegistryValueOptions]::DoNotExpandEnvironmentNames)
        $kept = $raw -split ";" | Where-Object { $_ -and $_.Trim().TrimEnd("\") -ine $coreDir.TrimEnd("\") }
        $kind = if ($key.GetValueNames() -contains "Path") { $key.GetValueKind("Path") } else { [Microsoft.Win32.RegistryValueKind]::ExpandString }
        $key.SetValue("Path", ($kept -join ";"), $kind)
        $key.Close()
    }
    if (Test-Path $share) { Remove-Item -Recurse -Force $share }
    Write-Host "removed dactyl-core and the window's settings"
}
