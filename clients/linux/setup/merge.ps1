# merge.py for Windows: Dactyl's layouts, keys, programs and first-run settings go into an app home,
# and what the person changed there is kept. The rules are the ones in merge.py: change both.
#
#   merge.ps1 <clients\linux folder> <app home>
$ErrorActionPreference = "Stop"
$src, $appHome = $args

# not ConvertFrom-Json: it refuses two keys that differ only in case. not Add-Type: its module can fail to load
# when PowerShell 7 started this one
[Reflection.Assembly]::LoadWithPartialName("System.Web.Extensions") | Out-Null
$json = New-Object System.Web.Script.Serialization.JavaScriptSerializer
$json.MaxJsonLength = [int]::MaxValue
$invariant = [Globalization.CultureInfo]::InvariantCulture

function New-Map { return New-Object "System.Collections.Generic.Dictionary[string,object]" }

# EARLIER in merge.py, as "<scope> <key>" = @(values)
$earlier = New-Map
foreach ($name in "dactyl", "dactyl-glass", "dactyl-frost") { $earlier["layout:$name ctrl-shift-w"] = @("dactyl-topbar.close_tab") }

# DROPPED in merge.py. null in the record says a key was taken away, which is done once
$dropped = New-Map
foreach ($key in "ctrl-shift-l", "cmd-shift-l") { $dropped[$key] = "layout.switch" }

function Read-Json($path) {
    if (-not [IO.File]::Exists($path)) { return New-Map }
    $text = [IO.File]::ReadAllText($path)
    if (-not $text.Trim()) { return New-Map }
    try { $value = $json.DeserializeObject($text) } catch { $value = $null }
    if ($value -isnot [Collections.IDictionary]) { throw "dactyl: $path is not valid json. it was left as it is: fix or remove it and run this again" }
    return $value
}

function Format-Text([string]$s) {
    $s = $s.Replace("\", "\\").Replace('"', '\"')
    return '"' + [regex]::Replace($s, "[\x00-\x1f]", { param($m) "\u{0:x4}" -f [int][char]$m.Value }) + '"'
}
function Format-Json($value, [string]$pad, [bool]$sorted) {
    if ($null -eq $value) { return "null" }
    if ($value -is [string]) { return Format-Text $value }
    if ($value -is [bool]) { if ($value) { return "true" } else { return "false" } }
    $lines = New-Object "System.Collections.Generic.List[string]"
    if ($value -is [Collections.IDictionary]) {
        $names = New-Object "System.Collections.Generic.List[string]"
        foreach ($e in $value.GetEnumerator()) { $names.Add($e.Key) }
        if ($names.Count -eq 0) { return "{}" }
        if ($sorted) { $names.Sort([StringComparer]::Ordinal) }
        foreach ($name in $names) { $lines.Add($pad + "  " + (Format-Text $name) + ": " + (Format-Json $value[$name] ($pad + "  ") $sorted)) }
        return "{`n" + ($lines -join ",`n") + "`n" + $pad + "}"
    }
    if ($value -is [array]) {
        if ($value.Length -eq 0) { return "[]" }
        foreach ($item in $value) { $lines.Add($pad + "  " + (Format-Json $item ($pad + "  ") $sorted)) }
        return "[`n" + ($lines -join ",`n") + "`n" + $pad + "]"
    }
    if ($value -is [double]) { return $value.ToString("R", $invariant) }
    return [Convert]::ToString($value, $invariant)
}
function Test-Same($a, $b) { return (Format-Json $a "" $true) -ceq (Format-Json $b "" $true) }

function Write-Json($path, $value) {
    $new = "$path.tmp"
    [IO.File]::WriteAllText($new, (Format-Json $value "" $false) + "`n", (New-Object System.Text.UTF8Encoding $false))
    if ([IO.File]::Exists($path)) { [IO.File]::Replace($new, $path, [NullString]::Value) } else { [IO.File]::Move($new, $path) }
}

# what earlier installs wrote: empty when there is no record yet, null when it cannot be read
function Read-Record($path) {
    try { $record = Read-Json $path } catch { return $null }
    foreach ($e in $record.GetEnumerator()) { if ($e.Value -isnot [Collections.IDictionary]) { return $null } }
    return $record
}

# herdr-app writes its own shortcuts only when a home has no keys.json, and ours is made first.
# zoom keys are added to every home
function Get-Seeds($keys, $herdr) {
    $own = $false
    if ($keys.ContainsKey("global")) {
        foreach ($e in $keys["global"].GetEnumerator()) { if ("tab.new" -ceq $e.Value -or "space.new" -ceq $e.Value) { $own = $true } }
    }
    $seeds = New-Map
    foreach ($s in $herdr.GetEnumerator()) {
        $binds = New-Map
        foreach ($e in $s.Value.GetEnumerator()) {
            if (-not $own -or ([string]$e.Value).StartsWith("app.zoom_", [StringComparison]::Ordinal) -or $s.Key.StartsWith("layout:", [StringComparison]::Ordinal)) { $binds[$e.Key] = $e.Value }
        }
        $seeds[$s.Key] = $binds
    }
    return $seeds
}
# a new map holding the entries of both, the second one's where both have a key
function Join-Scopes($first, $second) {
    $all = New-Map
    foreach ($map in $first, $second) {
        if ($null -eq $map) { continue }
        foreach ($s in $map.GetEnumerator()) {
            if (-not $all.ContainsKey($s.Key)) { $all[$s.Key] = New-Map }
            foreach ($e in $s.Value.GetEnumerator()) { $all[$s.Key][$e.Key] = $e.Value }
        }
    }
    return $all
}

# a press the same however it is written: ctrl-R, control-shift-r and shift-ctrl-r are one
$aliases = @{ "control" = "ctrl"; "secondary" = "ctrl"; "super" = "cmd"; "win" = "cmd" }
function Get-Press([string]$press) {
    [string[]]$parts = $press.Split("-")
    $shifted = $parts[-1] -cmatch '^[A-Z]\z'
    for ($i = 0; $i -lt $parts.Length; $i++) {
        $parts[$i] = $parts[$i].ToLowerInvariant()
        if ($aliases.ContainsKey($parts[$i])) { $parts[$i] = $aliases[$parts[$i]] }
    }
    if ($shifted -and $parts -cnotcontains "shift") { $parts += "shift" }
    [Array]::Sort($parts, [StringComparer]::Ordinal)
    return $parts -join "-"
}
# whether the person has changed what a key does, or a sequence that starts with it, where a new one would hide that
# a US keyboard: a symbol is the same press as shift and the key it is on
$under = New-Object "System.Collections.Generic.Dictionary[string,string]"
$symbols = '~!@#$%^&*()_+{}|:"<>?'
$bases = "``1234567890-=[]\;',./"
for ($i = 0; $i -lt $symbols.Length; $i++) { $under[[string]$symbols[$i]] = [string]$bases[$i] }

# pressed() in merge.py. kept by key: every new key is compared with every one the person has
$pressed = New-Object "System.Collections.Generic.Dictionary[string,string[]]" ([StringComparer]::Ordinal)
function Get-Presses([string]$key) {
    if ($pressed.ContainsKey($key)) { return ,$pressed[$key] }
    $found = New-Object "System.Collections.Generic.List[string]"
    foreach ($typed in $key -split "\s+") {
        if (-not $typed) { continue }
        $press = Get-Press $typed
        $parts = $press.Split("-")
        $symbol = $false
        foreach ($part in $parts) { if ($under.ContainsKey($part)) { $symbol = $true } }
        if ($symbol) {
            # Sort-Object goes by the culture's order, Get-Press by ordinal
            $all = New-Object "System.Collections.Generic.SortedSet[string]" ([StringComparer]::Ordinal)
            [void]$all.Add("shift")
            foreach ($part in $parts) { if ($under.ContainsKey($part)) { [void]$all.Add($under[$part]) } else { [void]$all.Add($part) } }
            $press = @($all) -join "-"
        }
        $found.Add($press)
    }
    $pressed[$key] = $found.ToArray()
    return ,$pressed[$key]
}

# whether one of the two starts with the other
function Test-Overlap($a, $b) {
    for ($i = 0; $i -lt [Math]::Min($a.Count, $b.Count); $i++) { if ($a[$i] -cne $b[$i]) { return $false } }
    return $true
}

# compose in merge.py
function Remove-Hidden($binds, $adds) {
    $wanted = @()
    foreach ($s in $adds.GetEnumerator()) { foreach ($e in $s.Value.GetEnumerator()) { $wanted += ,(Get-Presses $e.Key) } }
    $out = New-Map
    foreach ($s in $binds.GetEnumerator()) {
        $section = New-Map
        foreach ($e in $s.Value.GetEnumerator()) {
            $have = Get-Presses $e.Key
            $hidden = $false
            foreach ($w in $wanted) { if (Test-Overlap $have $w) { $hidden = $true; break } }
            if (-not $hidden) { $section[$e.Key] = $e.Value }
        }
        $out[$s.Key] = $section
    }
    return $out
}

function Test-Held($keys, $record, $ours, $herdr, $scope, $key) {
    if ($null -ne $record -and $record.ContainsKey("global") -and $record["global"].ContainsKey($key)) {
        if (-not $keys.ContainsKey("global") -or -not $keys["global"].ContainsKey($key)) { return $true }
    }
    $want = Get-Presses $key
    $names = @($scope, "global")
    # with a terminal focused its keys win over a layout's
    if ($scope -ceq "terminal") {
        foreach ($s in $keys.GetEnumerator()) {
            if ($s.Key.StartsWith("layout:", [StringComparison]::Ordinal) -and $s.Value -is [Collections.IDictionary]) { $names += $s.Key }
        }
    }
    foreach ($name in $names) {
        if (-not $keys.ContainsKey($name)) { continue }
        foreach ($e in $keys[$name].GetEnumerator()) {
            if (-not (Test-Overlap (Get-Presses $e.Key) $want)) { continue }
            $shipped = $false
            foreach ($source in @($record, $ours, $herdr)) {
                if ($null -ne $source -and $source.ContainsKey($name) -and $source[$name].ContainsKey($e.Key)) {
                    if (Test-Same $e.Value $source[$name][$e.Key]) { $shipped = $true }
                }
            }
            if ($earlier.ContainsKey("$name $($e.Key)")) {
                foreach ($old in $earlier["$name $($e.Key)"]) { if (Test-Same $e.Value $old) { $shipped = $true } }
            }
            if (-not $shipped) { return $true }
        }
    }
    return $false
}

# writes a key, or a program's entry, only where it is new, or still holds what was shipped. returns the new record
function Merge-Keys($keys, $ours, $herdr, $record) {
    $wanted = Join-Scopes (Get-Seeds $keys $herdr) $ours
    $written = Join-Scopes $record $wanted
    foreach ($s in $wanted.GetEnumerator()) {
        $scope = $s.Key
        foreach ($e in $s.Value.GetEnumerator()) {
            $key = $e.Key
            if (-not $keys.ContainsKey($scope)) { $keys[$scope] = New-Map }
            $have = $keys[$scope]
            $was = $null
            if ($null -ne $record -and $record.ContainsKey($scope) -and $record[$scope].ContainsKey($key)) { $was = $record[$scope] }
            if (-not $have.ContainsKey($key)) {
                # a key that was written once and is gone was removed by the person
                if ($null -eq $was -and -not ($herdr.Count -and (Test-Held $keys $record $ours $herdr $scope $key))) { $have[$key] = $e.Value }
                continue
            }
            if ($null -eq $record) { continue }
            $untouched = $false
            if ($null -ne $was) {
                $untouched = Test-Same $have[$key] $was[$key]
            } elseif ($null -ne $have[$key]) {
                if ($herdr.ContainsKey($scope) -and $herdr[$scope].ContainsKey($key)) { $untouched = Test-Same $have[$key] $herdr[$scope][$key] }
                if ($earlier.ContainsKey("$scope $key")) {
                    foreach ($old in $earlier["$scope $key"]) { if (Test-Same $have[$key] $old) { $untouched = $true } }
                }
            }
            if ($untouched) { $have[$key] = $e.Value }
        }
    }
    return $written
}

# the theme picked in a layout: herdr-app stores it in the layout file or beside it
function Get-PickedTheme($name) {
    foreach ($path in "$appHome\layouts\.state\$name", "$appHome\layouts\$name") {
        try { $layout = Read-Json $path } catch { continue }
        if (-not $layout.ContainsKey("theme")) { continue }
        $theme = $layout["theme"]
        if ($theme -isnot [Collections.IDictionary]) { continue }
        $usable = $false
        foreach ($e in $theme.GetEnumerator()) {
            $usable = $e.Value -is [string]
            if (-not $usable) { break }
        }
        if ($usable) { return $theme }
    }
    return $null
}

New-Item -ItemType Directory -Force "$appHome\layouts", "$appHome\dactyl" | Out-Null
foreach ($file in [IO.Directory]::GetFiles("$src\layout", "*.json")) {
    $name = [IO.Path]::GetFileName($file)
    $shipped = Read-Json $file
    $picked = Get-PickedTheme $name
    if ($null -ne $picked -and -not (Test-Same $picked $shipped["theme"])) {
        $shipped["theme"] = $picked
        Write-Json "$appHome\layouts\$name" $shipped
    } else {
        [IO.File]::Copy($file, "$appHome\layouts\$name", $true)
    }
}

$herdr = Read-Json "$src\setup\herdr-keys.json"
$ours = Read-Json "$src\keys.json"
$presets = Read-Json "$src\key-presets.json"
if ($herdr.ContainsKey("global")) { foreach ($key in $dropped.Keys) { [void]$herdr["global"].Remove($key) } }
# what the settings put a preset on top of
Write-Json "$appHome\dactyl\key-presets.json" $presets
Write-Json "$appHome\dactyl\keys-base.json" (Join-Scopes $herdr $ours)

# chosen() in merge.py: null when the record cannot be used, and the keys are then left alone
$state = $null
try { $state = Read-Json "$appHome\dactyl\keys-preset.json" } catch {}
$preset = "dactyl"
if ($null -ne $state -and $state.ContainsKey("preset")) { $preset = $state["preset"] }
if ($null -eq $state -or $preset -isnot [string] -or -not $presets.ContainsKey($preset)) {
    Write-Host "could not read the shortcut preset in $appHome\dactyl\keys-preset.json, so the shortcuts were left as they are"
} else {
$adds = New-Map
if ($presets[$preset].ContainsKey("keys")) {
    $part = $presets[$preset]["keys"]
    if ($part.ContainsKey("windows")) { $adds = $part["windows"] } elseif ($part.ContainsKey("all")) { $adds = $part["all"] }
}
$herdr = Remove-Hidden $herdr $adds
$ours = Join-Scopes (Remove-Hidden $ours $adds) $adds
$keys = Read-Json "$appHome\keys.json"
$record = Read-Record "$appHome\dactyl\keys-shipped.json"
if ($null -eq $record) { Write-Host "could not read $appHome\dactyl\keys-shipped.json, so only missing shortcuts were added" }
foreach ($key in @($dropped.Keys)) {
    if ($null -eq $record) { continue }
    if (-not $record.ContainsKey("global")) { $record["global"] = New-Map }
    if ($record["global"].ContainsKey($key) -and $null -eq $record["global"][$key]) { continue }
    if ($keys.ContainsKey("global") -and $keys["global"].ContainsKey($key) -and (Test-Same $keys["global"][$key] $dropped[$key])) { [void]$keys["global"].Remove($key) }
    $record["global"][$key] = $null
}
$written = Merge-Keys $keys $ours $herdr $record
Write-Json "$appHome\keys.json" $keys
Write-Json "$appHome\dactyl\keys-shipped.json" $written
# what the keyboard settings compare with and reset to
Write-Json "$appHome\dactyl\keys-default.json" (Join-Scopes $herdr $ours)
if ($adds.Count) {
    $held = @()
    foreach ($s in $adds.GetEnumerator()) {
        foreach ($e in $s.Value.GetEnumerator()) {
            if ($keys.ContainsKey($s.Key) -and $keys[$s.Key].ContainsKey($e.Key) -and (Test-Same $keys[$s.Key][$e.Key] $e.Value)) { $held += $e.Key }
        }
    }
    $state["keys"] = [object[]]$held
    Write-Json "$appHome\dactyl\keys-preset.json" $state
}
}

$entries = New-Map
$entries["programs"] = New-Map
$shipped = Read-Json "$src\programs.json"
if ($shipped.ContainsKey("programs")) { $entries["programs"] = $shipped["programs"] }
$programs = Read-Json "$appHome\programs.json"
$record = Read-Record "$appHome\dactyl\programs-shipped.json"
if ($null -eq $record) { Write-Host "could not read $appHome\dactyl\programs-shipped.json, so only missing programs were added" }
$written = Merge-Keys $programs $entries (New-Map) $record
Write-Json "$appHome\programs.json" $programs
Write-Json "$appHome\dactyl\programs-shipped.json" $written

$settings = Read-Json "$appHome\settings.json"
if (-not $settings.ContainsKey("telemetry")) {
    $settings["telemetry"] = $false
    Write-Json "$appHome\settings.json" $settings
}
