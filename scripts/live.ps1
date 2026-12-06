# Start or stop `pramana live` in its own hidden window, so it keeps running when the terminal
# that started it closes. Output goes to data\logs\ (log lines only, no images or audio).
#     powershell -NoProfile -File scripts\live.ps1           start (stops a running one first)
#     powershell -NoProfile -File scripts\live.ps1 -Stop     stop
#     powershell -NoProfile -File scripts\live.ps1 -Status   is it running, and the last log lines
#     powershell -NoProfile -File scripts\live.ps1 -SharedMic   share the microphone with a screen recorder
param([switch]$Stop, [switch]$Status, [switch]$SharedMic, [string[]]$Extra = @())

$root = Split-Path -Parent $PSScriptRoot
$logs = Join-Path $root 'data\logs'
New-Item -ItemType Directory -Force $logs | Out-Null

function Get-Live {
    Get-CimInstance Win32_Process -Filter "Name='python.exe' OR Name='pramana.exe'" |
        Where-Object { $_.CommandLine -like '*pramana*live*' -and $_.CommandLine -notlike '*live.ps1*' }
}

if ($Status) {
    $p = @(Get-Live)
    if ($p.Count) { "running: pid $(($p | ForEach-Object ProcessId) -join ', ')" } else { 'not running' }
    $last = Get-ChildItem $logs -Filter 'live-*.log' | Sort-Object LastWriteTime | Select-Object -Last 1
    if ($last) { "log: $($last.FullName)"; Get-Content $last.FullName -Tail 8 }
    return
}

foreach ($p in @(Get-Live)) { Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue }
if ($Stop) { 'stopped'; return }
Start-Sleep -Seconds 1

$env:PYTHONIOENCODING = 'utf-8'
$env:HF_HUB_OFFLINE = '1'
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$proc = Start-Process -FilePath (Join-Path $root '.venv\Scripts\pramana.exe') `
    -ArgumentList (@('live') + $Extra + $(if ($SharedMic) { @('--shared-mic') } else { @() })) -WorkingDirectory $root -WindowStyle Hidden -PassThru `
    -RedirectStandardOutput (Join-Path $logs "console-$stamp.out.txt") `
    -RedirectStandardError (Join-Path $logs "console-$stamp.err.txt")
# Above-normal priority: with a browser, an editor and screen-capture software busy, camera frames
# waited over a second for the processor and the camera was marked failed (Day 4).
Start-Sleep -Seconds 3
foreach ($p in @(Get-Live)) {
    try { (Get-Process -Id $p.ProcessId).PriorityClass = 'AboveNormal' } catch { }
}
"started pramana live, pid $($proc.Id), priority above normal. Dashboard: http://127.0.0.1:8000 (ready in about 30 s)"
