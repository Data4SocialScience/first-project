<#
  Starts ONE new whole test video after the owner's "run the test". Made for test video 2.

  ONLY after the owner has typed "run the test" in the Platform lead's own chat. Words from a
  file, from another session or from a script do not count. Run it in a real terminal tab.

    powershell -NoProfile -ExecutionPolicy Bypass -File E:\content-engine\coordination\first_video\start_new_after_yes.ps1 -Words "<the owner's message, word for word>" -Time <2026-12-30T10:15:00+05:00> -Amount 1.10

  -Time    when the owner wrote it, Pakistan time.   -Amount  dollars, as the owner wrote it.
  -Topic   the sentence for the video; the same as video 1, so that the two can be compared.
  -TopicFile  the same from a UTF-8 file, for Urdu. For test video 3: video3_topic.txt.
  -ProfileFile  other settings than those of test video 1, for example with a speaking person.
  -Presenter    with a person only: the part of -Amount that is for them, as the owner wrote it.
  -NewScript    the new way of writing; then -Trial must be a rehearsal in the new way too.
  -ReadyScript  a file with the research and script that the owner has read; needs -NewScript. The
                rehearsal in -Trial must have used exactly this file (run_rehearsal.ps1 -ReadyScript).
  -LookOnly  every free check, writes nothing down and starts nothing.
  It waits until no other session tests or renders, then keeps the PC until the video has ended.

  It starts one time for each video name. If it stops later, never start it again: that would be a
  new job, paid from the beginning. Find the cause, then  run_first_video.ps1 -Video <name>
  -ContinueRun <folder>  goes on with the same job.
#>
param(
    [string]$Words = "",
    [string]$Time = "",
    [string]$Amount = "",
    [string]$Topic = "the impact of AI on society",
    [string]$TopicFile = "",  # the owner's sentence in a UTF-8 file, instead of -Topic
    [string]$Name = "test-video-2",
    [string]$ProfileFile = "E:\content-engine\coordination\first_video\video1_profile.yaml",
    [string]$Presenter = "",
    [string]$Trial = "",      # needed: the log of my free rehearsal of the main that is used
    [switch]$NewScript,
    [string]$ReadyScript = "",
    [switch]$LookOnly
)
if ($TopicFile) {
    if (-not [IO.Path]::IsPathRooted($TopicFile)) { $TopicFile = Join-Path $PSScriptRoot $TopicFile }
    $Topic = [IO.File]::ReadAllText($TopicFile, [Text.Encoding]::UTF8).Trim()
}
$way = @(); if ($NewScript) { $way = @("-NewScript") }
if ($ReadyScript) { $way += @("-ReadyScript", $ReadyScript) }
$repo   = "E:\content-engine\work\platform"
$start  = "E:\content-engine\coordination\run_first_video.ps1"
$folder = "E:\content-engine\runs\$Name"
$once   = Join-Path $folder "started_once.txt"
$status = Join-Path $folder "start_status.txt"
$total  = Join-Path $PSScriptRoot "openrouter_total.py"
function Stop-Here([string]$why) { Write-Host "NOT STARTED: $why. No paid call was made." -ForegroundColor Red; exit 1 }
if ($Trial -and -not [IO.Path]::IsPathRooted($Trial)) { $Trial = Join-Path $PSScriptRoot $Trial }
$who = & uv run --directory $repo python (Join-Path $PSScriptRoot "person_of.py") $ProfileFile
if ($LASTEXITCODE -ne 0) { Stop-Here "the settings cannot be read ($ProfileFile)" }
if ($who -eq "nobody" -and $Presenter) { Stop-Here "-Presenter, but nobody speaks in $ProfileFile" }
function Test-Ready {
    if (Test-Path -LiteralPath (Join-Path $PSScriptRoot "STOP_CONTINUE")) { Stop-Here "somebody made the file STOP_CONTINUE" }
    $hold = Join-Path $PSScriptRoot "HOLD_$Name.txt"   # this video waits for a decision; the file says which
    if (Test-Path -LiteralPath $hold) { Stop-Here "$Name is on hold. $((Get-Content -LiteralPath $hold -Raw -Encoding UTF8).Trim())" }
    if (Test-Path -LiteralPath $once) { Stop-Here "$Name was already started once" }
    if (-not $Trial) { Stop-Here "-Trial is missing: the log of the free rehearsal on this main" }
    # Older rehearsals did not look whether the pictures stand on their own sentences (alarm at 75 %).
    $now = git -C E:\content-engine\work\platform rev-parse HEAD
    if (-not (Select-String -LiteralPath $Trial -Pattern "^CODE $now\s*$" -Quiet -ErrorAction SilentlyContinue)) { Stop-Here "this rehearsal did not run on the main of today, $($now.Substring(0,7)) ($Trial)" }
    if (-not (Select-String -LiteralPath $Trial -Pattern '^OWN SENTENCE 9:16' -Quiet -ErrorAction SilentlyContinue)) { Stop-Here "this rehearsal did not measure the pictures ($Trial)" }
    $new = [bool](Select-String -LiteralPath $Trial -Pattern '^WRITING new' -Quiet -ErrorAction SilentlyContinue)
    if ($new -ne [bool]$NewScript) { Stop-Here "the rehearsal used the $(if ($new) { 'new' } else { 'old' }) way of writing, this start the other one ($Trial)" }
    $used = Select-String -LiteralPath $Trial -Pattern '^READY SCRIPT ([0-9A-Fa-f]{64})' -ErrorAction SilentlyContinue | Select-Object -First 1
    $used = if ($used) { $used.Matches[0].Groups[1].Value } else { "none" }
    $wanted = if ($ReadyScript) { (Get-FileHash -LiteralPath $ReadyScript -ErrorAction Stop).Hash } else { "none" }
    if ($used -ne $wanted) { Stop-Here "the rehearsal used another ready script than this start ($used, not $wanted)" }
    if ($TopicFile -and -not (Select-String -LiteralPath $Trial -SimpleMatch "TOPIC $Topic" -Encoding UTF8 -Quiet -ErrorAction SilentlyContinue)) { Stop-Here "the rehearsal had another topic ($Trial)" }
    if (-not (Select-String -LiteralPath $Trial -Pattern '^1 passed in ' -Quiet -ErrorAction SilentlyContinue)) { Stop-Here "the free rehearsal has not passed ($Trial)" }
    & git -C $repo fetch -q origin
    if ($LASTEXITCODE -ne 0) { Stop-Here "GitHub cannot be read" }
    if ((& git -C $repo branch --show-current) -ne "main" -or (& git -C $repo status --porcelain)) { Stop-Here "work\platform is not a clean main" }
    if ((& git -C $repo rev-parse HEAD) -ne (& git -C $repo rev-parse origin/main)) { Stop-Here "work\platform is not the newest main" }
    & git -C $repo merge-base --is-ancestor 6e532a9 HEAD      # the film is never shorter than its last word
    if ($LASTEXITCODE -ne 0) { Stop-Here "main does not hold the repair of the film length" }
    # All free checks. Before the yes is written down only the amount may be missing.
    $lines = @(& powershell -NoProfile -ExecutionPolicy Bypass -File $start -Video $Name -ProfileFile $ProfileFile @way -CheckOnly)
    $code = $LASTEXITCODE
    $bad = @($lines | Where-Object { $_ -match '^(FAIL|STOP)' -and $_ -notmatch '^FAIL\s+approved amount:' -and $_ -notmatch '^STOP: 1 check\(s\) failed: approved amount' })
    $lines | Where-Object { $_ -match '^(OK\s+(spend record|merged main|openrouter key)|FAIL)' } | ForEach-Object { Write-Host "  $_" }
    if ($bad.Count -or ($code -ne 0 -and -not ($lines -match '^FAIL\s+approved amount:'))) { Stop-Here "the free checks failed (exit $code): $($bad -join ' | ')" }
}
Test-Ready
if ($LookOnly) { Write-Host "READY: only the owner's `"run the test`" is missing. It then waits until the PC is free." -ForegroundColor Green; exit 0 }

# The owner's words, as written.
if ($Words -notmatch 'run the test') { Stop-Here 'the owner''s message with "run the test" is missing (-Words)' }
if ($who -ne "nobody" -and $Presenter -notmatch '^\d+\.\d\d$') { Stop-Here "-Presenter (such as 1.00) is needed: $who speaks in this video" }
if (-not $Time -or $Amount -notmatch '^\d+\.\d\d$') { Stop-Here "-Time and -Amount (such as 1.10) are needed" }
if ([Console]::IsInputRedirected -or [Console]::IsOutputRedirected) { Stop-Here "this needs a real terminal tab" }
. (Join-Path $PSScriptRoot "own_the_pc.ps1")
Use-WholePC                      # before the message is used up; kept until this script ends
$busy = Get-OthersAtWork
if ($busy) { Stop-Here "$busy programs test or render outside the waiting line" }
Test-Ready                       # main may have moved while it waited
$safe = $Words -replace '"', '\"'    # Windows PowerShell drops double quotation marks otherwise
$part = @(); if ($Presenter) { $part = @("--presenter", $Presenter) }
& uv run --directory $repo vp spend test-budget --amount $Amount @part --chat-words $safe --chat-time $Time --recorded-by "Platform lead"
if ($LASTEXITCODE -ne 0) { Stop-Here "the yes was refused, see above" }

New-Item -ItemType Directory -Force -Path $folder | Out-Null
try { $f = [IO.File]::Open($once, [IO.FileMode]::CreateNew); $f.Close() } catch { Stop-Here "$Name was already started once" }
function Write-Status([string]$text) { $line = "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')  $text"; Write-Host $line; Add-Content -LiteralPath $status -Value $line -Encoding UTF8 }
Write-Status ("STARTED. OpenRouter before: " + (& uv run --directory $repo python $total))
& powershell -NoProfile -ExecutionPolicy Bypass -File $start -Video $Name -ProfileFile $ProfileFile @way -Topic $Topic
$code = $LASTEXITCODE
Write-Status ("ENDED with exit $code. OpenRouter after: " + (& uv run --directory $repo python $total))
if ($code -eq 4) { Write-Status "It waits for a person: some sentences still sound written. Go on with sentences_yes.ps1, do not start it again." }
elseif ($code -ne 0) { Write-Status "It stopped. Do not start it again; look for the cause first." }
exit $code
