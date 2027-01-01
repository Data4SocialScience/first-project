<#
  Test video 1: one command, a finished file out, nobody in between.

  Before the first run, once, in your own terminal (only you may do this):

      uv run --directory E:\content-engine\work\platform vp spend test-budget --amount 1.20 --by "<your own name>"

  Then start the video. Nothing else is needed.

      powershell -ExecutionPolicy Bypass -File E:\content-engine\coordination\run_first_video.ps1

  What it does, in order:
    1. Loads the keys that the stack profile names (OpenRouter,
       ElevenLabs, Pixabay) from E:\content-engine\keys\keys.env into THIS
       process only. The values are
       never printed, never written to a file and never passed on the command
       line, and they disappear when the window closes.
    2. Runs the free checks (first_video\preflight.py) and stops if one fails.
       They include your approved amount: there, in force, and enough left.
       No paid call is made by the checks.
    3. Starts the run and lets it finish on its own. A test video waits at no
       approval, is marked as a test and can never be published. It spends only
       against the amount you approved above.

  Before the checks it waits until no other session tests or renders on this PC, and then
  keeps the PC for itself (tools\pc_turn.py --alone). With -CheckOnly it does not wait.

  Switches:
    -CheckOnly   only the free checks, then stop.
    -Rehearse    one offline rehearsal of the same brief: fixtures only, no key
                 reaches the run, nothing is spent.
    -Topic "..."  the sentence. Without it: the impact of AI on society.
    -Real        a real video instead of a test one: it waits for your two
                 approvals and uses first_video\owner_profile.yaml, where your
                 own name must be written in by you.
    -ContinueRun <folder>   go on with a stopped test video; makes no new job.
                 The same free checks run first. With -CheckOnly it stops there.
    -Cap "1.00"   with -Real only, the highest that run may cost.
    -Video test-video-2  the folder under runs. Every new video gets its own: the cost table
                 counts one video for each folder.
    -ProfileFile <profile.yaml>  other settings than those of test video 1, for example with a
                 speaking person. Only for a test video (test_run: true). A stopped video with a
                 person goes on only with the settings that name the same person.
    -NewScript   the new way of writing (VP_SCRIPT_STAGE=new). Only for a new test video: a stopped
                 one goes on in the way it began, whatever is given here.
    -ReadyScript <file>  with -NewScript: research and script that were written, paid and read before.
                 The video says exactly that text. A copy stays in the run folder, and a continue uses it.
#>
[CmdletBinding()]
param(
    [string]$Topic = "the impact of AI on society",
    [string]$Cap = "1.00",
    [ValidatePattern("^test-video-\d+[a-z]?$")][string]$Video = "test-video-1",
    [string]$ContinueRun = "",
    [string]$ProfileFile = "",
    [switch]$NewScript,
    [string]$ReadyScript = "",
    [switch]$CheckOnly,
    [switch]$Rehearse,
    [switch]$Real
)

$ErrorActionPreference = "Stop"

$Repo      = "E:\content-engine\work\platform"
$KeyFile   = "E:\content-engine\keys\keys.env"
$Here      = Split-Path -Parent $MyInvocation.MyCommand.Path
if ($Real) {
    $OwnerFile = Join-Path $Here "first_video\owner_profile.yaml"
} else {
    $OwnerFile = Join-Path $Here "first_video\video1_profile.yaml"
}
if ($ProfileFile -ne "") {
    if ($Real -or $Rehearse) { Write-Host "STOP: -ProfileFile is for a test video only." -ForegroundColor Red; exit 2 }
    if (-not (Test-Path -LiteralPath $ProfileFile)) { Write-Host "STOP: missing $ProfileFile" -ForegroundColor Red; exit 2 }
    $OwnerFile = (Resolve-Path -LiteralPath $ProfileFile).ProviderPath
}
if ($NewScript -and ($Real -or $Rehearse)) { Write-Host "STOP: -NewScript is for a test video only." -ForegroundColor Red; exit 2 }
Remove-Item Env:VP_READY_SCRIPT -ErrorAction SilentlyContinue   # only what is said here, never left from the window
$KnowsReady = Test-Path -LiteralPath (Join-Path $Repo "src\vp\scripting\ready.py")
if ($ReadyScript -ne "") {
    if (-not $NewScript -or $ContinueRun -ne "") { Write-Host "STOP: -ReadyScript needs -NewScript and a new test video." -ForegroundColor Red; exit 2 }
    if (-not (Test-Path -LiteralPath $ReadyScript)) { Write-Host "STOP: missing $ReadyScript" -ForegroundColor Red; exit 2 }
    # A main without it would say nothing, and write and pay a script of its own.
    if (-not $KnowsReady) { Write-Host "STOP: this main cannot use a ready script." -ForegroundColor Red; exit 2 }
    $ReadyScript = (Resolve-Path -LiteralPath $ReadyScript).ProviderPath
    Write-Host "Ready script:  $ReadyScript ($((Get-FileHash -LiteralPath $ReadyScript).Hash))"
}
$Preflight = Join-Path $Here "first_video\preflight.py"
$Stamp     = Get-Date -Format "yyyyMMdd-HHmmss"
$OutRoot   = "E:\content-engine\runs\$Video"     # outside the repository; one folder for each video
if ($Rehearse) {
    $OwnerFile = Join-Path $Here "first_video\owner_profile_rehearsal.yaml"
    $OutDir = Join-Path $OutRoot "rehearsal-$Stamp"
} else {
    $OutDir = Join-Path $OutRoot $Stamp
}

foreach ($needed in @($Repo, $KeyFile, $OwnerFile, $Preflight)) {
    if (-not (Test-Path -LiteralPath $needed)) {
        Write-Host "STOP: missing $needed" -ForegroundColor Red
        exit 2
    }
}

# Which keys this run needs is not written here: the stack profile in the chosen
# profile file names them in its own "secret_refs", so this script cannot drift
# from the profile. A rehearsal needs none at all.
$ProfileText = Get-Content -LiteralPath $OwnerFile -Raw
if ($ProfileText -match "(?m)^\s*stack_profile:\s*(\S+)") {
    $StackProfile = $Matches[1]
} else {
    $StackProfile = ""
}
$NeededKeys = @()
$OptionalKeys = @()
$StackFile = Join-Path $Repo ("config\profiles\" + $StackProfile + ".yaml")
if ((-not $Rehearse) -and (Test-Path -LiteralPath $StackFile)) {
    $inside = $false
    foreach ($line in (Get-Content -LiteralPath $StackFile -Encoding UTF8)) {
        if ($line -match "^secret_refs:") { $inside = $true; continue }
        if (-not $inside) { continue }
        if ($line -match "^\S") { break }
        if ($line -notmatch ":") { continue }
        $value = ($line -split ":", 2)[1]
        $name = (($value -split "#", 2)[0]).Trim()
        if ($name -eq "") { continue }
        if ($value.ToLower() -match "optional") {
            $OptionalKeys += $name
        } else {
            $NeededKeys += $name
        }
    }
}
if ((-not $Rehearse) -and $NeededKeys.Count -eq 0) {
    Write-Host "STOP: $StackFile names no keys in secret_refs." -ForegroundColor Red
    exit 2
}

# --- the keys, into this process only ----------------------------------------
$loaded = @()
foreach ($line in (Get-Content -LiteralPath $KeyFile -Encoding UTF8)) {
    $text = $line.Trim()
    if ($text -eq "" -or $text.StartsWith("#")) { continue }
    $split = $text.IndexOf("=")
    if ($split -lt 1) { continue }
    $name = $text.Substring(0, $split).Trim()
    if (($NeededKeys -notcontains $name) -and ($OptionalKeys -notcontains $name)) { continue }
    $value = $text.Substring($split + 1).Trim().Trim('"').Trim("'")
    if ($value -ne "") {
        Set-Item -Path ("Env:" + $name) -Value $value
        $loaded += $name
    }
    Remove-Variable value
}
$missing = @($NeededKeys | Where-Object { $loaded -notcontains $_ })
if ($missing.Count -gt 0) {
    Write-Host ("STOP: no value in keys.env for " + ($missing -join ", ")) -ForegroundColor Red
    exit 2
}
if ($loaded.Count -gt 0) {
    Write-Host ("Keys loaded for this window only: " + ($loaded -join ", ") + " (values not shown)")
} else {
    Write-Host "No key is loaded: the rehearsal runs on fixtures."
}

# --- folders and policy, for this process only -------------------------------
$env:VP_NETWORK_POLICY = "deny"     # the session raises it to allow_listed for a paid run
$env:VP_ALLOW_OWNER_MEDIA_EGRESS = "0"   # no face and no voice leaves this PC, unless allowed below or by the session
$env:VP_SCRIPT_STAGE = $(if ($NewScript) { "new" } else { "old" })   # always said, never left from the window
$env:VP_REPO = $Repo
$env:PYTHONUTF8 = "1"               # Urdu on a Windows console
Write-Host "Output folder: $OutDir"   # made when the session really starts, not before
Write-Host "Profile:       $OwnerFile"
Write-Host ""

Set-Location -LiteralPath $Repo

# --- the whole PC for this run: no test and no other render beside it -----------
. (Join-Path $Here "first_video\own_the_pc.ps1")
if (-not $CheckOnly) { Use-WholePC }

# --- continue a stopped test video: the SAME job, so finished calls are not paid again ---
if ($ContinueRun -ne "") {
    if ($Real -or $Rehearse) { Write-Host "STOP: -ContinueRun is for a test video only." -ForegroundColor Red; exit 2 }
    $files = @(Get-ChildItem -Path (Join-Path $ContinueRun "run_approvals\job_*.json") -ErrorAction SilentlyContinue)
    $jobs = Join-Path $ContinueRun "jobs.db"
    if ($files.Count -ne 1 -or -not (Test-Path -LiteralPath $jobs)) {
        Write-Host "STOP: $ContinueRun does not hold exactly one started job." -ForegroundColor Red
        exit 2
    }
    $spend = Get-Content -LiteralPath $files[0].FullName -Raw -Encoding UTF8 | ConvertFrom-Json
    $env:VP_NETWORK_POLICY = "allow_listed"
    $env:VP_M1_PROVIDER = $spend.text_provider
    $env:VP_M1_MODEL = $spend.text_model
    $env:VP_RUN_APPROVALS_DIR = $files[0].DirectoryName
    # In the other way of writing the whole script would be paid again, so the job says it, not the caller.
    $way = & uv run python (Join-Path $Here "first_video\way_of_writing.py") $ContinueRun
    if ($LASTEXITCODE -ne 0 -or @("new", "old") -notcontains "$way") { Write-Host "STOP: it is not clear in which way this script was written." -ForegroundColor Red; exit 2 }
    if ($NewScript -and "$way" -ne "new") { Write-Host "STOP: this job began in the old way of writing; leave -NewScript out." -ForegroundColor Red; exit 2 }
    $env:VP_SCRIPT_STAGE = "$way"
    Write-Host "Way of writing: $way (from the job itself)"
    $kept = Join-Path $ContinueRun "ready_script.json"
    if (Test-Path -LiteralPath $kept) {
        if (-not $KnowsReady) { Write-Host "STOP: this job has a ready script, and this main cannot use one." -ForegroundColor Red; exit 2 }
        $env:VP_READY_SCRIPT = $kept
        Write-Host "Ready script:  $kept"
    }
    Write-Host ("Continuing " + $files[0].BaseName + " in $ContinueRun. No new job is made.")
    & uv run python $Preflight --online ("--profile=" + $OwnerFile) --test-video ("--continue=" + $ContinueRun)
    if ($LASTEXITCODE -ne 0) {
        Write-Host "Nothing was sent and nothing was spent. The job stays as it is." -ForegroundColor Red
        exit $LASTEXITCODE
    }
    # A clip of a person may leave this PC only when this job began with that person AND the owner's
    # amount names a part for them. The person's permission itself is checked by the presenter step.
    $shown = & uv run python (Join-Path $Here "first_video\person_of.py") (Join-Path $ContinueRun "brief.yaml")
    if ($LASTEXITCODE -ne 0) { Write-Host "STOP: the brief of this job cannot be read." -ForegroundColor Red; exit 2 }
    $named = & uv run python (Join-Path $Here "first_video\person_of.py") $OwnerFile
    if ($LASTEXITCODE -ne 0 -or "$shown" -ne "$named") {
        Write-Host "STOP: this job shows '$shown', the settings show '$named'. Give the settings it began with: -ProfileFile" -ForegroundColor Red
        exit 2
    }
    if ($shown -ne "nobody") {
        if ([int]$spend.presenter_max_minor -le 0) { Write-Host "STOP: the owner's amount names no part for the speaking person." -ForegroundColor Red; exit 2 }
        $env:VP_ALLOW_OWNER_MEDIA_EGRESS = "1"
        Write-Host "This job shows a speaking person; their clip may be sent."
    }
    if ($CheckOnly) { exit 0 }
    & uv run vp resume $files[0].BaseName --db-url ("sqlite:///" + $jobs) --work-dir $ContinueRun --auto-approve
    $code = $LASTEXITCODE
    # "vp resume" ends with 0 also when the job still waits for a person. That is not finished.
    if ($code -eq 0) {
        $state = & uv run python (Join-Path $Here "first_video\state_of_job.py") $ContinueRun
        if ("$state" -like "waiting_approval*") {
            Write-Host "The video still waits for a person. Nothing was paid. Next step: first_video\sentences_yes.ps1 -Run $ContinueRun" -ForegroundColor Yellow
            exit 4
        }
        if ("$state" -ne "delivered_dry_run") { Write-Host "The job ended, but its state is '$state'. Look before you call it finished." -ForegroundColor Red; exit 1 }
    }
    exit $code
}

# --- the free checks ----------------------------------------------------------
$checkArgs = @("run", "python", $Preflight)
if ($Rehearse) {
    $checkArgs += "--offline"
} else {
    $checkArgs += @("--online", ("--profile=" + $OwnerFile))
    if (-not $Real) { $checkArgs += "--test-video" }
}
& uv @checkArgs
if ($LASTEXITCODE -ne 0) {
    Write-Host "Nothing was started and nothing was spent." -ForegroundColor Red
    exit $LASTEXITCODE
}
Write-Host ""
if ($CheckOnly) { exit 0 }

# --- the session ---------------------------------------------------------------
if ($Real -and -not $Rehearse) {
    # The approval record carries the name in the profile, whatever it says, and
    # only the owner's own machine may mark the approvals as the owner's. A test
    # video needs none of this: its name comes from the amount the owner typed.
    $profileText = Get-Content -LiteralPath $OwnerFile -Raw
    if ($profileText -match "PUT YOUR OWN NAME HERE") {
        Write-Host "STOP: open $OwnerFile and put your own name in the approver line." -ForegroundColor Red
        Write-Host "It goes into the approval record exactly as written, so the placeholder will not do."
        exit 2
    }
    if ($profileText -notmatch "(?m)^\s*approver_role:\s*owner\s*$") {
        Write-Host "STOP: this run would be marked a DEVELOPER TEST and could not be published." -ForegroundColor Red
        Write-Host "If you are the owner, add this line to $OwnerFile and start again:"
        Write-Host "    approver_role: owner"
        Write-Host "Nobody else may add it for you. Nothing was started and nothing was spent."
        exit 2
    }
}

if ($Topic.Trim() -eq "") {
    $Topic = Read-Host "One sentence: what should this video be about?"
}
if ($Topic.Trim() -eq "") {
    Write-Host "STOP: no sentence, no video." -ForegroundColor Red
    exit 2
}

New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
Set-Content -LiteralPath (Join-Path $OutDir "way_of_writing.txt") -Value $env:VP_SCRIPT_STAGE -Encoding ascii   # a continue reads it
if ($ReadyScript -ne "") {
    $env:VP_READY_SCRIPT = Join-Path $OutDir "ready_script.json"
    Copy-Item -LiteralPath $ReadyScript -Destination $env:VP_READY_SCRIPT -ErrorAction Stop
}
# Windows PowerShell 5.1 drops double quotation marks on the way to a program:
# 'AI and the "future" of work' arrives as 'AI and the future of work'. Escaping
# them keeps the sentence the owner typed. Tested both ways before trusting it.
$SafeTopic = $Topic -replace '"', '\"'
$runArgs = @("run", "python", "scripts\vp_once.py", $SafeTopic, "--profile", $OwnerFile,
             "--work-dir", $OutDir)
if ($Rehearse) {
    Write-Host "Offline rehearsal: fixtures only, no key reaches the run, nothing is spent."
} elseif ($Real) {
    $runArgs += @("--cap", $Cap)
    Write-Host "Real run. It may cost up to `$$Cap. You will be asked to type the cap to"
    Write-Host "authorize it, and then for Approval 1 and Approval 2."
} else {
    # No cap is passed: a test video spends against the amount the owner
    # approved, and the run is held to what is left of it.
    Write-Host "Test video. It runs to the end on its own, against the amount you approved."
    Write-Host "It is marked as a test and can never be published."
}
Write-Host ""
& uv @runArgs
$code = $LASTEXITCODE
Write-Host ""
if ($code -eq 0) {
    Write-Host "Finished. The video and everything about this run are in $OutDir" -ForegroundColor Green
} elseif ($code -eq 4) {
    Write-Host "The video waits for a person: some sentences still sound written. Nothing is paid while it waits." -ForegroundColor Yellow
    Write-Host "Next step: first_video\sentences_yes.ps1 -Run $OutDir"
} else {
    Write-Host "The session stopped (exit $code). What it printed above says where." -ForegroundColor Yellow
    Write-Host 'Nothing more is sent. The command "vp spend status" shows what today has used.'
}
exit $code
