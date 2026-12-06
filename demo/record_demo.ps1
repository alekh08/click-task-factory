# Records ONLY the demo console window (title "CTF-DEMO") with ffmpeg, then builds demo/out/demo.mp4.
#   powershell -ExecutionPolicy Bypass -File demo\record_demo.ps1            # replay mode (~12 min real time)
#   powershell -ExecutionPolicy Bypass -File demo\record_demo.ps1 -Mode live # live Claude run (~25 min)
# Keep the demo window visible (not covered) while it records.
param([ValidateSet("replay", "live")][string]$Mode = "replay")
$ErrorActionPreference = "Stop"
$Demo = $PSScriptRoot
$Out = Join-Path $Demo "out"
New-Item -ItemType Directory -Force $Out | Out-Null
Remove-Item -Force -ErrorAction SilentlyContinue (Join-Path $Out "demo.done"), (Join-Path $Out "raw.mp4")

# 1) open the demo in a classic console window so its size and title are controllable
$demoProc = Start-Process conhost.exe -ArgumentList "powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$Demo\run_demo.ps1`" -Mode $Mode" -PassThru
Start-Sleep 4

# 2) record that window only
$psi = New-Object Diagnostics.ProcessStartInfo
$psi.FileName = "ffmpeg"
$psi.Arguments = "-hide_banner -loglevel error -y -f gdigrab -framerate 12 -draw_mouse 0 -i title=CTF-DEMO " +
                 "-vf scale=trunc(iw/2)*2:trunc(ih/2)*2 -c:v libx264 -preset veryfast -crf 23 -pix_fmt yuv420p `"$Out\raw.mp4`""
$psi.UseShellExecute = $false
$psi.RedirectStandardInput = $true
$ff = [Diagnostics.Process]::Start($psi)
Write-Host "recording... (waiting for the demo to finish)"

while (-not (Test-Path (Join-Path $Out "demo.done"))) {
  Start-Sleep 2
  if ($demoProc.HasExited -and -not (Test-Path (Join-Path $Out "demo.done"))) { Write-Host "demo window closed early"; break }
}
$ff.StandardInput.Write("q"); $ff.StandardInput.Close()
$ff.WaitForExit(30000) | Out-Null
if (-not $demoProc.HasExited) { Stop-Process -Id $demoProc.Id -Force -ErrorAction SilentlyContinue }

# 3) post-process: speed up long waits, add slides
& (Join-Path (Split-Path -Parent $Demo) ".venv\Scripts\python.exe") (Join-Path $Demo "make_video.py")
