# Freefall buddy for Windows: installer.
#   powershell -ExecutionPolicy Bypass -File install.ps1                 # Sarvam speech to text (needs SARVAM_API_KEY)
#   powershell -ExecutionPolicy Bypass -File install.ps1 -LocalSpeech    # on-device speech to text instead (~670 MB model)
#   add -Startup to start buddy whenever you sign in to Windows
# Installs into %USERPROFILE%\.freefall (a short path: Windows has trouble with long ones).
param(
    [string]$Root = "$env:USERPROFILE\.freefall",
    [string]$ConfigDir = "$env:USERPROFILE\.config\freefall",
    [switch]$LocalSpeech,
    [switch]$Startup
)
$ErrorActionPreference = "Stop"
$here = $PSScriptRoot

function Find-Python {
    foreach ($v in "3.12", "3.13") {
        try { $exe = & py "-$v" -c "import sys; print(sys.executable)" 2>$null; if ($LASTEXITCODE -eq 0 -and $exe) { return $exe.Trim() } } catch {}
    }
    try {
        $ok = & python -c "import sys; print(sys.executable if sys.version_info[:2] in ((3,12),(3,13)) else '')" 2>$null
        if ($ok) { return $ok.Trim() }
    } catch {}
    return $null
}

Write-Host "1/5 Finding Python 3.12 or 3.13..."
$py = Find-Python
if (-not $py) { throw "Python 3.12 or 3.13 not found. Install it from https://www.python.org/downloads/windows/ (tick 'Add python.exe to PATH'), then run this again." }
Write-Host "    $py"

Write-Host "2/5 Creating the environment in $Root\venv ..."
New-Item -ItemType Directory -Force -Path $Root | Out-Null
if (-not (Test-Path "$Root\venv\Scripts\python.exe")) { & $py -m venv "$Root\venv" }
$vpy = "$Root\venv\Scripts\python.exe"

Write-Host "3/5 Installing Freefall and buddy's packages (a few minutes the first time)..."
$wheel = Get-ChildItem "$here\freefall-*.whl" | Select-Object -First 1
$extras = if ($LocalSpeech) { "voice,local-stt" } else { "voice" }
& $vpy -m pip install --quiet --upgrade pip
& $vpy -m pip install --quiet --force-reinstall --no-deps "$($wheel.FullName)"
& $vpy -m pip install --quiet "$($wheel.FullName)[$extras]" "PySide6-Essentials==6.12.1" `
    "claude-agent-sdk==0.2.198" "onnxruntime==1.23.2" "numpy==2.5.5"   # hands lane; voice recognition
if ($LASTEXITCODE -ne 0) { throw "pip install failed (see above)" }

Write-Host "4/5 Copying buddy and writing settings (existing settings are kept)..."
foreach ($f in @((Get-ChildItem "$here\buddy*.py").Name) + @("add-startup.ps1", "remove-startup.ps1")) { Copy-Item "$here\$f" "$Root\$f" -Force }
New-Item -ItemType Directory -Force -Path $ConfigDir | Out-Null
$cfg = Join-Path $ConfigDir "config.toml"
if (-not (Test-Path $cfg)) {
    $text = Get-Content "$here\config.example.toml" -Raw
    $text = $text.Replace("__RUNS__", ("$Root\runs" -replace "\\", "/"))
    if ($LocalSpeech) { $text = $text.Replace('stt = "sarvam:saaras:v4/codemix"', 'stt = "parakeet:v3"') }
    [IO.File]::WriteAllText($cfg, $text, (New-Object Text.UTF8Encoding $false))   # no BOM: TOML readers choke on it
    Write-Host "    wrote $cfg"
} else { Write-Host "    kept your existing $cfg" }
if (-not (Test-Path "$Root\app-notes.json")) { Copy-Item "$here\app-notes.example.json" "$Root\app-notes.json" }
if ($LocalSpeech) { Write-Host "    downloading the on-device speech model..."; & $vpy -m freefall speech-model install parakeet:v3 }

Write-Host "5/5 Checking..."
& $vpy -I "$Root\buddy.py" --selftest
if ($Startup) { & powershell -NoProfile -ExecutionPolicy Bypass -File "$Root\add-startup.ps1" }

Write-Host ""
Write-Host "Installed. Next:"
Write-Host "  1. Set your keys once (then open a NEW PowerShell window):"
Write-Host "       [Environment]::SetEnvironmentVariable('ANTHROPIC_API_KEY', 'your-anthropic-key', 'User')"
if (-not $LocalSpeech) { Write-Host "       [Environment]::SetEnvironmentVariable('SARVAM_API_KEY', 'your-sarvam-key', 'User')" }
Write-Host "  2. Try it safely (dry run: plans and talks, clicks nothing):"
Write-Host "       & '$vpy' '$Root\buddy.py'"
Write-Host "  3. Let it act for real (asks before risky steps):"
Write-Host "       & '$vpy' '$Root\buddy.py' --live"
Write-Host "  Say 'Jarvis' to wake it. Esc twice stops everything."
