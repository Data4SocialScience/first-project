# Ends when a line with -For stands in the start status of a video, or when its start script is gone.
# The terminal's own program is found by its number, so this can never find itself.
#   powershell -NoProfile -ExecutionPolicy Bypass -File watch_status.ps1 -Name test-video-2 -For STARTED
param([string]$Name = "test-video-2", [string]$For = "ENDED")
$status = "E:\content-engine\runs\$Name\start_status.txt"
$script = @(Get-CimInstance Win32_Process -Filter "Name='powershell.exe'" | Where-Object { $_.CommandLine -match 'start_new_after_yes\.ps1' -and $_.ProcessId -ne $PID })
if ($script.Count -eq 0) { "NOT RUNNING at $(Get-Date -Format HH:mm:ss)"; exit 1 }
"watching $($script.ProcessId -join ', ') for $For since $(Get-Date -Format HH:mm:ss)"
while ($true) {
    if (Select-String -LiteralPath $status -Pattern "  $For" -Quiet -ErrorAction SilentlyContinue) { break }
    if (-not (Get-Process -Id $script.ProcessId -ErrorAction SilentlyContinue)) { "THE START SCRIPT IS GONE at $(Get-Date -Format HH:mm:ss)"; break }
    Start-Sleep -Seconds 3
}
"$(Get-Date -Format HH:mm:ss)"; Get-Content -LiteralPath $status -ErrorAction SilentlyContinue
