<#
  For the start scripts of a run:  . own_the_pc.ps1 ; Use-WholePC
  Waits in the waiting line of all sessions (tools\pc_turn.py --alone) until no test and no render
  is running, and keeps both places until the calling script has ended, also after a crash.
  The start scripts call each other: whoever is inside a script that has the PC does not wait again.
#>
$TurnTool = Join-Path $PSScriptRoot "..\tools\pc_turn.py"
$TurnKeeper = Join-Path $PSScriptRoot "own_the_pc.py"

function Test-PCIsOurs {
    # Ours only while the script that waited still runs: it keeps the file open.
    $lock = "$env:CE_PC_TURN"
    if (-not $lock -or -not (Test-Path -LiteralPath "$lock.ready")) { return $false }
    try { [IO.File]::Open($lock, "Open", "ReadWrite", "None").Close(); return $false } catch [IO.IOException] { return (Test-Path -LiteralPath $lock) }
}

function Use-WholePC([scriptblock]$Meanwhile = {}) {
    # $Meanwhile runs every 2 seconds while waiting; it may end the script.
    if (Test-PCIsOurs) { return }
    if ([Environment]::GetCommandLineArgs() -notcontains "-File") {   # else the line stays taken until the window closes
        Write-Host "STOP: start this script with  powershell -ExecutionPolicy Bypass -File <script>" -ForegroundColor Red; exit 3
    }
    $lock = Join-Path ([IO.Path]::GetTempPath()) "ce_pc_turn_$PID.lock"
    Remove-Item -LiteralPath $lock, "$lock.ready" -ErrorAction SilentlyContinue
    $global:PCTurnLock = [IO.File]::Open($lock, "CreateNew", "ReadWrite", "None")
    $keeper = Start-Process uv -NoNewWindow -PassThru -ArgumentList @("run", "--no-project", "python", "`"$TurnTool`"",
        "platform", "--alone", "--", "uv", "run", "--no-project", "python", "`"$TurnKeeper`"", "`"$lock`"", "`"$lock.ready`"")
    $null = $keeper.Handle                  # without this PowerShell 5.1 forgets the exit code
    $come = $false
    try {
        while (-not (Test-Path -LiteralPath "$lock.ready")) {
            if ($keeper.HasExited) { Write-Host "STOP: the waiting line of the PC does not work (exit $($keeper.ExitCode))." -ForegroundColor Red; exit 3 }
            & $Meanwhile
            Start-Sleep -Seconds 2
        }
        $come = $true
    } finally {                             # given up while waiting: leave the line, with our own programs only
        if (-not $come) {
            if (-not $keeper.HasExited) { & taskkill /T /F /PID $keeper.Id 2>&1 | Out-Null }
            $global:PCTurnLock.Close(); Remove-Item -LiteralPath $lock -ErrorAction SilentlyContinue
        }
    }
    $env:CE_PC_TURN = $lock
}

function Get-OthersAtWork([string]$Also = "vp_once") {
    # Heavy programs that did not use the waiting line. Those that stand in it are not at work.
    @(Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -notmatch 'pc_turn\.py' -and (
        $_.Name -match '^(ffmpeg|pytest)(\.exe)?$' -or ($_.Name -match '^(python|vp|uv)' -and $_.CommandLine -match "pytest|$Also")) }).Count
}
