param([string]$Pptx, [string]$OutDir)
$ErrorActionPreference = "Stop"
New-Item -ItemType Directory -Force $OutDir | Out-Null
Get-ChildItem $OutDir -Filter *.png | Remove-Item -Force
$app = New-Object -ComObject PowerPoint.Application
try {
  $pres = $app.Presentations.Open((Resolve-Path $Pptx).Path, $true, $false, $false)
  $i = 1
  foreach ($s in $pres.Slides) { $s.Export((Join-Path (Resolve-Path $OutDir).Path ("slide-{0:D2}.png" -f $i)), "PNG", 1600, 900); $i++ }
  $pres.Close()
} finally { $app.Quit() }
Get-ChildItem $OutDir -Filter *.png | ForEach-Object { $_.FullName }
