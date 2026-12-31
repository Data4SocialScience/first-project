param($until)
while(-not (Test-Path $until)){
 $all=Get-CimInstance Win32_Process; $o=Get-CimInstance Win32_OperatingSystem
 $mine=@{}; $all | ? {$_.CommandLine -match 'vp_render_|film\.py'} | % {$mine[$_.ProcessId]=1}
 1..3 | % { $all | ? {$mine[$_.ParentProcessId]} | % {$mine[$_.ProcessId]=1} }
 $s=$all | ? {$mine[$_.ProcessId]} | group Name | % {"$($_.Name) x$($_.Count) $([math]::Round(($_.Group|measure PageFileUsage -sum).Sum/1MB,1))GB"}
 "{0:HH:mm:ss} commit free {1:n1} ram free {2:n1} | {3}" -f (Get-Date),($o.FreeVirtualMemory/1MB),($o.FreePhysicalMemory/1MB),($s -join ', ')
 Start-Sleep 6 }
