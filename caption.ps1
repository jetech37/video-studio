# InShot-style auto-captions: Buzz (Whisper) -> SRT -> burned into video with ffmpeg.
# Usage: .\caption.ps1 input.mp4 [-Model base|small|medium|large-v3-turbo] [-Lang en] [-SrtOnly]
# Output: input.srt (editable) + input_captioned.mp4
param(
  [Parameter(Mandatory)][string]$Video,
  [string]$Model = "base",
  [string]$Lang = "en",
  [int]$FontSize = 16,
  [switch]$SrtOnly,
  [switch]$UseExistingSrt
)
$ErrorActionPreference = "Stop"
$buzz = "C:\Program Files (x86)\Buzz\Buzz.exe"
$ffmpeg = (Get-ChildItem "$env:LOCALAPPDATA\Microsoft\WinGet\Packages" -Recurse -Filter ffmpeg.exe | Select-Object -First 1).FullName
$in = (Resolve-Path $Video).Path
$dir = Split-Path $in
$base = [IO.Path]::GetFileNameWithoutExtension($in)
$srt = Join-Path $dir "$base.srt"

if (-not $UseExistingSrt -or -not (Test-Path $srt)) {
  $before = Get-Date
  $p = Start-Process $buzz -PassThru -ArgumentList "add","--hide-gui","-m","whisper","-s",$Model,"-l",$Lang,"--srt","-d","`"$dir`"","`"$in`""
  if (-not $p.WaitForExit(1800000)) { $p.Kill(); throw "Buzz timed out" }
  # Buzz names output like "<name> (transcribed on ...).srt"; take newest and rename
  $new = Get-ChildItem $dir -Filter "*transcribed on*.srt" | Where-Object { $_.LastWriteTime -ge $before } | Sort-Object LastWriteTime -Descending | Select-Object -First 1
  if (-not $new) { throw "Buzz produced no SRT" }
  if ($new.FullName -ne $srt) { Move-Item $new.FullName $srt -Force }
}
Write-Host "Captions: $srt"
if ($SrtOnly) { return }

$out = Join-Path $dir "${base}_captioned.mp4"
# ffmpeg subtitles filter needs escaped path; run from the folder and use the bare name
$style = "FontName=Arial,FontSize=$FontSize,Bold=1,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,BorderStyle=1,Outline=2,Shadow=0,Alignment=2,MarginV=60"
Push-Location $dir
try {
  & $ffmpeg -hide_banner -loglevel error -y -i $in -vf "subtitles='$base.srt':force_style='$style'" -c:v libx264 -crf 20 -pix_fmt yuv420p -c:a copy $out
} finally { Pop-Location }
Write-Host "Video: $out"

