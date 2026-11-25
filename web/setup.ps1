# Video Studio one-time setup. Right-click > "Run with PowerShell" (asks for admin for the firewall).
if (-not ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole("Administrators")) {
  Start-Process powershell -Verb RunAs -ArgumentList "-NoProfile -ExecutionPolicy Bypass -File `"$PSCommandPath`""; exit
}
$studio = Join-Path $PSScriptRoot "studio.ps1"
$ps = "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe"
$w = New-Object -ComObject WScript.Shell

function New-Link($path, $action, $icon) {
  $l = $w.CreateShortcut($path)
  $l.TargetPath = $ps
  $l.Arguments = "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$studio`" $action"
  $l.WorkingDirectory = $PSScriptRoot
  if ($icon) { $l.IconLocation = $icon }
  $l.Save()
}

# 1. Firewall: port 8765, home network (same subnet) only
Get-NetFirewallRule -DisplayName "Video Studio*" -ErrorAction SilentlyContinue | Remove-NetFirewallRule
New-NetFirewallRule -DisplayName "Video Studio (port 8765, home network only)" -Direction Inbound -Protocol TCP `
  -LocalPort 8765 -RemoteAddress LocalSubnet -Profile Any -Action Allow | Out-Null
Write-Host "1. Firewall: port 8765 open to your home network only." -ForegroundColor Green
$blocks = Get-NetFirewallApplicationFilter | Where-Object { $_.Program -like "*python*" } | Get-NetFirewallRule |
  Where-Object { $_.Action -eq "Block" -and $_.Direction -eq "Inbound" }
if ($blocks) {
  Write-Host "   Found inbound BLOCK rules for Python that would stop Kim connecting:" -ForegroundColor Yellow
  $blocks | ForEach-Object { Write-Host "     $($_.DisplayName) [$($_.Profile)]" }
  if ((Read-Host "   Remove them? (y/n)") -eq "y") { $blocks | Remove-NetFirewallRule; Write-Host "   Removed." }
}

# 2. Desktop shortcuts
$desk = [Environment]::GetFolderPath("Desktop")
New-Link "$desk\Video Studio - Turn ON.lnk" "on" "$env:SystemRoot\System32\shell32.dll,137"
New-Link "$desk\Video Studio - Turn OFF.lnk" "off" "$env:SystemRoot\System32\shell32.dll,131"
Write-Host "2. Desktop shortcuts: 'Video Studio - Turn ON' / 'Turn OFF'." -ForegroundColor Green

# 3. Doorbell at login (optional)
Write-Host "`n3. Doorbell: a tiny background listener that starts when you log in, with the studio OFF."
Write-Host "   When Kim clicks 'Ask Jet to turn it on', you get a Yes/No popup. Without it, Kim's page"
Write-Host "   won't load at all until you click 'Turn ON'."
$startup = Join-Path ([Environment]::GetFolderPath("Startup")) "Video Studio doorbell.lnk"
if ((Read-Host "   Start the doorbell at login? (y/n)") -eq "y") {
  New-Link $startup "doorbell" $null
  Start-Process $ps -ArgumentList "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$studio`" doorbell"
  Write-Host "   Doorbell enabled (and started now)." -ForegroundColor Green
} else {
  Remove-Item $startup -ErrorAction SilentlyContinue
  Write-Host "   Skipped."
}
Read-Host "`nAll set. Press Enter to close"
