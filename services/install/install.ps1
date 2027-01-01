# Installs Dactyl on Windows: dactyl-core, the window app, and Dactyl's files for it.
#
#   powershell -c "irm https://get.dactyl.fly/install.ps1 | iex"
#
# DACTYL_RELEASES_URL points at another release host. DACTYL_CHANNEL picks beta (default) or stable.
# DACTYL_UNSIGNED=1 skips the signature check, for a release host of your own.
# DACTYL_ALLOW_OLDER=1 installs a release that is older than the installed one.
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

# these three are copied from update.ps1: change both
function Read-Version([string]$text) {
    $m = [regex]::Match($text, "\A([0-9]+)\.([0-9]+)\.([0-9]+)(?:-([0-9A-Za-z.-]+))?\z")
    if (-not $m.Success) { Fail "not a version: '$text'" }
    $pre = @()
    if ($m.Groups[4].Success) { $pre = @($m.Groups[4].Value.Split(".")) }
    return @{ numbers = @(1, 2, 3 | ForEach-Object { [bigint]::Parse($m.Groups[$_].Value) }); pre = $pre }
}
function Compare-Version([string]$first, [string]$second) {
    $a = Read-Version $first
    $b = Read-Version $second
    foreach ($i in 0, 1, 2) {
        $by = [bigint]::Compare($a.numbers[$i], $b.numbers[$i])
        if ($by) { return $by }
    }
    if (-not $a.pre.Count -or -not $b.pre.Count) { return [int][bool]$b.pre.Count - [int][bool]$a.pre.Count }
    for ($i = 0; $i -lt [Math]::Min($a.pre.Count, $b.pre.Count); $i++) {
        $x = $a.pre[$i]
        $y = $b.pre[$i]
        $xn = $x -match "\A[0-9]+\z"
        $yn = $y -match "\A[0-9]+\z"
        if ($xn -and $yn) { $by = [bigint]::Compare([bigint]::Parse($x), [bigint]::Parse($y)) }
        elseif ($xn -or $yn) { $by = [int]$yn - [int]$xn }
        else { $by = [string]::CompareOrdinal($x, $y) }
        if ($by) { return $by }
    }
    return $a.pre.Count - $b.pre.Count
}
# stops unless ssh-keygen ran and said that the list in the folder is signed with the release key
function Assert-Signature($keygen, $dir) {
    [IO.File]::WriteAllText("$dir\signers", "$signer`n")
    foreach ($try in 1..5) {
        $code = $null
        $why = "ssh-keygen left no exit code"
        try {
            # not Process.StandardInput: with a UTF-8 console, 5.1 writes a byte order mark into it and the check fails
            $check = Start-Process -FilePath $keygen -NoNewWindow -Wait -PassThru -RedirectStandardInput "$dir\SHA256SUMS" `
                -ArgumentList "-Y verify -q -f `"$dir\signers`" -I dactyl-release -n dactyl-release -s `"$dir\SHA256SUMS.sig`""
            $code = $check.ExitCode
        } catch {
            # Start-Process throws this when the program ends before it could take hold of it
            $e = $_.Exception
            while ($e -and $e -isnot [InvalidOperationException]) { $e = $e.InnerException }
            if (-not $e) { throw }
            $why = $e.Message
        }
        if ($code -is [int]) {
            if ($code -ne 0) { Fail "the release signature does not verify. nothing was changed" }
            return
        }
        Start-Sleep -Milliseconds (100 * $try)
    }
    Fail "the release signature could not be checked. nothing was changed. $why"
}
# whether the first comes before the second, false when either cannot be read
function Test-Older([string]$first, [string]$second) {
    try { return (Compare-Version $first $second) -lt 0 } catch { return $false }
}

$tmp = Join-Path ([IO.Path]::GetTempPath()) "dactyl-install-$PID"
New-Item -ItemType Directory -Force $tmp | Out-Null
try {
    # every file below is checked against SHA256SUMS, and SHA256SUMS against the release key
    if ($env:DACTYL_UNSIGNED -eq "1") {
        Write-Host "signature check skipped (DACTYL_UNSIGNED=1)"
    } else {
        # dactyl update passes on the list it already checked, so both work from the same one
        if ($env:DACTYL_SUMS_DIR) {
            Copy-Item "$env:DACTYL_SUMS_DIR\SHA256SUMS", "$env:DACTYL_SUMS_DIR\SHA256SUMS.sig" $tmp
        } else {
            curl.exe -fsSL "$releases/SHA256SUMS" -o "$tmp\SHA256SUMS"
            if ($LASTEXITCODE) { Fail "cannot download the checksum list from $releases" }
            curl.exe -fsSL "$releases/SHA256SUMS.sig" -o "$tmp\SHA256SUMS.sig"
            if ($LASTEXITCODE) { Fail "this release is not signed" }
        }
        $keygen = Get-Command ssh-keygen.exe -ErrorAction SilentlyContinue | Select-Object -First 1
        if (-not $keygen) { Fail "needs ssh-keygen (Windows OpenSSH client) to check the release signature. DACTYL_UNSIGNED=1 installs without the check" }
        Assert-Signature $keygen.Source $tmp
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
    # Expand-Beside <archive> <folder> <leading folders to drop>: unpacks beside the folder
    function Expand-Beside($archive, $dest, $strip) {
        $new = "$dest.new"
        if (Test-Path $new) { Remove-Item -Recurse -Force $new }
        New-Item -ItemType Directory -Force $new | Out-Null
        $tarArgs = @("-xf", $archive, "-C", $new)
        if ($strip) { $tarArgs += "--strip-components=$strip" }
        & $tar @tarArgs
        if ($LASTEXITCODE) { Fail "cannot unpack $archive" }
    }
    function Switch-Folder($dest) {
        try {
            if (Test-Path $dest) { Remove-Item -Recurse -Force $dest }
        } catch {
            Fail "cannot replace $dest; close the Dactyl window and run this again"
        }
        Move-Item "$dest.new" $dest
    }
    function Test-File($path, $sha) { return (Test-Path $path) -and (Sha256 $path) -eq $sha }

    $last = $null
    try { $last = [IO.File]::ReadAllText("$share\release.json") | ConvertFrom-Json } catch { }

    # everything but dactyl-core is downloaded and checked before anything installed is replaced
    Get-Release "client/$channel.json" "client.json"
    $client = [IO.File]::ReadAllText("$tmp\client.json") | ConvertFrom-Json
    if ($env:DACTYL_ALLOW_OLDER -ne "1" -and (Test-Older $client.version $last.version)) {
        Fail "dactyl $($last.version) is installed and this release is $($client.version), which is older. nothing was changed. DACTYL_ALLOW_OLDER=1 installs it anyway"
    }
    Get-Release "core/latest.json" "core.json"
    $published = [IO.File]::ReadAllText("$tmp\core.json") | ConvertFrom-Json
    $core = $published.targets.$target
    if (-not $core.url) { Fail "there is no dactyl-core build for Windows yet, so nothing was installed" }
    Get-Release "core/install.ps1" "core-install.ps1"

    Get-Release "app/$channel.json" "app.json"
    $app = [IO.File]::ReadAllText("$tmp\app.json") | ConvertFrom-Json
    $t = $app.targets.$target
    $shim = $app.shims.$target
    if (-not $t.url -or -not $t.sha256) { Fail "no window app for $target in this release" }
    if (-not $shim.url -or -not $shim.sha256) { Fail "no hc shim for $target in this release" }
    $newApp = $last.app_sha256 -ne $t.sha256 -or -not (Test-Path "$share\app\herdr-app.exe")
    $newShim = -not (Test-File "$share\shim\hc.exe" $shim.sha256)
    if ($newApp -or $newShim) {
        # Windows does not replace a program that is running
        $open = Get-Process herdr-app -ErrorAction SilentlyContinue | Where-Object { $_.Path -and $_.Path.StartsWith("$share\", [StringComparison]::OrdinalIgnoreCase) }
        if ($open) { Fail "the Dactyl window is open; close it and run this again. terminals keep running" }
    }
    New-Item -ItemType Directory -Force $share | Out-Null
    if ($newApp) {
        Write-Host "downloading the window app (25 MB)"
        if (-not $last.version) {
            # from its code point, so this file stays ascii. the older console may not draw it
            $star = if ($env:WT_SESSION) { [char]::ConvertFromUtf32(0x2B50) + " " } else { "" }
            Write-Host "${star}Maybe leave a star on github.com/matmanna/dactyl?"
        }
        Get-File $t.url $t.sha256 "app.tar.gz"
        Expand-Beside "$tmp\app.tar.gz" "$share\app" 1
        if (-not (Test-Path "$share\app.new\herdr-app.exe")) { Fail "the window app download holds no herdr-app.exe" }
    }
    if ($newShim) { Get-File $shim.url $shim.sha256 "hc.exe" }

    Get-File $client.url $client.sha256 "client.tar.gz"
    Expand-Beside "$tmp\client.tar.gz" "$share\client" 0
    Get-Release "uninstall.ps1" "uninstall.ps1"
    Get-Release "update.ps1" "update.ps1"

    # an unchanged core is left alone, and so is a newer one: its own updater refuses an older one
    $coreExe = Join-Path $coreDir "dactyl-core.exe"
    $haveCore = ""
    try { if (Test-Path $coreExe) { $haveCore = [string](& $coreExe --version) } } catch { }
    if (Test-Older $published.version ($haveCore -replace "^dcore ", "")) {
        Write-Host "kept ${haveCore}: this release has $($published.version), which is older"
    } elseif ($last.core_sha256 -ne $core.sha256 -or $haveCore -ne "dcore $($published.version)") {
        $env:DACTYL_RELEASES_URL = $releases
        $env:DC_MANIFEST = "$tmp\core.json"
        powershell -NoProfile -ExecutionPolicy Bypass -File "$tmp\core-install.ps1"
        $failed = $LASTEXITCODE
        $env:DC_MANIFEST = $null
        if ($failed) { Fail "installing dactyl-core failed (see above)" }
        if (-not (Test-Path $coreExe)) { Fail "dactyl-core.exe is not in $coreDir" }
    }
    if ($newApp) { Switch-Folder "$share\app" }
    if ($newShim) {
        New-Item -ItemType Directory -Force "$share\shim" | Out-Null
        Copy-Item -Force "$tmp\hc.exe" "$share\shim\hc.exe"
    }
    Switch-Folder "$share\client"
    Write-Host "dactyl $($client.version), window app $($app.version)"

    # Dactyl's layout, themes and mods go into an app home of their own, so Herdr's is left alone.
    $src = Join-Path $share "client\clients\linux"
    foreach ($d in "mods", "themes", "dactyl") { New-Item -ItemType Directory -Force (Join-Path $appHome $d) | Out-Null }
    Copy-Item -Force "$src\theme\*.json" "$appHome\themes"
    foreach ($mod in Get-ChildItem "$src\mods" -Directory) {
        $to = Join-Path $appHome "mods\$($mod.Name)"
        New-Item -ItemType Directory -Force $to | Out-Null
        Copy-Item -Recurse -Force "$($mod.FullName)\*" $to
        Copy-Item -Force "$src\shared\*.js" $to
    }
    if (-not (Test-File "$appHome\mods\dactyl-core-switch\hc.exe" $shim.sha256)) {
        Copy-Item -Force "$share\shim\hc.exe" "$appHome\mods\dactyl-core-switch\hc.exe"
    }
    if (Test-Path "$appHome\dactyl\icons") { Remove-Item -Recurse -Force "$appHome\dactyl\icons" }
    Copy-Item -Recurse -Force "$src\icons" "$appHome\dactyl\icons"
    Copy-Item -Force "$src\assets\dactyl.png" "$appHome\dactyl\icons\app.png"
    Copy-Item -Force "$src\assets\sleep.svg" "$appHome\dactyl\icons\sleep.svg"
    if (-not (Test-Path "$appHome\dactyl\sequences.json")) { Copy-Item "$src\assets\sequences.json" "$appHome\dactyl\sequences.json" }

    # a new home opens in Dactyl's layout with its own welcome, not herdr-app's
    if (-not (Test-Path "$appHome\shared.json") -and -not (Test-Path "$appHome\view.json")) {
        $utf8 = New-Object Text.UTF8Encoding $false
        [IO.File]::WriteAllText("$appHome\shared.json", '{"layout": "dactyl", "frame.welcomed": "dactyl", "dactyl.first_run": true}' + "`n", $utf8)
    }
    # herdr-app announces its own version when it differs from last_run. Dactyl's what's new is the one notice after an update
    [IO.File]::WriteAllText("$appHome\update-notes.json", '{"last_run": "' + $app.version + '", "presented": []}' + "`n", (New-Object Text.UTF8Encoding $false))
    # layouts, keys, programs and settings are merged into what the home already holds
    powershell -NoProfile -ExecutionPolicy Bypass -File "$src\setup\merge.ps1" $src $appHome
    if ($LASTEXITCODE) { Fail "setting up $appHome failed (see above)" }

    # the launcher: the window gets its own home, and reaches dactyl-core through the hc shim
    # it is ascii, so the profile folder, which can have any letter in it, is left to cmd to fill in
    # start gives the window its log only with /b. cmd starts nothing when it cannot open the log, which a window that hangs still holds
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
set "REX_BLOCK="
"%LOCALAPPDATA%\Programs\dactyl\app\herdr-app.exe" status >nul 2>&1
if not errorlevel 1 (
  "%LOCALAPPDATA%\Programs\dactyl\app\herdr-app.exe" do mod.open --name dactyl-raise >nul 2>&1
  echo Dactyl is already running
  exit /b 0
)
set "DACTYL_LOG=%HERDR_APP_HOME%\app.log"
type nul 2>nul >"%DACTYL_LOG%" || set "DACTYL_LOG=nul"
start "" /b "%LOCALAPPDATA%\Programs\dactyl\app\herdr-app.exe" >"%DACTYL_LOG%" 2>&1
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

    Copy-Item -Force "$tmp\uninstall.ps1" "$share\uninstall.ps1"
    Copy-Item -Force "$tmp\update.ps1" "$share\update.ps1"

    # beside dactyl-core, which is on PATH. one line, as an update rewrites this file while cmd reads it.
    # exit /b with no number loses the updater's exit code under cmd /c.
    # powershell by its full path: cmd looks in the current folder first
    $command = @"
@echo off
if /i "%~1"=="update" ("%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "%LOCALAPPDATA%\Programs\dactyl\update.ps1" %2 %3 %4 && exit /b 0 || exit /b 1)
echo dactyl: only "dactyl update" works on Windows so far. for terminals, use dcore 1>&2
exit /b 2
"@
    [IO.File]::WriteAllText("$coreDir\dactyl.cmd", $command.Replace("`r`n", "`n").Replace("`n", "`r`n") + "`r`n", [Text.Encoding]::ASCII)

    # written last: an install that stopped halfway still counts as the old version
    $record = [ordered]@{ version = $client.version; channel = $channel; releases = $releases; core_sha256 = $core.sha256; app_sha256 = $t.sha256 }
    if ($env:DC_INSTALL_DIR) { $record.core_dir = $coreDir }
    [IO.File]::WriteAllText("$share\release.json.new", ($record | ConvertTo-Json) + "`n", (New-Object Text.UTF8Encoding $false))
    Move-Item -Force "$share\release.json.new" "$share\release.json"

    if ($last.version) {
        Write-Host "updated from $($last.version). close the Dactyl window and open it again to use the new one: terminals keep running"
    } else {
        Write-Host "installed. open Dactyl from the Start menu, or run: $share\dactyl-app.cmd"
        Write-Host "to update it, in a new terminal: dactyl update"
        Write-Host "to remove it: powershell -ExecutionPolicy Bypass -File `"$share\uninstall.ps1`""
    }
} finally {
    Remove-Item -Recurse -Force $tmp -ErrorAction SilentlyContinue
}
}
