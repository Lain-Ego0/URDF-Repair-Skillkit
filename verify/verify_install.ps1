# 自检脚本 / Installation self-check
# usage: powershell -File verify_install.ps1 [-SkillsDir <dir>]
# Checks: skill frontmatter, script parity between the two skills, config validity,
#         python packages, node, chrome, SolidWorks interop, and prints a SHA256 manifest.
param(
    [string]$SkillsDir = (Join-Path $HOME '.dsh\skills')
)
$ErrorActionPreference = 'Continue'
$fail = 0
function Ok($m) { Write-Host ("  [ OK ] " + $m) -ForegroundColor Green }
function Bad($m) { Write-Host ("  [FAIL] " + $m) -ForegroundColor Red; $script:fail++ }
function Info($m) { Write-Host ("  [ -- ] " + $m) -ForegroundColor DarkGray }

Write-Host "`n=== 1. skills present ==="
$en = Join-Path $SkillsDir 'urdf-repair'
$zh = Join-Path $SkillsDir 'urdf-repair-zh'
foreach ($p in @($en, $zh)) {
    if (Test-Path (Join-Path $p 'SKILL.md')) { Ok "$p" } else { Bad "missing SKILL.md in $p" }
}

Write-Host "`n=== 2. frontmatter ==="
foreach ($pair in @(@($en, 'urdf-repair'), @($zh, 'urdf-repair-zh'))) {
    $f = Join-Path $pair[0] 'SKILL.md'
    if (-not (Test-Path $f)) { continue }
    $head = (Get-Content -LiteralPath $f -TotalCount 8 -Encoding UTF8) -join "`n"
    if ($head -match '(?m)^---' -and $head -match ("(?m)^name:\s*" + [regex]::Escape($pair[1]) + "\s*$") -and $head -match '(?m)^description:\s*\S') {
        Ok ("frontmatter ok: " + $pair[1])
    } else { Bad ("frontmatter invalid: " + $pair[1]) }
}

Write-Host "`n=== 3. script parity (both skills must ship identical scripts) ==="
$enScripts = Get-ChildItem (Join-Path $en 'scripts') -File -ErrorAction SilentlyContinue | Sort-Object Name
$zhScripts = Get-ChildItem (Join-Path $zh 'scripts') -File -ErrorAction SilentlyContinue | Sort-Object Name
if (-not $enScripts -or -not $zhScripts) { Bad 'scripts directory missing' }
else {
    $enNames = ($enScripts | ForEach-Object Name) -join ','
    $zhNames = ($zhScripts | ForEach-Object Name) -join ','
    if ($enNames -eq $zhNames) { Ok ("same script set (" + $enScripts.Count + " files)") } else { Bad "script sets differ: $enNames vs $zhNames" }
    foreach ($s in $enScripts) {
        $a = (Get-FileHash -LiteralPath $s.FullName -Algorithm SHA256).Hash
        $b = (Get-FileHash -LiteralPath (Join-Path (Join-Path $zh 'scripts') $s.Name) -Algorithm SHA256).Hash
        if ($a -eq $b) { Ok ("identical: " + $s.Name) } else { Bad ("differs: " + $s.Name) }
    }
}

Write-Host "`n=== 4. config validity ==="
foreach ($c in @((Join-Path $en 'references\config.example.json'), (Join-Path $zh 'references\config.example.json'))) {
    if (-not (Test-Path $c)) { Bad "missing $c"; continue }
    try {
        $j = Get-Content -LiteralPath $c -Encoding UTF8 -Raw | ConvertFrom-Json
        if ($j.joints.Count -gt 0 -and $j.robot -and $j.assembly) { Ok ("valid: $c (" + $j.joints.Count + " joints)") }
        else { Bad "incomplete config: $c" }
    } catch { Bad ("invalid JSON: $c -> " + $_.Exception.Message) }
}

Write-Host "`n=== 5. python packages ==="
$py = $null
foreach ($cand in @($env:DSH_PYTHON, 'python', 'python3')) {
    if (-not $cand) { continue }
    try { $v = & $cand -c "import sys;print(sys.version.split()[0])" 2>$null; if ($LASTEXITCODE -eq 0) { $py = $cand; break } } catch {}
}
if (-not $py) { Bad 'python not found (set DSH_PYTHON or put python on PATH)' }
else {
    Ok ("python " + (& $py -c "import sys;print(sys.version.split()[0])"))
    foreach ($m in @('numpy', 'PIL', 'fast_simplification', 'mujoco')) {
        $r = & $py -c "import importlib,sys; importlib.import_module('$m')" 2>&1
        if ($LASTEXITCODE -eq 0) { Ok "python module: $m" } else { Bad "python module missing: $m" }
    }
}

Write-Host "`n=== 6. node + chrome ==="
$node = $null
foreach ($cand in @($env:DSH_NODE, 'node')) {
    if (-not $cand) { continue }
    try { $v = & $cand -v 2>$null; if ($LASTEXITCODE -eq 0) { $node = $cand; break } } catch {}
}
if (-not $node) { Bad 'node not found' } else { Ok ("node " + (& $node -v)) }
$chrome = @(
    'C:\Program Files\Google\Chrome\Application\chrome.exe',
    'C:\Program Files (x86)\Google\Chrome\Application\chrome.exe',
    (Join-Path $env:LOCALAPPDATA 'Google\Chrome\Application\chrome.exe')
) | Where-Object { Test-Path $_ } | Select-Object -First 1
if ($chrome) { Ok "chrome: $chrome" } else { Bad 'chrome not found (edit CHROME in scripts/cdp.js)' }

Write-Host "`n=== 7. SolidWorks interop (informational) ==="
$cfg = Get-Content -LiteralPath (Join-Path $en 'references\config.example.json') -Encoding UTF8 -Raw | ConvertFrom-Json
if (Test-Path $cfg.solidworks.interop) { Ok ("interop: " + $cfg.solidworks.interop) }
else { Info ("interop not at " + $cfg.solidworks.interop + " - edit config.solidworks.interop") }

Write-Host "`n=== 8. SHA256 manifest ==="
$root = Split-Path -Parent $PSScriptRoot
$manifest = Join-Path $PSScriptRoot 'sha256.txt'
Get-ChildItem $root -Recurse -File |
    Where-Object { $_.FullName -notlike '*__pycache__*' -and $_.Name -ne 'sha256.txt' -and $_.Extension -ne '.log' } |
    ForEach-Object {
        $rel = $_.FullName.Substring($root.Length + 1)
        "{0}  {1}" -f (Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash, $rel
    } | Set-Content -LiteralPath $manifest -Encoding UTF8
Info ("manifest written: " + $manifest + " (" + ((Get-Content $manifest).Count) + " files)")

Write-Host ""
if ($fail -eq 0) { Write-Host "RESULT: PASS" -ForegroundColor Green; exit 0 }
else { Write-Host ("RESULT: " + $fail + " check(s) failed") -ForegroundColor Red; exit 1 }
