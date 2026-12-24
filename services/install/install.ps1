# Installs Dactyl on Windows: dactyl-core, the window app, and Dactyl's files for it.
#
#   powershell -c "irm https://get.dactyl.fly/install.ps1 | iex"
#
# DACTYL_RELEASES_URL points at another release host. DACTYL_CHANNEL picks beta (default) or stable.
# DACTYL_UNSIGNED=1 skips the signature check, for a release host of your own.
# Everything lands in %LOCALAPPDATA%\Programs\dactyl, %LOCALAPPDATA%\Programs\dactyl-core and
# %USERPROFILE%\.herdr-app-dactyl. A herdr-app or herdr-core you already have is not touched.

# Its own scope: under `irm | iex` it would otherwise set the caller's variables.
& {
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"

# throw, not exit: under `irm | iex`, exit would close the person's window.
function Fail($why) { throw "dactyl: $why" }

$releases = if ($env:DACTYL_RELEASES_URL) { $env:DACTYL_RELEASES_URL.TrimEnd("/") } else { "https://get.dactyl.fly/releases" }
$channel = if ($env:DACTYL_CHANNEL) { $env:DACTYL_CHANNEL } else { "beta" }
$share = Join-Path $env:LOCALAPPDATA "Programs\dactyl"
$coreDir = if ($env:DC_INSTALL_DIR) { $env:DC_INSTALL_DIR } else { Join-Path $env:LOCALAPPDATA "Programs\dactyl-core" }
if ($env:DC_INSTALL_DIR -match '[^\x00-\x7F]') { Fail "DC_INSTALL_DIR can have only ASCII characters in it" }
$appHome = Join-Path $env:USERPROFILE ".herdr-app-dactyl"
$menu = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs"
$signer = "dactyl-release ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIOWete7jYfCfoctBsogzyeAr9Si/BL26/N/eXeho2FIc"
$target = "windows-x86_64"

$arch = if ($env:PROCESSOR_ARCHITEW6432) { $env:PROCESSOR_ARCHITEW6432 } else { $env:PROCESSOR_ARCHITECTURE }
if ($arch -ne "AMD64") { Fail "no build for $arch Windows yet (x64 only)" }
# Windows' own tar opens zips and gzip files; Git Bash's, often first on PATH, can't.
$tar = Join-Path $env:SystemRoot "System32\tar.exe"
if (-not (Get-Command curl.exe -ErrorAction SilentlyContinue) -or -not (Test-Path $tar)) {
    Fail "needs curl.exe and tar.exe (Windows 10 1803 or newer)"
}

# .NET, not Get-FileHash: that one fails when PowerShell 7 starts 5.1.
function Sha256($path) {
    $stream = [IO.File]::OpenRead($path)
    try { return -join ([Security.Cryptography.SHA256]::Create().ComputeHash($stream) | ForEach-Object { $_.ToString("x2") }) } finally { $stream.Close() }
}

$tmp = Join-Path ([IO.Path]::GetTempPath()) "dactyl-install-$PID"
New-Item -ItemType Directory -Force $tmp | Out-Null
try {
    # every file below is checked against SHA256SUMS, and SHA256SUMS against the release key
    if ($env:DACTYL_UNSIGNED -eq "1") {
        Write-Host "signature check skipped (DACTYL_UNSIGNED=1)"
    } else {
        curl.exe -fsSL "$releases/SHA256SUMS" -o "$tmp\SHA256SUMS"
        if ($LASTEXITCODE) { Fail "cannot download the checksum list from $releases" }
        curl.exe -fsSL "$releases/SHA256SUMS.sig" -o "$tmp\SHA256SUMS.sig"
        if ($LASTEXITCODE) { Fail "this release is not signed" }
        $keygen = Get-Command ssh-keygen.exe -ErrorAction SilentlyContinue
        if (-not $keygen) { Fail "needs ssh-keygen (Windows OpenSSH client) to check the release signature. DACTYL_UNSIGNED=1 installs without the check" }
        [IO.File]::WriteAllText("$tmp\signers", "$signer`n")
        $psi = New-Object Diagnostics.ProcessStartInfo
        $psi.FileName = $keygen.Source
        $psi.Arguments = "-Y verify -q -f `"$tmp\signers`" -I dactyl-release -n dactyl-release -s `"$tmp\SHA256SUMS.sig`""
        $psi.RedirectStandardInput = $true
        $psi.UseShellExecute = $false
        $psi.CreateNoWindow = $true
        $p = [Diagnostics.Process]::Start($psi)
        $bytes = [IO.File]::ReadAllBytes("$tmp\SHA256SUMS")
        $p.StandardInput.BaseStream.Write($bytes, 0, $bytes.Length)
        $p.StandardInput.Close()
        $p.WaitForExit()
        if ($p.ExitCode) { Fail "the release signature does not verify" }
    }

    # Get-Release <path> <file name>: downloads releases/<path>, and checks it when a checksum list is in use
    function Get-Release($path, $name) {
        curl.exe -fsSL "$releases/$path" -o "$tmp\$name"
        if ($LASTEXITCODE) { Fail "cannot download $releases/$path" }
        if (-not (Test-Path "$tmp\SHA256SUMS")) { return }
        $want = $null
        foreach ($line in [IO.File]::ReadAllLines("$tmp\SHA256SUMS")) {
            $f = $line -split "\s+", 2
            if ($f.Count -eq 2 -and $f[1].TrimStart("*") -eq $path) { $want = $f[0] }
        }
        if (-not $want -or (Sha256 "$tmp\$name") -ne $want) { Fail "$path does not match the signed checksum list" }
    }
    # Get-File <url> <sha256> <file name>: for files whose hash a checked manifest gives
    function Get-File($url, $sha, $name) {
        curl.exe -fsSL $url -o "$tmp\$name"
        if ($LASTEXITCODE) { Fail "cannot download $url" }
        if ((Sha256 "$tmp\$name") -ne $sha) { Fail "$url does not match its checksum" }
    }
    # Unpack <archive> <folder> <leading folders to drop>: replaces the folder only once the archive has unpacked
    function Unpack($archive, $dest, $strip) {
        $new = "$dest.new"
        if (Test-Path $new) { Remove-Item -Recurse -Force $new }
        New-Item -ItemType Directory -Force $new | Out-Null
        $tarArgs = @("-xf", $archive, "-C", $new)
        if ($strip) { $tarArgs += "--strip-components=$strip" }
        & $tar @tarArgs
        if ($LASTEXITCODE) { Fail "cannot unpack $archive" }
        try {
            if (Test-Path $dest) { Remove-Item -Recurse -Force $dest }
        } catch {
            Fail "cannot replace $dest; close the Dactyl window and run this again"
        }
        Move-Item $new $dest
    }

    Get-Release "core/latest.json" "core-check.json"
    $published = [IO.File]::ReadAllText("$tmp\core-check.json") | ConvertFrom-Json
    if (-not $published.targets.$target.url) { Fail "there is no dactyl-core build for Windows yet, so nothing was installed" }

    Get-Release "core/install.ps1" "core-install.ps1"
    Get-Release "core/latest.json" "core.json"
    $env:DACTYL_RELEASES_URL = $releases
    $env:DC_MANIFEST = "$tmp\core.json"
    powershell -NoProfile -ExecutionPolicy Bypass -File "$tmp\core-install.ps1"
    if ($LASTEXITCODE) { Fail "installing dactyl-core failed (see above)" }
    $coreExe = Join-Path $coreDir "dactyl-core.exe"
    if (-not (Test-Path $coreExe)) { Fail "dactyl-core.exe is not in $coreDir" }

    Get-Release "app/$channel.json" "app.json"
    $app = [IO.File]::ReadAllText("$tmp\app.json") | ConvertFrom-Json
    $t = $app.targets.$target
    $shim = $app.shims.$target
    if (-not $t.url -or -not $t.sha256) { Fail "no window app for $target in this release" }
    if (-not $shim.url -or -not $shim.sha256) { Fail "no hc shim for $target in this release" }
    Write-Host "downloading the window app (25 MB)"
    Get-File $t.url $t.sha256 "app.tar.gz"
    New-Item -ItemType Directory -Force $share | Out-Null
    Unpack "$tmp\app.tar.gz" "$share\app" 1
    if (-not (Test-Path "$share\app\herdr-app.exe")) { Fail "the window app download holds no herdr-app.exe" }
    New-Item -ItemType Directory -Force "$share\shim" | Out-Null
    Get-File $shim.url $shim.sha256 "hc.exe"
    Copy-Item -Force "$tmp\hc.exe" "$share\shim\hc.exe"

    Get-Release "client/$channel.json" "client.json"
    $client = [IO.File]::ReadAllText("$tmp\client.json") | ConvertFrom-Json
    Get-File $client.url $client.sha256 "client.tar.gz"
    Unpack "$tmp\client.tar.gz" "$share\client" 0
    Write-Host "dactyl $($client.version), window app $($app.version)"

    # Dactyl's layout, themes and mods go into an app home of their own, so Herdr's is left alone.
    $src = Join-Path $share "client\clients\linux"
    foreach ($d in "layouts", "mods", "themes", "dactyl") { New-Item -ItemType Directory -Force (Join-Path $appHome $d) | Out-Null }
    Copy-Item -Force "$src\theme\*.json" "$appHome\themes"
    Copy-Item -Force "$src\layout\*.json" "$appHome\layouts"
    foreach ($mod in Get-ChildItem "$src\mods" -Directory) {
        $to = Join-Path $appHome "mods\$($mod.Name)"
        New-Item -ItemType Directory -Force $to | Out-Null
        Copy-Item -Recurse -Force "$($mod.FullName)\*" $to
        Copy-Item -Force "$src\shared\*.js" $to
    }
    Copy-Item -Force "$share\shim\hc.exe" "$appHome\mods\dactyl-core-switch\hc.exe"
    if (Test-Path "$appHome\dactyl\icons") { Remove-Item -Recurse -Force "$appHome\dactyl\icons" }
    Copy-Item -Recurse -Force "$src\icons" "$appHome\dactyl\icons"
    Copy-Item -Force "$src\assets\dactyl.png" "$appHome\dactyl\icons\app.png"
    Copy-Item -Force "$src\assets\sleep.svg" "$appHome\dactyl\icons\sleep.svg"
    if (-not (Test-Path "$appHome\dactyl\sequences.json")) { Copy-Item "$src\assets\sequences.json" "$appHome\dactyl\sequences.json" }

    # keys, programs and first-run settings are merged into what the home already holds
    function ConvertTo-Hash($o) {
        if ($o -is [System.Management.Automation.PSCustomObject]) {
            $h = [ordered]@{}
            foreach ($p in $o.PSObject.Properties) { $h[$p.Name] = ConvertTo-Hash $p.Value }
            return $h
        }
        if ($o -is [array]) { return , @($o | ForEach-Object { ConvertTo-Hash $_ }) }
        return $o
    }
    function Read-Json($path) {
        if (Test-Path $path) {
            $raw = [IO.File]::ReadAllText($path)
            if ($raw.Trim()) { return ConvertTo-Hash ($raw | ConvertFrom-Json) }
        }
        return [ordered]@{}
    }
    function Write-Json($path, $o) {
        [IO.File]::WriteAllText($path, (($o | ConvertTo-Json -Depth 30) + "`n"), (New-Object Text.UTF8Encoding $false))
    }
    $keys = Read-Json "$appHome\keys.json"
    $ours = Read-Json "$src\keys.json"
    foreach ($scope in @($ours.Keys)) {
        if (-not $keys.Contains($scope)) { $keys[$scope] = [ordered]@{} }
        foreach ($k in @($ours[$scope].Keys)) { $keys[$scope][$k] = $ours[$scope][$k] }
    }
    Write-Json "$appHome\keys.json" $keys
    $programs = Read-Json "$appHome\programs.json"
    $ourPrograms = Read-Json "$src\programs.json"
    if (-not $programs.Contains("programs")) { $programs["programs"] = [ordered]@{} }
    if ($ourPrograms.Contains("programs")) {
        foreach ($k in @($ourPrograms["programs"].Keys)) { $programs["programs"][$k] = $ourPrograms["programs"][$k] }
    }
    Write-Json "$appHome\programs.json" $programs
    $settings = Read-Json "$appHome\settings.json"
    if (-not $settings.Contains("telemetry")) {
        $settings["telemetry"] = $false
        Write-Json "$appHome\settings.json" $settings
    }
    # a new home opens in Dactyl's layout with its own welcome, not herdr-app's
    if (-not (Test-Path "$appHome\shared.json") -and -not (Test-Path "$appHome\view.json")) {
        Write-Json "$appHome\shared.json" ([ordered]@{ "layout" = "dactyl"; "frame.welcomed" = "dactyl"; "dactyl.first_run" = $true })
        Write-Json "$appHome\update-notes.json" ([ordered]@{ "last_run" = "$($app.version)"; "presented" = @() })
    }

    # the launcher: the window gets its own home, and reaches dactyl-core through the hc shim
    # it is ascii, so the profile folder, which can have any letter in it, is left to cmd to fill in
    $coreCmd = if ($env:DC_INSTALL_DIR) { $coreExe } else { "%LOCALAPPDATA%\Programs\dactyl-core\dactyl-core.exe" }
    $launcher = @"
@echo off
setlocal
set "HERDR_APP_HOME=%USERPROFILE%\.herdr-app-dactyl"
set "HERDR_CORE_DIRS=%LOCALAPPDATA%\Programs\dactyl\shim"
set "HERDR_APP_NO_UPDATE=1"
set "DACTYL_CORE=$coreCmd"
set "HC_SCOPE="
set "HC_RUNTIME="
set "HC_TERMINAL_ID="
set "HC_TERMINAL_SOCKET="
set "HC_SOCKET="
set "DC_SCOPE="
set "DC_RUNTIME="
set "DC_TERMINAL_ID="
set "DC_TERMINAL_SOCKET="
"%LOCALAPPDATA%\Programs\dactyl\app\herdr-app.exe" status >nul 2>&1
if not errorlevel 1 (
  echo Dactyl is already running
  exit /b 0
)
start "" "%LOCALAPPDATA%\Programs\dactyl\app\herdr-app.exe"
timeout /t 4 /nobreak >nul
"%LOCALAPPDATA%\Programs\dactyl\app\herdr-app.exe" status 2>nul | findstr /r /c:"layout.*dactyl" >nul || "%LOCALAPPDATA%\Programs\dactyl\app\herdr-app.exe" do layout.switch --name dactyl >nul 2>&1
exit /b 0
"@
    [IO.File]::WriteAllText("$share\dactyl-app.cmd", $launcher.Replace("`r`n", "`n").Replace("`n", "`r`n"), [Text.Encoding]::ASCII)

    # an icon for the menu entry: a png inside an ico file, which Windows reads from Vista on
    $png = [IO.File]::ReadAllBytes("$src\assets\dactyl.png")
    $ms = New-Object IO.MemoryStream
    $w = New-Object IO.BinaryWriter $ms
    $w.Write([uint16]0); $w.Write([uint16]1); $w.Write([uint16]1)
    $w.Write([byte]0); $w.Write([byte]0); $w.Write([byte]0); $w.Write([byte]0)
    $w.Write([uint16]1); $w.Write([uint16]32); $w.Write([uint32]$png.Length); $w.Write([uint32]22)
    $w.Write($png)
    $w.Flush()
    [IO.File]::WriteAllBytes("$share\dactyl.ico", $ms.ToArray())

    $ws = New-Object -ComObject WScript.Shell
    $lnk = $ws.CreateShortcut((Join-Path $menu "Dactyl.lnk"))
    $lnk.TargetPath = "$share\dactyl-app.cmd"
    $lnk.WorkingDirectory = $env:USERPROFILE
    $lnk.WindowStyle = 7
    $lnk.IconLocation = "$share\dactyl.ico"
    $lnk.Description = "Terminal for coding agents"
    $lnk.Save()

    Get-Release "uninstall.ps1" "uninstall.ps1"
    Copy-Item -Force "$tmp\uninstall.ps1" "$share\uninstall.ps1"

    Write-Host "installed. open Dactyl from the Start menu, or run: $share\dactyl-app.cmd"
    Write-Host "to remove it: powershell -ExecutionPolicy Bypass -File $share\uninstall.ps1"
} finally {
    Remove-Item -Recurse -Force $tmp -ErrorAction SilentlyContinue
}
}
