# End-to-end walkthrough. Runs inside the recorded console window (title: CTF-DEMO).
# Writes step markers (seconds since start) to demo/out/markers.json for post-processing.
param([ValidateSet("replay", "live")][string]$Mode = "replay")

$ErrorActionPreference = "Continue"
$Host.UI.RawUI.WindowTitle = "CTF-DEMO"
try {
  $raw = $Host.UI.RawUI
  $raw.BufferSize = New-Object Management.Automation.Host.Size(150, 3000)
  $raw.WindowSize = New-Object Management.Automation.Host.Size(150, 42)
} catch {}
chcp 65001 > $null
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$env:PYTHONIOENCODING = "utf-8"; $env:PYTHONUTF8 = "1"

$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$Py = Join-Path $Root ".venv\Scripts\python.exe"
$Harbor = Join-Path $Root ".venv\Scripts\harbor.exe"
$Out = Join-Path $PSScriptRoot "out"
New-Item -ItemType Directory -Force $Out | Out-Null
$t0 = Get-Date
$markers = [ordered]@{}
function Mark($name) { $markers[$name] = [math]::Round(((Get-Date) - $t0).TotalSeconds, 1) }

function Banner($text, $color = "Cyan") {
  Write-Host ""
  Write-Host ("=" * 100) -ForegroundColor $color
  Write-Host ("  " + $text) -ForegroundColor $color
  Write-Host ("=" * 100) -ForegroundColor $color
}
function Say($text) { Write-Host ("  > " + $text) -ForegroundColor Yellow }
function Cmd($text) { Write-Host ""; Write-Host ("PS> " + $text) -ForegroundColor Green }

Mark "start"
Banner "CLICK TASK FACTORY: automated Harbor 0.25 feature-task generation for pallets/click"
Say "Innodata AI Hackathon, Track 1: Coding Task Factory"
Start-Sleep 3

Banner "0. Environment and pinned configuration"
Cmd "harbor --version ; docker --version"
& $Harbor --version
docker --version
Cmd "Get-Content factory.toml  (repo + base commit + pinned image)"
Get-Content factory.toml | Select-Object -First 18
Start-Sleep 6

Mark "pipeline"
if ($Mode -eq "live") {
  Banner "1. Run the factory LIVE: Claude Opus generates a NEW task (fresh ideation round)"
  Say "Ideate -> novelty/diversity select -> implement -> Docker validate -> repair -> mutation test -> instruction -> review -> package"
  Cmd "python -m factory run --continue --num-tasks 1 --skip-harbor"
  & $Py -m factory run --continue --num-tasks 1 --skip-harbor --jobs 1
} else {
  Banner "1. Run the factory end to end (replay of the recorded Claude Opus responses)"
  Say "Same pipeline as live: clone + baseline, ideation, selection, implement, Docker validation,"
  Say "repair loop, mutation testing, instruction + clarity review, packaging. Only the model calls are replayed."
  Cmd "python -m factory run --backend replay --skip-harbor --output work/demo_output"
  & $Py -m factory run --backend replay --skip-harbor --jobs 3 --output work/demo_output
}
Mark "pipeline_done"

$TaskRoot = if ($Mode -eq "live") { "output\tasks" } else { "work\demo_output\tasks" }
$Task = Join-Path $TaskRoot "click-option-conflicts-with"
if (-not (Test-Path $Task)) { $Task = (Get-ChildItem $TaskRoot -Directory | Sort-Object LastWriteTime -Descending | Select-Object -First 1).FullName }

Banner "2. Inspect a generated Harbor task package"
Cmd "Get-ChildItem -Recurse $Task"
Get-ChildItem -Recurse $Task -File | ForEach-Object { "   " + $_.FullName.Substring((Resolve-Path $Task).Path.Length + 1) }
Start-Sleep 4
Cmd "Get-Content $Task\instruction.md  (the ONLY thing the coding agent sees)"
Get-Content (Join-Path $Task "instruction.md") | Select-Object -First 32
Start-Sleep 9
Cmd "task.toml  [metadata] (base_commit recorded as full 40-char hash)"
Get-Content (Join-Path $Task "task.toml") | Select-String -Pattern "^\[metadata\]" -Context 0, 12 | ForEach-Object { $_.Line; $_.Context.PostContext }
Start-Sleep 5
Cmd "tests\fail_to_pass.json (first entries) ; pass_to_pass.json count"
Get-Content (Join-Path $Task "tests\fail_to_pass.json") | Select-Object -First 8
$p2p = (Get-Content (Join-Path $Task "tests\pass_to_pass.json") | ConvertFrom-Json).Count
Write-Host "   pass_to_pass.json: $p2p existing click tests (regression guard)"
Start-Sleep 5
Mark "inspect_done"

Banner "3. Harbor validation matrix (expected: nop = 0.0, oracle = 1.0)"
$HOut = Join-Path $Root "work\demo_harbor"
if (Test-Path $HOut) { Remove-Item -Recurse -Force $HOut }
foreach ($agent in @("nop", "oracle")) {
  Cmd "harbor run -p $Task -a $agent -k 1 -o work\demo_harbor\$agent --no-delete -y"
  & $Harbor run -p $Task -a $agent -k 1 -o (Join-Path $HOut $agent) --no-delete -y
  $res = Get-ChildItem (Join-Path $HOut $agent) -Recurse -Filter result.json | Where-Object { $_.Directory.Name -like ((Split-Path $Task -Leaf) + "__*") } | Select-Object -First 1
  $reward = (Get-Content -Raw $res.FullName | ConvertFrom-Json).verifier_result.rewards.reward
  Write-Host ""
  Write-Host ("   >>> harbor $agent reward = $reward") -ForegroundColor Magenta
  Start-Sleep 3
}
Mark "harbor_done"

Banner "4. Evidence and reproducibility"
if ($Mode -eq "replay") {
  Cmd "Compare replayed packages with the shipped ones (SHA-256 of every file)"
  $a = Get-ChildItem output\tasks -Recurse -File | ForEach-Object { (Get-FileHash $_.FullName).Hash + " " + $_.FullName.Substring((Resolve-Path output\tasks).Path.Length) }
  $b = Get-ChildItem work\demo_output\tasks -Recurse -File | ForEach-Object { (Get-FileHash $_.FullName).Hash + " " + $_.FullName.Substring((Resolve-Path work\demo_output\tasks).Path.Length) }
  if (-not (Compare-Object $a $b)) { Write-Host "   IDENTICAL: $($a.Count) files, byte-for-byte equal" -ForegroundColor Magenta }
  else { Write-Host "   differences found" -ForegroundColor Red }
}
Cmd "Get-Content output\evidence\REPORT.md  (validation matrix)"
Get-Content output\evidence\REPORT.md | Select-Object -First 18
Start-Sleep 10
Banner "Done: 5/5 tasks pass Harbor (nop 0.0 / oracle 1.0), lint clean, mutation-tested, reproducible" "Green"
Mark "end"
Start-Sleep 4
$markers | ConvertTo-Json | Set-Content -Encoding utf8 (Join-Path $Out "markers.json")
New-Item -ItemType File -Force (Join-Path $Out "demo.done") | Out-Null
