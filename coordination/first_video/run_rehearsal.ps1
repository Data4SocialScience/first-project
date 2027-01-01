<#
  Free rehearsal of a whole video: the profile of test video 1, the real commands, made-up services.
  It stops twice on purpose and goes on: no credit at the look at the whole film, then an amount
  too small for the voice. Uses a separate spend record; checks that the real one stays the same.
  It waits for the whole PC by itself (own_the_pc.ps1); do not start it through pc_turn.py.
  -OnlyPictures ends before voice and films: start that one through  pc_turn.py platform -- powershell ...
  -NewScript uses the new way of writing (VP_SCRIPT_STAGE=new), with the answers in new_way_answers.py.
  -OnlyScript with it: two minutes, the script part only; start it through pc_turn.py like -OnlyPictures.
  Each one that passes leaves its script as a ready one: runs\rehearsals\ready_script_rehearsal.json.
  -ReadyScript <file> with -NewScript: the video says the script in that file, and no text is asked again.
  -KeepIn <folder> keeps the finished files to look at.
  In <folder>\plan: script, shots, word times, edit plan, both timelines and own_sentence.json (how long each
  picture is shown during its own sentence), also when the rehearsal fails. See keep_plan.py.

    powershell -ExecutionPolicy Bypass -File E:\content-engine\coordination\first_video\run_rehearsal.ps1

  -WorkCopy must be a work copy on the main you want to rehearse. Never use work\platform:
  the test file is copied in for the run, and the real start needs that folder clean.
#>
param(
    [string]$WorkCopy = "E:\content-engine\work\platform-chat-yes",
    [string]$LogName = "rehearsal.log",
    [string]$KeepIn = "",
    [string]$Test = "rehearsal_video1.py",   # rehearsal_presenter.py: a short film with a speaking person
    [string]$ProfileFile = "",               # video3_profile.yaml: the settings of test video 3
    [string]$TopicFile = "",                 # video3_topic.txt: the owner's words, UTF-8
    [switch]$Straight,                       # one run to the end, as we expect the paid video; without it two stops
    [switch]$OnlyPictures,
    [switch]$NewScript,
    [switch]$OnlyScript,
    [string]$ReadyScript = "",
    [switch]$Waiting                         # with -OnlyScript: a sentence stays marked, so the video waits for a person
)
if ($OnlyScript -and -not $NewScript) { "-OnlyScript needs -NewScript."; exit 1 }
if ($ReadyScript -and ($OnlyScript -or -not $NewScript -or -not (Test-Path -LiteralPath $ReadyScript))) { "-ReadyScript needs a file that is there, -NewScript, and more than -OnlyScript."; exit 1 }
if ($ReadyScript -and -not (Test-Path -LiteralPath (Join-Path $WorkCopy "src\vp\scripting\ready.py"))) { "This version cannot use a ready script."; exit 1 }
$env:VP_READY_SCRIPT = $(if ($ReadyScript) { (Resolve-Path -LiteralPath $ReadyScript).ProviderPath } else { "" })
if ((Split-Path $WorkCopy -Leaf) -eq "platform") { "Not in work\platform."; exit 1 }
# Alone on the PC it stays behind the owner's own programs; its children inherit this. In a place beside
# another session it must not: on 31 Dec it got no processor time at all there and only blocked the place.
# It is lowered only after the wait (below): on 31 Dec the lowered one could not even take its ticket.
$env:PYTHONUTF8 = "1"
$env:VP_KEEP_IN = $KeepIn
$env:VP_REHEARSE_STRAIGHT = $(if ($Straight) { "1" } else { "" })
$env:VP_REHEARSE_WAIT = $(if ($Waiting) { "1" } else { "" })
if ($Waiting -and -not $OnlyScript) { "-Waiting needs -OnlyScript."; exit 1 }
$env:VP_REHEARSE_PROFILE = $(if ($ProfileFile -and -not [IO.Path]::IsPathRooted($ProfileFile)) { Join-Path $PSScriptRoot $ProfileFile } else { $ProfileFile })
$env:VP_REHEARSE_TOPIC_FILE = $(if ($TopicFile -and -not [IO.Path]::IsPathRooted($TopicFile)) { Join-Path $PSScriptRoot $TopicFile } else { $TopicFile })
$env:VP_ONLY_PICTURES = $(if ($OnlyPictures) { "1" } else { "" })
$env:VP_SCRIPT_STAGE = $(if ($NewScript) { "new" } else { "old" })
$env:VP_ONLY_SCRIPT = $(if ($OnlyScript) { "1" } else { "" })
. (Join-Path $PSScriptRoot "own_the_pc.ps1")
if (-not ($OnlyPictures -or $OnlyScript)) { Use-WholePC }
if (-not ($OnlyPictures -or $OnlyScript)) { (Get-Process -Id $PID).PriorityClass = "BelowNormal" }
$real = "C:\ProgramData\content-engine\spend.db"
$copy = Join-Path $WorkCopy "tests\test_zz_video1_$PID.py"
$log  = Join-Path $PSScriptRoot $LogName
$before = (Get-FileHash $real).Hash
Set-Location $WorkCopy
$code = "$(git rev-parse HEAD)$(if (git status --porcelain) { ' CHANGED' })"   # before the test file is copied in
Copy-Item (Join-Path $PSScriptRoot $Test) $copy
try {
    cmd /c "uv run --no-sync pytest tests/test_zz_video1_$PID.py -s -p no:warnings > ""$log"" 2>&1"
    $result = $LASTEXITCODE
    Add-Content -LiteralPath $log -Value "CODE $code", "WRITING $env:VP_SCRIPT_STAGE" -Encoding utf8   # start_new_after_yes.ps1 compares it
    "exit $result at $(Get-Date -Format HH:mm:ss), log $log"
} finally { Remove-Item $copy }
if ($before -eq (Get-FileHash $real).Hash) { "real spend record untouched" } else { "real spend record CHANGED" }
exit $result   # so that the caller sees a failure too
