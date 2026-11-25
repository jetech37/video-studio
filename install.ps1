# Video Studio installer for a family PC.
# Right-click this file > "Run with PowerShell". Safe to run again (it updates instead).
# Installs: Git, uv (Python), ffmpeg, Buzz (speech-to-text), Claude Code.
# Then downloads the Video Studio from GitHub and puts a "Video Studio" icon on the desktop.
$ErrorActionPreference = "Continue"
# Keep a log on the Desktop and never let the window vanish on an error.
try { Start-Transcript -Path (Join-Path ([Environment]::GetFolderPath("Desktop")) "video-studio-install-log.txt") -Force | Out-Null } catch {}
trap {
  Write-Host "`nSomething went wrong:`n$_" -ForegroundColor Red
  Write-Host "A log was saved on the Desktop: video-studio-install-log.txt (send it to Jet)."
  try { Stop-Transcript | Out-Null } catch {}
  Read-Host "Press Enter to close"; exit 1
}
Write-Host "Video Studio installer starting... (PowerShell $($PSVersionTable.PSVersion))" -ForegroundColor Cyan
$repo = "https://github.com/jetech37/video-studio.git"
$dest = Join-Path ([Environment]::GetFolderPath("MyVideos")) "video-studio"
function Say($m, $c = "Cyan") { Write-Host "`n$m" -ForegroundColor $c }

$winget = (Get-Command winget -ErrorAction SilentlyContinue).Source
if (-not $winget) { $winget = "$env:LOCALAPPDATA\Microsoft\WindowsApps\winget.exe" }
if (-not (Test-Path $winget)) {
  Say "winget (App Installer) is missing. Install 'App Installer' from the Microsoft Store, then run this again." Red
  Read-Host "Press Enter to close"; exit 1
}

Say "Step 1 of 4: installing programs (this can take a few minutes; click Yes if Windows asks)..."
function Test-Have($cmd, [string[]]$paths) {
  if ($cmd -and (Get-Command $cmd -ErrorAction SilentlyContinue)) { return $true }
  foreach ($p in $paths) { if (Test-Path $p) { return $true } }
  return $false
}
$apps = @(
  @{ id = "Git.Git"; name = "Git"; have = (Test-Have git @("C:\Program Files\Git\cmd\git.exe")) },
  @{ id = "astral-sh.uv"; name = "uv (Python)"; have = (Test-Have uv @("$env:USERPROFILE\.local\bin\uv.exe", "$env:LOCALAPPDATA\Microsoft\WinGet\Links\uv.exe")) },
  @{ id = "Gyan.FFmpeg"; name = "ffmpeg"; have = (Test-Have ffmpeg @("$env:LOCALAPPDATA\Microsoft\WinGet\Links\ffmpeg.exe")) -or
       [bool](Get-ChildItem "$env:LOCALAPPDATA\Microsoft\WinGet\Packages" -Filter "Gyan.FFmpeg*" -ErrorAction SilentlyContinue) },
  @{ id = "ChidiWilliams.Buzz"; name = "Buzz (big download, can take a while)"; have = (Test-Have $null @("C:\Program Files (x86)\Buzz\Buzz.exe", "C:\Program Files\Buzz\Buzz.exe", "$env:LOCALAPPDATA\Programs\Buzz\Buzz.exe")) },
  @{ id = "Anthropic.ClaudeCode"; name = "Claude Code"; have = (Test-Have claude @("$env:USERPROFILE\.local\bin\claude.exe", "$env:LOCALAPPDATA\Microsoft\WinGet\Links\claude.exe")) }
)
foreach ($a in $apps) {
  if ($a.have) { Write-Host "  - $($a.name): already installed"; continue }
  Write-Host "  - $($a.name): installing..."
  & $winget install --id $a.id -e --silent --accept-source-agreements --accept-package-agreements --disable-interactivity
  if ($LASTEXITCODE -ne 0) { Write-Host "    (winget exit code $LASTEXITCODE; continuing)" -ForegroundColor Yellow }
}
# pick up the new PATH entries in this window
$env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [Environment]::GetEnvironmentVariable("Path", "User")
$git = @((Get-Command git -ErrorAction SilentlyContinue).Source, "C:\Program Files\Git\cmd\git.exe") |
  Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1
if (-not $git) { Say "Git didn't install. Restart the PC and run this again." Red; Read-Host "Press Enter"; exit 1 }

Say "Step 2 of 4: downloading the Video Studio (a GitHub sign-in window may appear: sign in with Jet's GitHub)..."
if (Test-Path "$dest\.git") { & $git -C $dest pull --ff-only }
else { & $git clone $repo $dest }
if (-not (Test-Path "$dest\web\server.py")) { Say "Download failed. Check the internet / GitHub sign-in and run again." Red; Read-Host "Press Enter"; exit 1 }

Say "Step 3 of 4: desktop icons..."
$ps = "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe"
$w = New-Object -ComObject WScript.Shell
$desk = [Environment]::GetFolderPath("Desktop")
$l = $w.CreateShortcut("$desk\Video Studio.lnk")
$l.TargetPath = $ps
$l.Arguments = "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$dest\web\studio.ps1`" local"
$l.WorkingDirectory = $dest
$l.IconLocation = "$env:SystemRoot\System32\shell32.dll,115"
$l.Save()
$l = $w.CreateShortcut("$desk\Update Video Studio.lnk")
$l.TargetPath = $ps
$l.Arguments = "-NoProfile -ExecutionPolicy Bypass -File `"$PSCommandPath`""
if (Test-Path "$dest\install.ps1") { $l.Arguments = "-NoProfile -ExecutionPolicy Bypass -File `"$dest\install.ps1`"" }
$l.IconLocation = "$env:SystemRoot\System32\shell32.dll,238"
$l.Save()

Say "Step 4 of 4: Claude sign-in"
$claude = @((Get-Command claude -ErrorAction SilentlyContinue).Source, "$env:LOCALAPPDATA\Microsoft\WinGet\Links\claude.exe",
            "$env:USERPROFILE\.local\bin\claude.exe") | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1
$ok = $false
if ($claude) {
  Push-Location $dest
  $out = "Reply with just: ok" | & $claude -p 2>&1 | Out-String
  Pop-Location
  $ok = $out -match "ok" -and $out -notmatch "auth|login|log in"
}
if ($ok) { Say "Claude is already signed in." Green }
else {
  Say "A Claude window will open. Type /login, press Enter, and sign in in the browser with YOUR Claude account.`nWhen it says you're logged in, type /exit and close that window." Yellow
  Read-Host "Press Enter to open it"
  Start-Process $ps -WorkingDirectory $dest -ArgumentList "-NoExit", "-Command", "& '$claude'"
}

Say "All done! Double-click 'Video Studio' on the desktop to start." Green
Read-Host "Press Enter to close"
