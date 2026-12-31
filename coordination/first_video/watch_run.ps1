# Waits for the very program, by its number, so it can never find itself.
$p = @(Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object { $_.CommandLine -match 'vp_once\.py' })
if ($p.Count -eq 0) { "NOT RUNNING at $(Get-Date -Format HH:mm:ss)"; exit 1 }
"watching $($p.ProcessId -join ', ') since $(Get-Date -Format HH:mm:ss)"
if ($args[0] -eq "look") { exit 0 }
Wait-Process -Id $p.ProcessId -ErrorAction SilentlyContinue
"ENDED at $(Get-Date -Format HH:mm:ss)"
