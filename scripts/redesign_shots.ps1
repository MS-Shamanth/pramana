# Rebuild the dashboard and screenshot it at the build laptop's screen size (UI review).
#     powershell -NoProfile -File scripts\redesign_shots.ps1
$root = Split-Path -Parent $PSScriptRoot
Push-Location (Join-Path $root 'dashboard')
npx vite build 2>&1 | Select-Object -Last 1 | ForEach-Object { $_.ToString() }
Pop-Location
$py = Join-Path $root '.venv\Scripts\python.exe'
$shot = Join-Path $root 'scripts\screenshot.py'
$shots = @(
    @{ url = 'http://127.0.0.1:8000/?replay=demo&t=62&paused=1'; name = 'rd-fold'; h = 760 },
    @{ url = 'http://127.0.0.1:8000/?replay=demo&t=62&paused=1'; name = 'rd-full'; h = 1700 },
    @{ url = 'http://127.0.0.1:8000/?replay=demo&t=105&paused=1'; name = 'rd-mic'; h = 1700 },
    @{ url = 'http://127.0.0.1:8000/'; name = 'rd-live'; h = 1800 }
)
foreach ($s in $shots) {
    & $py $shot $s.url (Join-Path $env:TEMP ($s.name + '.png')) 1536 $s.h 1 | ForEach-Object { $_.ToString() }
}
