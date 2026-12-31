<#
  Goes on with a stopped test video, once for each free trial that passed on exactly this main.
  No yes is written down here: the owner's amount of the job itself is used, and run_first_video.ps1 checks it.

    powershell -NoProfile -ExecutionPolicy Bypass -File ...\continue_after_trial.ps1 -Name test-video-2 -Job <job folder> -Trial continue_copy_main.log
#>
param([Parameter(Mandatory)][string]$Name, [Parameter(Mandatory)][string]$Job, [Parameter(Mandatory)][string]$Trial)
$repo = "E:\content-engine\work\platform"; $folder = "E:\content-engine\runs\$Name"
$status = Join-Path $folder "start_status.txt"; $log = Join-Path $PSScriptRoot $Trial
$total = Join-Path $PSScriptRoot "openrouter_total.py"
function Stop-Here([string]$why) { Write-Host "NOT CONTINUED: $why. No paid call was made." -ForegroundColor Red; exit 1 }
$now = (& git -C $repo rev-parse HEAD); & git -C $repo fetch -q origin
if ($now -ne (& git -C $repo rev-parse origin/main) -or (& git -C $repo status --porcelain)) { Stop-Here "work\platform is not the newest, clean main" }
if (-not (Select-String -LiteralPath $log -Pattern "^CODE $now\s*$" -Quiet)) { Stop-Here "the trial did not run on $($now.Substring(0,7))" }
if (-not (Select-String -LiteralPath $log -Pattern '^1 passed in ' -Quiet)) { Stop-Here "the trial has not passed" }
if (Test-Path -LiteralPath (Join-Path $PSScriptRoot "HOLD_$Name.txt")) { Stop-Here "$Name is on hold" }
$once = Join-Path $folder "continued_on_$($now.Substring(0,7)).txt"
. (Join-Path $PSScriptRoot "own_the_pc.ps1")
Use-WholePC
try { $f = [IO.File]::Open($once, [IO.FileMode]::CreateNew); $f.Close() } catch { Stop-Here "it already went on once with this main" }
function Write-Status([string]$text) { $line = "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')  $text"; Write-Host $line; Add-Content -LiteralPath $status -Value $line -Encoding UTF8 }
Write-Status ("CONTINUED on $($now.Substring(0,7)). OpenRouter before: " + (& uv run --directory $repo python $total))
& powershell -NoProfile -ExecutionPolicy Bypass -File E:\content-engine\coordination\run_first_video.ps1 -Video $Name -ContinueRun $Job
$code = $LASTEXITCODE
Write-Status ("ENDED with exit $code. OpenRouter after: " + (& uv run --directory $repo python $total))
if ($code -eq 4) { Write-Status "It waits for a person: some sentences still sound written. Go on with sentences_yes.ps1." }
elseif ($code -ne 0) { Write-Status "It stopped. Do not go on again; look for the cause first." }
exit $code
