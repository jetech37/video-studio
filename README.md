# Video editing with Claude (Shotcut + ffmpeg)

Workspace: `C:\Users\jchox\Videos\claude-edit` — drop raw clips/music here (or tell Claude a path).

## Tools (installed 2026-11-24)
- **Shotcut** (GUI, InShot-like timeline): `C:\Users\jchox\AppData\Local\Programs\Shotcut\shotcut.exe`
- **melt** (Shotcut's renderer, CLI): `C:\Users\jchox\AppData\Local\Programs\Shotcut\melt.exe`
- **ffmpeg / ffprobe** (on PATH in new shells; winget package Gyan.FFmpeg 9.1)

## How it works
1. Tell Claude what you want, e.g. *"Make a 30s vertical reel from the clips in claude-edit: best 5 seconds of each, song.mp3 underneath, title 'Littleton Getaway' at the start, crossfades."*
2. Claude writes a Shotcut project (`.mlt`) and renders a preview MP4 with melt.
3. Open the `.mlt` in Shotcut to tweak anything by hand (File > Open). Save, and Claude can keep editing the same file.

Quick one-offs (trim, join, compress, resize to 9:16, burn captions, extract audio) Claude does straight with ffmpeg.

## Handy prompts
- "Trim clip.mp4 from 0:12 to 0:40"
- "Speed up the middle part 2x"
- "Make this fit Instagram Reels / TikTok (1080x1920)"
- "Add background music at 30% volume, fade out at the end"
- "Compress this under 50 MB"

## Auto-captions (uses your Buzz app)
`caption.ps1` runs Buzz's Whisper in the background, saves an editable `.srt`, then burns
bold white outlined captions (InShot style) into `<name>_captioned.mp4`.

```powershell
.\caption.ps1 myclip.mp4                      # base model, English
.\caption.ps1 myclip.mp4 -Model small         # more accurate, slower
.\caption.ps1 myclip.mp4 -SrtOnly             # just the captions file
.\caption.ps1 myclip.mp4 -UseExistingSrt      # re-burn after you fix typos in the .srt
```
Or just ask Claude: "add captions to myclip.mp4". Names/places can be misheard
(e.g. "Littleton" -> "Littleden"), so Claude can fix the .srt before burning.
