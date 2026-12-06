# Export the deck to PDF and to one PNG per slide with PowerPoint (fonts are embedded in the PDF).
#   powershell -File scripts\export_deck.ps1 [deck.pptx]
param([string]$Deck = (Join-Path $PSScriptRoot '..\docs\deck\Pramana-SNH26.pptx'))
$Deck = (Resolve-Path $Deck).Path
$pdf = [IO.Path]::ChangeExtension($Deck, '.pdf')
$pngDir = Join-Path (Split-Path $Deck) 'slides'
New-Item -ItemType Directory -Force $pngDir | Out-Null
$app = New-Object -ComObject PowerPoint.Application
try {
    $pres = $app.Presentations.Open($Deck, -1, 0, 0)  # read-only, no window
    $pres.SaveAs($pdf, 32)  # ppSaveAsPDF
    for ($i = 1; $i -le $pres.Slides.Count; $i++) {
        $pres.Slides.Item($i).Export((Join-Path $pngDir ('slide-{0:D2}.png' -f $i)), 'PNG', 1600, 900)
    }
    $pres.Close()
} finally {
    $app.Quit()
    [System.Runtime.InteropServices.Marshal]::ReleaseComObject($app) | Out-Null
}
"pdf: $pdf"
"slides: $pngDir"
