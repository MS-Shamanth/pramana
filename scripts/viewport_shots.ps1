# Screenshots of the demo replay at the viewports that matter (UI review; no sensors involved).
#   powershell -File scripts\viewport_shots.ps1 [base url] [t]
# Laptop: 1536x864 screen at 125% scaling = 1229x691 CSS px (the build laptop, and the demo video).
param([string]$Base = "http://127.0.0.1:8000", [int]$T = 62, [string]$Out = $env:TEMP)
$py = Join-Path $PSScriptRoot "..\.venv\Scripts\python.exe"
$shot = Join-Path $PSScriptRoot "screenshot.py"
$url = "$Base/?replay=demo&t=$T&paused=1"
$views = @(
  @{ name = "laptop"; w = 1229; h = 691; z = 1 },
  @{ name = "wide"; w = 1600; h = 1000; z = 1 },
  @{ name = "tablet"; w = 900; h = 1400; z = 1 },
  @{ name = "phone"; w = 390; h = 2400; z = 1 }
)
foreach ($v in $views) {
  & $py $shot $url (Join-Path $Out "view-$($v.name).png") $v.w $v.h $v.z
}
