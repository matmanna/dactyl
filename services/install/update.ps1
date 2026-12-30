# Updates an installed Dactyl on Windows: dactyl-core, the window app and Dactyl's files, together.
#
#   dactyl update [--check] [--installed] [--json]
#
# The rules are the ones in clients/linux/setup/update.py: change both.
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
$signer = "dactyl-release ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIOWete7jYfCfoctBsogzyeAr9Si/BL26/N/eXeho2FIc"

function Fail($why) { throw $why }

function Read-Version([string]$text) {
    $m = [regex]::Match($text, "\A([0-9]+)\.([0-9]+)\.([0-9]+)(?:-([0-9A-Za-z.-]+))?\z")
    if (-not $m.Success) { Fail "not a version: '$text'" }
    $pre = @()
    if ($m.Groups[4].Success) { $pre = @($m.Groups[4].Value.Split(".")) }
    return @{ numbers = @(1, 2, 3 | ForEach-Object { [bigint]::Parse($m.Groups[$_].Value) }); pre = $pre }
}
# above zero when the first is newer, with semver's rule that 1.0.0-beta.2 comes before 1.0.0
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

# no redirected error output: under "Stop", 5.1 turns it into an error of its own
function Get-Url($url, $dest) {
    curl.exe -fsL --max-time 60 $url -o $dest
    if ($LASTEXITCODE -ne 0) { Fail "cannot download $url" }
}
function Sha256($path) {
    $stream = [IO.File]::OpenRead($path)
    try { return -join ([Security.Cryptography.SHA256]::Create().ComputeHash($stream) | ForEach-Object { $_.ToString("x2") }) } finally { $stream.Close() }
}
function Read-ReleaseVersion($path) {
    try { $version = [string]([IO.File]::ReadAllText($path) | ConvertFrom-Json).version } catch { $version = "" }
    if (-not $version) { Fail "$releases sent a release file that cannot be read" }
    return $version
}

# downloads the new release's installer into $tmp and checks it. returns its path
function Get-VerifiedInstaller {
    $script = "$tmp\install.ps1"
    Get-Url "$releases/install.ps1" $script
    if ($env:DACTYL_UNSIGNED -eq "1") { return $script }
    $keygen = Get-Command ssh-keygen.exe -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $keygen) { Fail "needs ssh-keygen (Windows OpenSSH client) to check the release signature. nothing was changed" }
    Get-Url "$releases/SHA256SUMS" "$tmp\SHA256SUMS"
    Get-Url "$releases/SHA256SUMS.sig" "$tmp\SHA256SUMS.sig"
    Assert-Signature $keygen.Source $tmp
    $want = @{}
    foreach ($line in [IO.File]::ReadAllLines("$tmp\SHA256SUMS")) {
        $f = $line -split "\s+", 2
        if ($f.Count -eq 2) { $want[$f[1].TrimStart("*")] = $f[0] }
    }
    if ($want["install.ps1"] -ne (Sha256 $script)) { Fail "install.ps1 does not match the signed checksum list. nothing was changed" }
    # an older release is signed too: compare the version the signed files carry
    Get-Url "$releases/client/$channel.json" "$tmp\client.json"
    if ($want["client/$channel.json"] -ne (Sha256 "$tmp\client.json")) { Fail "client/$channel.json does not match the signed checksum list. nothing was changed" }
    $signed = Read-ReleaseVersion "$tmp\client.json"
    if ((Compare-Version $signed $have) -le 0) { Fail "the signed release is $signed, older than or the same as $have. nothing was changed" }
    # the installer works from the list that was checked here
    $env:DACTYL_SUMS_DIR = $tmp
    return $script
}

$tmp = Join-Path ([IO.Path]::GetTempPath()) ("dactyl-update-" + [Guid]::NewGuid().ToString("N"))
$lock = $null
$code = 0
try {
    foreach ($a in $args) { if ("--check", "--installed", "--json" -cnotcontains $a) { Fail "unknown option $a. usage: dactyl update [--check] [--installed] [--json]" } }
    $asJson = $args -ccontains "--json"
    $record = $null
    try { $record = [IO.File]::ReadAllText("$PSScriptRoot\release.json") | ConvertFrom-Json } catch { }
    if (-not $record.version) { Fail "no record of the installed version. install again: powershell -c `"irm https://get.dactyl.fly/install.ps1 | iex`"" }
    $have = [string]$record.version
    $info = [ordered]@{ kind = "release"; installed = $have; latest = $null; available = $false }
    $releases = if ($env:DACTYL_RELEASES_URL) { $env:DACTYL_RELEASES_URL } else { [string]$record.releases }
    $releases = $releases.TrimEnd("/")
    $channel = if ($env:DACTYL_CHANNEL) { $env:DACTYL_CHANNEL } else { [string]$record.channel }

    if ($args -ccontains "--installed") {
        [Console]::Out.WriteLine($(if ($asJson) { $info | ConvertTo-Json -Compress } else { $have }))
    } else {
        New-Item -ItemType Directory $tmp | Out-Null
        Get-Url "$releases/client/$channel.json" "$tmp\latest.json"
        $new = Read-ReleaseVersion "$tmp\latest.json"
        $info.latest = $new
        $info.available = (Compare-Version $new $have) -gt 0
        if ($args -ccontains "--check" -and $asJson) { [Console]::Out.WriteLine(($info | ConvertTo-Json -Compress)) }
        elseif (-not $info.available) { [Console]::Out.WriteLine("dactyl $have is the latest") }
        elseif ($args -ccontains "--check") { [Console]::Out.WriteLine("dactyl $new is available (installed: $have). run: dactyl update") }
        else {
            try { $lock = [IO.File]::Open("$PSScriptRoot\update.lock", "OpenOrCreate", "ReadWrite", "None") } catch { Fail "another update is running" }
            [Console]::Out.WriteLine("updating dactyl $have to $new")
            $installer = Get-VerifiedInstaller
            $env:DACTYL_RELEASES_URL = $releases
            $env:DACTYL_CHANNEL = $channel
            if ($record.core_dir -and -not $env:DC_INSTALL_DIR) { $env:DC_INSTALL_DIR = $record.core_dir }
            & "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File $installer
            if ($LASTEXITCODE -ne 0) { Fail "the update did not finish. run it again" }
        }
    }
} catch {
    [Console]::Error.WriteLine("dactyl: " + $_.Exception.Message)
    $code = 1
} finally {
    if ($lock) { $lock.Close() }
    Remove-Item -Recurse -Force $tmp -ErrorAction SilentlyContinue
}
exit $code
