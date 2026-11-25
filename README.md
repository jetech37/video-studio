# Vibe video editing with Claude

Like vibe-coding, but for video: you bring raw files, then talk until the video is right.

## How to use it
1. Open a Claude Code session in **`C:\Users\jchox\Videos\claude-edit`** (that folder's
   CLAUDE.md teaches Claude the whole workflow).
2. Say: *"New video: cabin weekend reel"*. Claude creates `projects/<name>/media/`.
3. Drop in everything raw: phone clips, photos, voiceover recordings, a song.
4. Say: *"Ingested? Make a 30s reel, voiceover on top, captions, chill music."*
   Claude watches (contact sheets), listens (Buzz transcripts), builds the edit, renders a
   fast preview, checks it, and sends it to you (works on your phone).
5. React like you would to a friend editing for you:
   - "cut the shaky part at 0:08"
   - "start with the deck view instead"
   - "music quieter, captions bigger, warmer colors"
   - "go back to the version before"
6. "Looks good, render final" → full-quality MP4 in `projects/<name>/renders/`.

## Installing on another PC (e.g. Kim's)
1. Copy `install.ps1` to that PC (USB stick, email, shared folder).
2. Right-click it, choose **Run with PowerShell**, and click Yes on any Windows prompts.
   - It installs Git, uv, ffmpeg, Buzz and Claude Code.
   - It downloads this repo (private: github.com/jetech37/video-studio) into `Videos\video-studio`.
     Sign in to GitHub when asked.
   - It adds desktop icons: **Video Studio** and **Update Video Studio**.
   - It finishes with the Claude sign-in. Use that person's own Claude account.
3. Double-click **Video Studio**. It runs entirely on that PC (localhost only, no PIN), and
   that PC's projects stay on it.

To ship an improvement: change it on any PC, commit and `git push`, then click
**Update Video Studio** on the other PC.

## What's under the hood
- `projects/<name>/edit.json` — the edit, as text (like source code). Versioned with git.
- `tools/vid.py` — new / ingest / render / check (ffmpeg).
- Buzz (Whisper) for transcripts and captions. `caption.ps1` captions a single clip on its own.
- Shotcut is installed for manual tweaks if you ever want them.

Supports: trimming, ordering, speed/slow-mo, transitions, fades, photos with slow zoom, color
filters, voiceover + music with volume and fades, titles, and burned-in captions.
Vertical (Reels/TikTok), horizontal (YouTube) or square.
