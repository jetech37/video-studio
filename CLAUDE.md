# Vibe video editing

The user edits videos by talking: they drop raw files (footage, photos, voiceovers, music)
into a project, then describe what they want. You are the editor. The edit is **code**:
`projects/<name>/edit.json`, rendered by `tools/vid.py` (ffmpeg). In a Claude Code session,
send renders/snapshots with SendUserFile (the user may be on their phone). Via the web page
(web/server.py) the page shows renders itself.

Run tools from this folder with: `uv run --no-project python tools/vid.py <cmd> ...`
This repo is shared between the family's PCs (git pull to update); each PC's `projects/`
folder is private to that PC and has its own git history.

## The loop
1. **New project**: `vid.py new <name>` â†’ tell the user to drop files in `projects/<name>/media/`.
2. **Ingest** (whenever new media arrives): `vid.py ingest <name>` â†’ read
   `media/_ai/index.md` (durations, transcripts with timestamps) and LOOK at each
   `*_sheet.jpg` contact sheet (timestamped frames) and photos before planning. You cannot
   hear audio â€” transcripts are your ears; ask the user about music mood/beats if it matters.
3. **Propose** a short plan (story order, length, vibe) unless the user already gave one. Keep it brief.
4. **Edit** `edit.json`, then `vid.py render <name>` (half-res preview, fast).
5. **Self-check before showing**: `vid.py check renders/preview.mp4` and look at the sheet
   (text readable? captions not covering faces? black frames? right clips?). Use
   `--at T1 T2` for close-ups. Fix obvious issues first.
6. **Show**: SendUserFile the preview.mp4 (+ the check sheet if useful) with a 1â€“3 line summary.
7. **Iterate** on feedback. Commit after each render the user reacts to:
   `git -C projects add -A; git -C projects commit -m "<project>: <change>"`
   so "go back to the version before" = restore edit.json from git.
8. **Final**: `vid.py render <name> --final` â†’ full-quality `renders/final_<time>.mp4`; send it.

Timeline times in feedback ("at 0:12") refer to the render; `renders/timeline.json` maps
render time â†’ which clip/audio is playing there.

## edit.json reference
```jsonc
{
  "format": {"width": 1080, "height": 1920, "fps": 30, "fit": "fill"},  // 1080x1920 Reels/TikTok, 1920x1080 YouTube, 1080x1080 square
  "video": [                       // played in order
    {"src": "media/IMG_1.mp4", "in": 2.5, "out": 7,   // seconds within the source
     "speed": 1.0,                 // 2 = twice as fast, 0.5 = slow-mo
     "volume": 1.0,                // clip's own sound; 0 = mute
     "fit": "fill",                // fill = crop to frame, fit = letterbox
     "transition": "fade",         // INTO this clip; xfade names: fade, dissolve, wipeleft, wiperight,
                                   // slideup, slideleft, circleopen, circleclose, radial, smoothleft, zoomin...
     "transition_duration": 0.5,
     "fade_in": 0.5, "fade_out": 0.5,          // from/to black
     "filter": "eq=saturation=1.3:brightness=0.03"  // any ffmpeg video filter (color, blur, hflip, ...)
    },
    {"src": "media/photo.jpg", "duration": 3, "kenburns": true}   // stills; slow zoom optional
  ],
  "audio": [                       // extra tracks, mixed over the clips' own sound
    {"src": "media/voiceover.m4a", "start": 0.5, "in": 0, "out": 12, "volume": 1.0},
    {"src": "media/song.mp3", "start": 0, "in": 30, "volume": 0.25, "loop": false,
     "fade_in": 1, "fade_out": 2}   // no "out" = runs to end of video
  ],
  "text": [                        // titles/labels; \n for new line
    {"text": "Littleton\nGetaway", "start": 0, "end": 2.5, "pos": "top|center|bottom",
     "size": 100, "color": "white", "outline": 5, "box": false}
  ],
  "captions": {"srt": "media/_ai/voiceover.srt", "offset": 0.5, "size": 12, "margin": 70},
  "notes": "decisions + the user's preferences for this video"
}
```
- Captions: `offset` = the voiceover's `start`. Whisper mishears names; fix typos in the .srt
  (it's plain text) before final. Burned captions use the SRT exactly.
- Video length = sum of clips minus transitions. Match it to the voiceover/music length.
- Cutting to the voiceover: use transcript timestamps to pick when each clip should change.
- Background music under speech: ~0.15â€“0.25 volume; louder (0.6+) when nobody talks.
- If a feature isn't supported, extend `tools/vid.py` (keep it general), re-test, commit to this repo and push so the other PC gets it.
- Shotcut (if installed) can open any render for hand-tweaks; `caption.ps1` is a standalone captioner.
