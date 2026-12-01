# Checks that a fresh clone sets up from the README (Day 4 pass check), without touching this
# working copy: clones the last commit into a temporary folder, runs `uv sync`, the tests and
# `pramana demo`, then deletes the temporary folder.
#     powershell -NoProfile -File scripts\fresh_clone_check.ps1
$ErrorActionPreference = 'Continue'
$repo = Split-Path -Parent $PSScriptRoot
$tmp = Join-Path $env:TEMP 'pramana-fresh-clone'
if (Test-Path $tmp) { Remove-Item -Recurse -Force $tmp }
git clone --quiet $repo $tmp
Set-Location $tmp
Write-Output ('cloned ' + (git log --oneline -1))
$sw = [Diagnostics.Stopwatch]::StartNew()
uv sync 2>&1 | ForEach-Object { $_.ToString() } | Select-Object -Last 3
Write-Output ('uv sync took ' + [math]::Round($sw.Elapsed.TotalSeconds) + ' s')
uv run pytest -q -p no:cacheprovider 2>&1 | ForEach-Object { $_.ToString() } | Select-Object -Last 2
$demo = Start-Process -FilePath (Join-Path $tmp '.venv\Scripts\pramana.exe') -ArgumentList 'demo', '--no-browser', '--port', '8020' -PassThru -WindowStyle Hidden
Start-Sleep -Seconds 12
foreach ($path in '/?replay=demo', '/replay/demo.json') {
    try {
        $r = Invoke-WebRequest -Uri ('http://127.0.0.1:8020' + $path) -UseBasicParsing -TimeoutSec 10
        Write-Output ($path + ' -> HTTP ' + $r.StatusCode + ', ' + $r.RawContentLength + ' bytes')
    } catch { Write-Output ($path + ' -> FAILED ' + $_.Exception.Message) }
}
Stop-Process -Id $demo.Id -Force -ErrorAction SilentlyContinue
Set-Location $env:TEMP
Start-Sleep -Seconds 2
Remove-Item -Recurse -Force $tmp -ErrorAction SilentlyContinue
Write-Output ('temporary clone removed: ' + (-not (Test-Path $tmp)))
