# Removes what install.ps1 put on this machine.
#
#   powershell -ExecutionPolicy Bypass -File uninstall.ps1 [-All] [-Yes]
#
# Without -All it removes the window app, Dactyl's files and the Start menu entry, and leaves
# dactyl-core and your terminals running. -All also stops dactyl-core, which ends its terminals,
# and removes it and the window's settings (%USERPROFILE%\.herdr-app-dactyl). It asks first
# unless -Yes is given. Nothing of Herdr's is touched.
param([switch]$All, [switch]$Yes)
$ErrorActionPreference = "Stop"

$share = Join-Path $env:LOCALAPPDATA "Programs\dactyl"
$coreDir = if ($env:DC_INSTALL_DIR) { $env:DC_INSTALL_DIR } else { Join-Path $env:LOCALAPPDATA "Programs\dactyl-core" }
$record = $null
try { $record = [IO.File]::ReadAllText("$share\release.json") | ConvertFrom-Json } catch { }
if ($record.core_dir -and -not $env:DC_INSTALL_DIR) { $coreDir = $record.core_dir }
$appHome = Join-Path $env:USERPROFILE ".herdr-app-dactyl"
$shortcut = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs\Dactyl.lnk"

$running = Get-Process herdr-app -ErrorAction SilentlyContinue | Where-Object { $_.Path -and $_.Path.StartsWith($share, [StringComparison]::OrdinalIgnoreCase) }
if ($running) { throw "dactyl: the Dactyl window is open; close it and run this again" }

if ($All -and -not $Yes) {
    Write-Host "This stops dactyl-core, which ends every terminal it runs, and deletes $appHome."
    if ((Read-Host "Continue? [y/N]") -notmatch "^[yY]") { Write-Host "nothing removed"; exit 0 }
}

if (Test-Path $shortcut) { Remove-Item -Force $shortcut }
if (Test-Path "$coreDir\dactyl.cmd") { Remove-Item -Force "$coreDir\dactyl.cmd" }
if (Test-Path $share) { Remove-Item -Recurse -Force $share }
Write-Host "removed the window app and Dactyl's files"

if ($All) {
    $exe = Join-Path $coreDir "dactyl-core.exe"
    if (Test-Path $exe) {
        # under "Stop", 5.1 turns a line on its error output into an error of its own
        $ErrorActionPreference = "Continue"
        & $exe server stop 2>&1 | Out-Null
        $ErrorActionPreference = "Stop"
    }
    if (Test-Path $coreDir) { Remove-Item -Recurse -Force $coreDir }
    if (Test-Path $appHome) { Remove-Item -Recurse -Force $appHome }
    $key = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey("Environment", $true)
    $raw = [string]$key.GetValue("Path", "", [Microsoft.Win32.RegistryValueOptions]::DoNotExpandEnvironmentNames)
    $kept = $raw -split ";" | Where-Object { $_ -and $_.Trim().TrimEnd("\") -ine $coreDir.TrimEnd("\") }
    $kind = if ($key.GetValueNames() -contains "Path") { $key.GetValueKind("Path") } else { [Microsoft.Win32.RegistryValueKind]::ExpandString }
    $key.SetValue("Path", ($kept -join ";"), $kind)
    $key.Close()
    Write-Host "removed dactyl-core and the window's settings"
}
