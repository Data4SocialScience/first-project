param([double]$gb=6.5)
$calm=0
while($calm -lt 3){ $o=Get-CimInstance Win32_OperatingSystem
 $t=@(Get-CimInstance Win32_Process | ? {$_.CommandLine -match 'pytest' -and $_.Name -match 'python'}).Count
 if(($o.FreeVirtualMemory/1MB) -ge $gb -and $t -eq 0){$calm++}else{$calm=0}; Start-Sleep 20 }
"room at $(Get-Date -f HH:mm), commit free {0:n1}" -f ($o.FreeVirtualMemory/1MB)
