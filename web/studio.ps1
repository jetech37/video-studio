# Video Studio control. Used by desktop shortcuts and the login item.
#   studio.ps1 on        - turn the studio on (starts the server if needed)
#   studio.ps1 off       - turn it off (doorbell keeps running so Kim can ask)
#   studio.ps1 doorbell  - start the server in "off" mode if it isn't running (login item)
param([ValidateSet("on", "off", "doorbell")][string]$Action = "on")
$root = Split-Path $PSScriptRoot
$url = "http://127.0.0.1:8765"
$uv = "$env:USERPROFILE\.local\bin\uv.exe"
Add-Type -AssemblyName System.Windows.Forms

function Test-Up { try { Invoke-RestMethod "$url/api/me" -TimeoutSec 2 | Out-Null; $true } catch { $false } }
function Start-Server([string[]]$extra) {
  Start-Process $uv -WorkingDirectory $root -WindowStyle Hidden `
    -ArgumentList (@("run", "--no-project", "python", "web/server.py") + $extra)
  for ($i = 0; $i -lt 30 -and -not (Test-Up); $i++) { Start-Sleep -Milliseconds 500 }
}

switch ($Action) {
  "doorbell" { if (-not (Test-Up)) { Start-Server @() } }
  "on" {
    if (Test-Up) { Invoke-RestMethod "$url/api/power" -Method Post -Body '{"on":true}' | Out-Null }
    else { Start-Server @("--on") }
    $ip = (Get-NetIPAddress -AddressFamily IPv4 -InterfaceAlias "Wi-Fi*","Ethernet*" -ErrorAction SilentlyContinue |
           Where-Object { $_.IPAddress -notlike "169.*" } | Select-Object -First 1).IPAddress
    [System.Windows.Forms.MessageBox]::Show("Video Studio is ON.`n`nKim can open:`nhttp://$($env:COMPUTERNAME):8765`n(or http://${ip}:8765)", "Video Studio") | Out-Null
  }
  "off" {
    if (Test-Up) { Invoke-RestMethod "$url/api/power" -Method Post -Body '{"on":false}' | Out-Null }
    [System.Windows.Forms.MessageBox]::Show("Video Studio is OFF.`nKim can still ask you to turn it on from her computer.", "Video Studio") | Out-Null
  }
}
