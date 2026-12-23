# Workplace (früher Briefing Cockpit) entfernen. Deine Daten (Einstellungen, News, Sicherungen) bleiben, wenn du nicht ausdrücklich zustimmst.
$Prog = Join-Path $env:LOCALAPPDATA "Programs\Workplace"
$Data = Join-Path $env:LOCALAPPDATA "Workplace"
if (-not (Test-Path $Data) -and (Test-Path (Join-Path $env:LOCALAPPDATA "Briefing Cockpit"))) { $Data = Join-Path $env:LOCALAPPDATA "Briefing Cockpit" }
Get-CimInstance Win32_Process -Filter "Name like 'python%'" | Where-Object { $_.CommandLine -match '(Briefing Cockpit|Workplace)\\app\.py' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
Get-Process -Name Workplace -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq "$Prog\Workplace.exe" } | Stop-Process -Force -ErrorAction SilentlyContinue
Start-Sleep -Seconds 1
foreach ($l in (Join-Path ([Environment]::GetFolderPath("Programs")) "Workplace.lnk"), (Join-Path ([Environment]::GetFolderPath("Desktop")) "Workplace.lnk"), (Join-Path ([Environment]::GetFolderPath("Startup")) "Workplace.lnk"), (Join-Path ([Environment]::GetFolderPath("Programs")) "Briefing Cockpit.lnk"), (Join-Path ([Environment]::GetFolderPath("Desktop")) "Briefing Cockpit.lnk"), (Join-Path ([Environment]::GetFolderPath("Startup")) "Briefing Cockpit.lnk")) { Remove-Item $l -ErrorAction SilentlyContinue }
Remove-Item -Recurse -Force $Prog -ErrorAction SilentlyContinue
Write-Host "Programm entfernt."
Write-Host "Auch deine Daten in $Data löschen (Einstellungen, Kalender-Link, News, Sicherungen)? (J/N)"
if ((Read-Host) -match '^[jJyY]') { Remove-Item -Recurse -Force $Data; Write-Host "Daten gelöscht." } else { Write-Host "Daten bleiben erhalten." }
