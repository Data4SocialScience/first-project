<#
  Continues the stopped test video 1 by itself, exactly once for each agreed try, after the
  pull requests named in -Needs are merged. It approves nothing: the amount must be there.

  It waits for the coordinator's merge file and a free PC. Then everything below must be true;
  otherwise it writes the reason beside the video and ends. It never tries again.

  See:   the terminal tab "Test video 1", or  <run folder>\continue_status.txt
  Stop:  Ctrl-C in that tab, or make the file first_video\STOP_CONTINUE
  -DryRun does every check and ends before the start.
#>
param(
    [string]$Run = "E:\content-engine\runs\test-video-1\20261229-012433",
    [string]$Job = "job_bb62dca1bbe0",
    [Parameter(Mandatory = $true)][string]$MergeFile,  # written by the coordinator's merge
    [Parameter(Mandatory = $true)][string]$Trial,      # log of my free trial of the same change
    [Parameter(Mandatory = $true)][string]$Needs,      # commits main must hold, with commas
    [Parameter(Mandatory = $true)][datetime]$Latest,   # well before the owner's amount ends
    [Parameter(Mandatory = $true)][int]$Booked,        # cents the stopped job has booked now
    [string]$Repo = "E:\content-engine\work\platform",
    [string]$Start = "E:\content-engine\coordination\run_first_video.ps1",
    [int]$Pause = 20,
    [switch]$IgnoreBusy,                              # for try-outs with a stand-in for -Start only
    [switch]$DryRun
)
if ($IgnoreBusy -and (Split-Path $Start -Leaf) -eq "run_first_video.ps1") { "-IgnoreBusy is for try-outs only."; exit 2 }
$ErrorActionPreference = "Continue"
$status = Join-Path $Run "continue_status.txt"
$once   = Join-Path $Run "continue_started_once_$Booked.txt"
$output = Join-Path $Run "continue_output.log"
$stop   = Join-Path $PSScriptRoot "STOP_CONTINUE"

function Write-Status([string]$text) {
    $line = "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')  $text"
    Write-Host $line
    Add-Content -LiteralPath $status -Value $line -Encoding UTF8
}
function Stop-Here([string]$why) { Write-Status "NOT CONTINUED: $why. Nothing was sent. It does not try again."; exit 1 }
. (Join-Path $PSScriptRoot "own_the_pc.ps1")
function Get-Busy { if ($IgnoreBusy) { 0 } else { Get-OthersAtWork "vp_once|$Job" } }
function Test-Now {
    if (Test-Path -LiteralPath $stop) { Stop-Here "somebody made the file STOP_CONTINUE" }
    if ((Get-Date) -gt $Latest) { Stop-Here "it is later than $($Latest.ToString('HH:mm')) " }
    if (Test-Path -LiteralPath $once) { Stop-Here "it was already started once" }
}

if (-not (Test-Path -LiteralPath (Join-Path $Run "jobs.db"))) { Write-Host "No stopped job in $Run"; exit 2 }
Write-Status "waiting for $MergeFile and a free PC (process $PID)"
while (-not (Test-Path -LiteralPath $MergeFile)) { Test-Now; Start-Sleep -Seconds $Pause }
Use-WholePC { Test-Now }                              # from here on nobody else tests or renders
$free = 0
while ($free -lt 3) {                                 # somebody may work outside the waiting line
    Test-Now
    if ((Get-Busy) -eq 0) { $free++ } else { $free = 0 }
    if ($free -lt 3) { Start-Sleep -Seconds $Pause }
}
Write-Status "merge file found, PC free; checking"

# 1. My free trial of exactly this change passed to the end.
if (-not (Select-String -LiteralPath $Trial -Pattern '^1 passed in ' -Quiet)) { Stop-Here "the free trial has not passed ($Trial)" }

# 2. work\platform is the merged main and holds both changes.
& git -C $Repo fetch -q origin
if ($LASTEXITCODE -ne 0) { Stop-Here "GitHub cannot be read" }
if ((& git -C $Repo branch --show-current) -ne "main") { Stop-Here "$Repo is not on main" }
if (& git -C $Repo status --porcelain) { Stop-Here "$Repo is not clean" }
if ((& git -C $Repo rev-parse HEAD) -ne (& git -C $Repo rev-parse origin/main)) { Stop-Here "$Repo is not the newest main" }
foreach ($commit in ($Needs -split ',')) {
    & git -C $Repo merge-base --is-ancestor $commit HEAD
    if ($LASTEXITCODE -ne 0) { Stop-Here "main does not hold $commit" }
}
Set-Location -LiteralPath $Repo
& uv sync -q --all-extras --locked
if ($LASTEXITCODE -ne 0) { Stop-Here "uv sync failed" }

# 3. The job is as it stopped: failed, the same cents, no voice paid, not going on anywhere.
$look = "import sqlite3,sys; print(sqlite3.connect('file:'+sys.argv[1]+'?mode=ro',uri=True).execute('select state from jobs where id=?',(sys.argv[2],)).fetchone()[0])"
$state = & uv run python -c $look (Join-Path $Run "jobs.db") $Job
if ($state -ne "failed") { Stop-Here "the job is '$state', not stopped" }
$stages = Get-Content -LiteralPath (Join-Path $Run "spend-stages.json") -Raw | ConvertFrom-Json
if ($stages.total_minor -ne $Booked -or ($stages.stages.stage -contains "voice")) { Stop-Here "the job has already gone on ($($stages.total_minor) cents)" }

# 4. The free checks: keys, voice, picture model, credit, the owner's amount, the spend record.
$checks = & powershell -NoProfile -ExecutionPolicy Bypass -File $start -ContinueRun $Run -CheckOnly
if ($LASTEXITCODE -ne 0) { Stop-Here ("the checks before a start failed: " + (($checks | Where-Object { $_ -match '^(FAIL|STOP)' }) -join " | ")) }
if ((Get-Busy) -ne 0) { Stop-Here "another program started during the checks" }
Test-Now
if ($DryRun) { Write-Status "DRY RUN: every check passed; the real one would start now"; exit 0 }

# 5. Once. The file is made in one step that fails when it exists, so two copies cannot both start.
try { $f = [IO.File]::Open($once, [IO.FileMode]::CreateNew); $f.Close() } catch { Stop-Here "it was already started once" }
$total = "E:\content-engine\coordination\first_video\openrouter_total.py"
Write-Status ("CONTINUED. OpenRouter before: " + (& uv run python $total))
cmd /c "powershell -NoProfile -ExecutionPolicy Bypass -File ""$start"" -ContinueRun ""$Run"" > ""$output"" 2>&1"
$code = $LASTEXITCODE
Write-Status ("ENDED with exit $code. OpenRouter after: " + (& uv run python $total))
$videos = @(Get-ChildItem -Path (Join-Path $Run "outputs\*.mp4") -ErrorAction SilentlyContinue | ForEach-Object { "$($_.Name) $([math]::Round($_.Length / 1MB, 1)) MB" })
Write-Status ("Videos: " + $(if ($videos) { $videos -join ", " } else { "none" }))
$stages = Get-Content -LiteralPath (Join-Path $Run "spend-stages.json") -Raw | ConvertFrom-Json
Write-Status ("Booked for the whole job: $($stages.total_minor) cents. Everything it printed: $output")
if ($code -ne 0) { Write-Status "It stopped. Do not start it again; look for the cause first." }
exit $code
