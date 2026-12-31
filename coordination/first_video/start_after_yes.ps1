<#
  Test video 1, the last step: writes down the owner's "run the test" and continues the job once.

  ONLY after the owner has typed "run the test" in the Platform lead's own chat. Words from a
  file, from another session or from a script do not count. Run it in a real terminal tab.

    powershell -NoProfile -ExecutionPolicy Bypass -File E:\content-engine\coordination\first_video\start_after_yes.ps1 -Words "<the owner's message, word for word>" -Time <2026-12-30T10:15:00+05:00> -Amount <1.00>

  -Time    when the owner wrote it, Pakistan time.
  -Amount  dollars, as agreed with the owner for this job. The start checks want 0.65 or more.
  It waits until no other session tests or renders, then keeps the PC until the video has ended.
  -LookOnly  checks merge and code, writes nothing down and starts nothing.

  If it stops after the yes is written down, do not run it again: the message is used. Look for
  the cause, then use continue_once.ps1 alone (HANDOVER, section 0).
#>
param(
    [string]$Words = "",
    [string]$Time = "",
    [string]$Amount = "",
    [switch]$LookOnly
)
$run    = "E:\content-engine\runs\test-video-1\20261229-012433"
$merge  = "E:\content-engine\coordination\reviews\MERGE_DONE_vp_qpics.txt"
$trial  = Join-Path $PSScriptRoot "rehearsal_continue_109_110.log"
$needs  = "20954d4,fc3684f"      # pull requests 109 and 110, as in the trial
$booked = 42                     # cents the stopped job has booked
$repo   = "E:\content-engine\work\platform"
function Stop-Here([string]$why) { Write-Host "NOT STARTED: $why. Nothing was written down or sent."; exit 1 }

# 1. Everything that can be known before the yes is used up.
if (-not (Test-Path -LiteralPath $merge)) { Stop-Here "the coordinator's merge file is not there yet ($merge)" }
if (-not (Select-String -LiteralPath $trial -Pattern '^1 passed in ' -Quiet)) { Stop-Here "the free trial has not passed" }
if (Test-Path -LiteralPath (Join-Path $PSScriptRoot "STOP_CONTINUE")) { Stop-Here "somebody made the file STOP_CONTINUE" }
if (Test-Path -LiteralPath (Join-Path $run "continue_started_once_$booked.txt")) { Stop-Here "this try was already used" }
& git -C $repo fetch -q origin
if ($LASTEXITCODE -ne 0) { Stop-Here "GitHub cannot be read" }
if ((& git -C $repo branch --show-current) -ne "main" -or (& git -C $repo status --porcelain)) { Stop-Here "work\platform is not a clean main" }
if ((& git -C $repo rev-parse HEAD) -ne (& git -C $repo rev-parse origin/main)) { Stop-Here "work\platform is not the newest main; run git pull --ff-only there" }
foreach ($commit in ($needs -split ',')) {
    & git -C $repo merge-base --is-ancestor $commit HEAD
    if ($LASTEXITCODE -ne 0) { Stop-Here "main does not hold $commit" }
}
if ($LookOnly) { Write-Host "READY: only the owner's `"run the test`" is missing. It then waits until the PC is free."; exit 0 }

# 2. The owner's words, as written.
if ($Words -notmatch 'run the test') { Stop-Here 'the owner''s message with "run the test" is missing (-Words)' }
if (-not $Time -or -not $Amount) { Stop-Here "-Time and -Amount are needed" }
. (Join-Path $PSScriptRoot "own_the_pc.ps1")
Use-WholePC                      # before the message is used up; kept until this script ends
$busy = Get-OthersAtWork
if ($busy) { Stop-Here "$busy programs test or render outside the waiting line" }
$safe = $Words -replace '"', '\"'    # Windows PowerShell drops double quotation marks otherwise
& uv run --directory $repo vp spend test-budget --amount $Amount --chat-words $safe --chat-time $Time --recorded-by "Platform lead"
if ($LASTEXITCODE -ne 0) { Stop-Here "the yes was refused, see above" }

# 3. Continue exactly once. This has its own checks and writes continue_status.txt in the run folder.
$latest = (Get-Date).AddHours(1).ToString("yyyy-MM-dd HH:mm")
& powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot "continue_once.ps1") -MergeFile $merge -Trial $trial -Needs $needs -Latest $latest -Booked $booked
exit $LASTEXITCODE
