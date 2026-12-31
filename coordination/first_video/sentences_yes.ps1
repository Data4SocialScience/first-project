<#
  A test video waits at approval 1 because some sentences still sound written (exit 4 of the start).
  Nothing is paid while it waits. The owner reads the sentences and says yes or no in the Platform lead's chat.

  1. Show them (writes nothing):
       powershell -NoProfile -ExecutionPolicy Bypass -File E:\content-engine\coordination\first_video\sentences_yes.ps1 -Run <job folder>
  2. After the owner's own yes in the chat, in a real terminal tab: write it down and go on with the SAME job:
       ... sentences_yes.ps1 -Run <job folder> -Words "<the owner's message, word for word>" -Time <2026-12-31T21:30:00+05:00> -ProfileFile <the settings it began with>

  The approval is written down as the Platform lead's (a developer test), with the owner's words as the note.
  It is never written down as the owner's own. The amount of the job stays as it is; no new money is allowed here.
#>
param([Parameter(Mandatory)][string]$Run, [string]$Words = "", [string]$Time = "",
      [string]$ProfileFile = "E:\content-engine\coordination\first_video\video3_profile.yaml")
$repo = "E:\content-engine\work\platform"
function Stop-Here([string]$why) { Write-Host "NOT CONTINUED: $why. No paid call was made." -ForegroundColor Red; exit 1 }
$env:PYTHONUTF8 = "1"; $env:VP_NETWORK_POLICY = "deny"
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$files = @(Get-ChildItem -Path (Join-Path $Run "run_approvals\job_*.json") -ErrorAction SilentlyContinue)
$db = Join-Path $Run "jobs.db"
if ($files.Count -ne 1 -or -not (Test-Path -LiteralPath $db)) { Stop-Here "$Run does not hold exactly one job" }
$job = $files[0].BaseName
$state = & uv run --directory $repo python (Join-Path $PSScriptRoot "state_of_job.py") $Run
if ("$state" -notlike "waiting_approval*") { Stop-Here "$job does not wait for a person; its state is '$state'" }
$where = @("--db-url", "sqlite:///$db", "--work-dir", $Run)
$shown = @(& uv run --directory $repo vp approvals show $job approval1 @where)
if ($LASTEXITCODE -ne 0) { Stop-Here "the approval cannot be read" }
$from = 0..($shown.Count - 1) | Where-Object { $shown[$_] -match 'THESE LINES SOUND WRITTEN' } | Select-Object -First 1
if ($null -eq $from) { Stop-Here "no sentence of $job waits for a person" }
Write-Host "These sentences wait ($job):"
foreach ($line in $shown[($from + 1)..($shown.Count - 1)]) { if ($line -notmatch '^(  - |    Why: )') { break }; Write-Host $line }
if (-not $Words) { Write-Host "Only shown. Ask the owner; then the same command with -Words and -Time."; exit 0 }
if (-not $Time) { Stop-Here "-Time is missing" }
if ([Console]::IsInputRedirected -or [Console]::IsOutputRedirected) { Stop-Here "this needs a real terminal tab" }
if (-not (Test-Path -LiteralPath $ProfileFile)) { Stop-Here "missing $ProfileFile" }
$seen = ($shown | Select-String -Pattern 'Bundle Hash:\s*([0-9a-f]{16,})' | Select-Object -First 1)
if (-not $seen) { Stop-Here "the shown text names no hash" }
$note = "The owner in the chat, ${Time}: " + ($Words -replace '"', "'")
& uv run --directory $repo vp approve $job approval1 --by "Platform lead" --notes $note --seen-hash $seen.Matches[0].Groups[1].Value @where
if ($LASTEXITCODE -ne 0) { Stop-Here "the yes was refused, see above" }
$video = Split-Path (Split-Path $Run -Parent) -Leaf
& powershell -NoProfile -ExecutionPolicy Bypass -File E:\content-engine\coordination\run_first_video.ps1 -Video $video -ContinueRun $Run -ProfileFile $ProfileFile
exit $LASTEXITCODE
