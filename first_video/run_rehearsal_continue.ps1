<#
  Free: can this stopped test video go on without paying again?
  Copies the stopped run's folder, refuses the picture check once (HTTP 402), then lets it pass
  and goes on to the finished files. Made-up services, a separate spend record, about 6 minutes.

    powershell -ExecutionPolicy Bypass -File E:\content-engine\coordination\first_video\run_rehearsal_continue.ps1 -Run <folder>

  It waits for the whole PC by itself (own_the_pc.ps1); do not start it through pc_turn.py.
  -WorkCopy must stand on the main you want to try. Never work\platform.
#>
param(
    [Parameter(Mandatory = $true)][string]$Run,
    [string]$WorkCopy = "E:\content-engine\work\platform-chat-yes",
    [int]$DoubtEvery = 0,   # 4: every fourth look finds the clip doubtful
    [int]$FitsOneIn = 1,    # 4: three of four candidates are refused for their setting
    [string]$LogName = "rehearsal_continue.log"
)
if ((Split-Path $WorkCopy -Leaf) -eq "platform") { "Not in work\platform."; exit 1 }
(Get-Process -Id $PID).PriorityClass = "BelowNormal"   # its children inherit this
$env:PYTHONUTF8 = "1"
$env:VP_COPY_OF = $Run
$env:VP_DOUBT_EVERY = "$DoubtEvery"
$env:VP_FITS_ONE_IN = "$FitsOneIn"
. (Join-Path $PSScriptRoot "own_the_pc.ps1")
Use-WholePC
$real = "C:\ProgramData\content-engine\spend.db"
$copy = Join-Path $WorkCopy "tests\test_zz_continue_$PID.py"
$log  = Join-Path $PSScriptRoot $LogName
$before = (Get-FileHash $real).Hash
Set-Location $WorkCopy
Copy-Item (Join-Path $PSScriptRoot "rehearsal_continue.py") $copy
try {
    cmd /c "uv run --no-sync pytest tests/test_zz_continue_$PID.py -s -p no:warnings > ""$log"" 2>&1"
    "exit $LASTEXITCODE at $(Get-Date -Format HH:mm:ss), log $log"
} finally { Remove-Item $copy }
if ($before -eq (Get-FileHash $real).Hash) { "real spend record untouched" } else { "real spend record CHANGED" }
