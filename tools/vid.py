#!/usr/bin/env python3
"""vid.py - "vibe-edit" toolkit: the edit is a JSON file, this renders it with ffmpeg.

Commands (run from anywhere; PROJECT is a folder under projects/):
  new PROJECT                    create project skeleton (media/, edit.json, renders/)
  ingest PROJECT [--model base] [--no-transcribe]
                                 probe every file in media/, make contact sheets and
                                 Buzz transcripts in media/_ai/, write media/_ai/index.md
  render PROJECT [--final]       render edit.json -> renders/preview.mp4 (half-res, fast)
                                 or renders/final_<time>.mp4 (full quality)
  check VIDEO [--n 12] [--at T T ...]
                                 contact sheet of a render (or single frames at times)
"""
import argparse, json, math, os, re, shutil, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROJECTS = ROOT / "projects"
BUZZ = next((str(p) for p in (Path(r"C:\Program Files (x86)\Buzz\Buzz.exe"), Path(r"C:\Program Files\Buzz\Buzz.exe"),
                               Path(os.environ.get("LOCALAPPDATA", "")) / "Programs/Buzz/Buzz.exe") if p.exists()),
            r"C:\Program Files (x86)\Buzz\Buzz.exe")
FONT = r"C:\Windows\Fonts\arialbd.ttf"
IMG = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".heic"}
VID = {".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v", ".3gp"}
AUD = {".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg", ".opus"}


def find_exe(name):
    p = shutil.which(name)
    if p:
        return p
    pk = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft/WinGet/Packages"
    for f in pk.glob(f"Gyan.FFmpeg*/*/bin/{name}.exe"):
        return str(f)
    sys.exit(f"{name} not found")


FFMPEG, FFPROBE = find_exe("ffmpeg"), find_exe("ffprobe")


def run(cmd, cwd=None):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        sys.exit(f"command failed ({r.returncode}):\n{' '.join(map(str, cmd))}\n{r.stderr[-3000:]}")
    return r.stdout


def probe(path):
    out = run([FFPROBE, "-v", "error", "-show_entries",
               "format=duration:stream=codec_type,width,height,r_frame_rate:stream_side_data=rotation",
               "-of", "json", str(path)])
    j = json.loads(out or "{}")
    info = {"duration": float(j.get("format", {}).get("duration") or 0), "has_audio": False, "has_video": False}
    for s in j.get("streams", []):
        if s.get("codec_type") == "audio":
            info["has_audio"] = True
        if s.get("codec_type") == "video" and not info["has_video"]:
            info["has_video"] = True
            w, h = s.get("width"), s.get("height")
            rot = 0
            for sd in s.get("side_data_list", []) or []:
                rot = int(sd.get("rotation", 0) or 0)
            if abs(rot) == 90:
                w, h = h, w
            info["width"], info["height"] = w, h
            try:
                a, b = s.get("r_frame_rate", "0/1").split("/")
                info["fps"] = round(float(a) / float(b), 2)
            except Exception:
                pass
    return info


def kind(p):
    e = p.suffix.lower()
    return "image" if e in IMG else "video" if e in VID else "audio" if e in AUD else None


def hms(t):
    t = max(0.0, t)
    return f"{int(t // 60)}:{t % 60:05.2f}"


# ---------------------------------------------------------------- SRT helpers
TS = re.compile(r"(\d+):(\d+):(\d+)[,.](\d+)")


def srt_read(path):
    blocks = re.split(r"\n\s*\n", Path(path).read_text(encoding="utf-8-sig").strip())
    subs = []
    for b in blocks:
        lines = b.strip().splitlines()
        for i, ln in enumerate(lines):
            if "-->" in ln:
                a, z = [TS.search(x) for x in ln.split("-->")]
                f = lambda m: int(m[1]) * 3600 + int(m[2]) * 60 + int(m[3]) + int(m[4]) / 1000
                subs.append((f(a), f(z), "\n".join(lines[i + 1:])))
                break
    return subs


def srt_write(path, subs):
    def f(t):
        t = max(0.0, t)
        ms = round(t * 1000)
        return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"
    Path(path).write_text("\n\n".join(f"{i}\n{f(a)} --> {f(z)}\n{t}" for i, (a, z, t) in enumerate(subs, 1)) + "\n",
                          encoding="utf-8")


# ---------------------------------------------------------------- new
def cmd_new(a):
    p = PROJECTS / a.project
    (p / "media").mkdir(parents=True, exist_ok=True)
    (p / "renders").mkdir(exist_ok=True)
    spec = p / "edit.json"
    if not spec.exists():
        spec.write_text(json.dumps({
            "format": {"width": 1080, "height": 1920, "fps": 30},
            "video": [], "audio": [], "text": [], "captions": None, "notes": "",
        }, indent=2), encoding="utf-8")
    print(f"project: {p}\nput footage/voiceovers/music in: {p / 'media'}")


# ---------------------------------------------------------------- ingest
def transcribe(f, outdir, model, lang):
    start = time.time() - 1
    cmd = [BUZZ, "add", "--hide-gui", "-m", "whisper", "-s", model] + (["-l", lang] if lang else []) \
        + ["--srt", "-d", str(outdir), str(f)]
    subprocess.run(cmd, timeout=3600)
    new = sorted((x for x in outdir.glob("*transcribed on*.srt") if x.stat().st_mtime >= start),
                 key=lambda x: x.stat().st_mtime)
    if not new:
        return None
    dest = outdir / f"{f.stem}.srt"
    new[-1].replace(dest)
    return dest


def cmd_ingest(a):
    p = PROJECTS / a.project
    media, ai = p / "media", p / "media" / "_ai"
    ai.mkdir(parents=True, exist_ok=True)
    rows = []
    for f in sorted(media.iterdir()):
        k = kind(f) if f.is_file() else None
        if not k:
            continue
        info = probe(f)
        rel = f.relative_to(p).as_posix()
        row = [f"## {rel}", f"- type: {k}"]
        if k != "image":
            row.append(f"- duration: {info['duration']:.2f}s")
        if info.get("width"):
            row.append(f"- size: {info['width']}x{info['height']}" + (f" @ {info['fps']}fps" if k == "video" else ""))
        if k == "video":
            row.append(f"- has audio: {info['has_audio']}")
            sheet = ai / f"{f.stem}_sheet.jpg"
            n = 20
            iv = max(info["duration"] / n, 0.5)
            if not sheet.exists() or sheet.stat().st_mtime < f.stat().st_mtime:
                cols, rws = 5, math.ceil(min(n, info["duration"] / iv + 1) / 5)
                run([FFMPEG, "-v", "error", "-y", "-i", str(f), "-vf",
                     f"fps=1/{iv:.3f},scale=320:-2,drawtext=fontfile='{FONT.replace(chr(92), '/').replace(':', chr(92) + ':')}'"
                     f":text='%{{pts\\:hms}}':x=6:y=6:fontsize=22:fontcolor=white:box=1:boxcolor=black@0.6,"
                     f"tile={cols}x{max(rws, 1)}", "-frames:v", "1", "-q:v", "3", str(sheet)])
            row.append(f"- contact sheet (one frame every {iv:.1f}s): {sheet.relative_to(p).as_posix()}")
        if k == "image":
            row.append(f"- view: {rel}")
        if k in ("video", "audio") and info["has_audio"] and not a.no_transcribe:
            srt = ai / f"{f.stem}.srt"
            if not srt.exists() or srt.stat().st_mtime < f.stat().st_mtime:
                print(f"transcribing {f.name} ...", flush=True)
                srt = transcribe(f, ai, a.model, a.lang)
            if srt and srt.exists():
                subs = srt_read(srt)
                row.append(f"- transcript ({srt.relative_to(p).as_posix()}):")
                row += [f"    [{hms(s)}-{hms(e)}] {t.replace(chr(10), ' ')}" for s, e, t in subs] or ["    (no speech)"]
        rows.append("\n".join(row))
        print(f"ok  {rel}")
    (ai / "index.md").write_text("# Media index\n\n" + "\n\n".join(rows) + "\n", encoding="utf-8")
    print(f"index: {ai / 'index.md'}")


# ---------------------------------------------------------------- render
def esc_path(s):
    return s.replace("\\", "/").replace(":", "\\:").replace("'", "\\'")


def atempo(speed):
    parts = []
    while speed > 2.0:
        parts.append("atempo=2.0"); speed /= 2.0
    while speed < 0.5:
        parts.append("atempo=0.5"); speed /= 0.5
    parts.append(f"atempo={speed:.4f}")
    return ",".join(parts)


def cmd_render(a):
    p = PROJECTS / a.project
    spec = json.loads((p / "edit.json").read_text(encoding="utf-8"))
    fmt = spec.get("format", {})
    W, H, FPS = fmt.get("width", 1080), fmt.get("height", 1920), fmt.get("fps", 30)
    tmp = p / "renders" / "_tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    inputs, fc, audio_labels, timeline = [], [], [], []
    clips = spec.get("video") or []
    if not clips:
        sys.exit("edit.json has no video clips")

    def add_input(args):
        inputs.extend(args)
        return sum(1 for x in inputs if x == "-i") - 1

    # ---- video clips
    cur, curdur = None, 0.0
    for i, c in enumerate(clips):
        src = p / c["src"]
        k = kind(src)
        fit = c.get("fit", fmt.get("fit", "fill"))
        fitf = (f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}" if fit == "fill"
                else f"scale={W}:{H}:force_original_aspect_ratio=decrease,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:color=black")
        extra = ("," + c["filter"]) if c.get("filter") else ""
        speed = float(c.get("speed", 1))
        if k == "image":
            dur = float(c.get("duration", 3))
            n = add_input(["-loop", "1", "-framerate", str(FPS), "-t", f"{dur:.3f}", "-i", str(src)])
            zoom = ""
            if c.get("kenburns"):
                frames = int(dur * FPS)
                zoom = (f",scale={W * 2}:{H * 2},zoompan=z='min(zoom+{0.15 / max(frames, 1):.5f},1.15)'"
                        f":x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s={W}x{H}:fps={FPS}")
            fc.append(f"[{n}:v]{fitf}{zoom}{extra},setsar=1,fps={FPS},format=yuv420p,trim=duration={dur:.3f},"
                      f"setpts=PTS-STARTPTS,settb=AVTB[v{i}]")
            info = {"has_audio": False}
            inn = 0.0
        else:
            info = probe(src)
            inn = float(c.get("in", 0))
            out = float(c.get("out", info["duration"]))
            dur = (out - inn) / speed
            n = add_input(["-i", str(src)])
            fc.append(f"[{n}:v]trim=start={inn:.3f}:end={out:.3f},setpts=(PTS-STARTPTS)/{speed},{fitf}{extra},"
                      f"setsar=1,fps={FPS},format=yuv420p,settb=AVTB[v{i}]")
        label = f"v{i}"
        for fx, kw in (("fade_in", "in"), ("fade_out", "out")):  # fade from/to black
            if c.get(fx):
                d = float(c[fx])
                st = 0 if kw == "in" else max(dur - d, 0)
                fc.append(f"[{label}]fade=t={kw}:st={st:.3f}:d={d:.3f}[v{i}{kw}]")
                label = f"v{i}{kw}"
        # transition into this clip
        tr = c.get("transition") if i > 0 else None
        td = float(c.get("transition_duration", 0.5)) if tr else 0.0
        td = min(td, dur * 0.9, curdur * 0.9) if tr else 0.0
        if i == 0:
            start, cur, curdur = 0.0, label, dur
        elif td > 0:
            start = curdur - td
            fc.append(f"[{cur}][{label}]xfade=transition={tr}:duration={td:.3f}:offset={start:.3f}[x{i}]")
            cur, curdur = f"x{i}", start + dur
        else:
            start = curdur
            fc.append(f"[{cur}][{label}]concat=n=2:v=1:a=0[x{i}]")
            cur, curdur = f"x{i}", curdur + dur
        timeline.append({"clip": i, "src": c["src"], "start": round(start, 2), "end": round(start + dur, 2)})
        vol = float(c.get("volume", 1))
        if info["has_audio"] and vol > 0:
            ms = int(start * 1000)
            fc.append(f"[{n}:a]atrim=start={inn:.3f}:end={inn + dur * speed:.3f},asetpts=PTS-STARTPTS,{atempo(speed)},"
                      f"volume={vol},aresample=48000,adelay={ms}:all=1[ca{i}]")
            audio_labels.append(f"ca{i}")
    total = curdur

    # ---- extra audio tracks (voiceover, music, sfx)
    for j, t in enumerate(spec.get("audio") or []):
        src = p / t["src"]
        n = add_input((["-stream_loop", "-1"] if t.get("loop") else []) + ["-i", str(src)])
        start = float(t.get("start", 0))
        inn = float(t.get("in", 0))
        out = t.get("out")
        length = (float(out) - inn) if out is not None else max(total - start, 0.01)
        if not t.get("loop") and out is None:
            length = min(length, probe(src)["duration"] - inn)
        chain = [f"atrim=start={inn:.3f}:end={inn + length:.3f}", "asetpts=PTS-STARTPTS"]
        if t.get("fade_in"):
            chain.append(f"afade=t=in:st=0:d={t['fade_in']}")
        if t.get("fade_out"):
            chain.append(f"afade=t=out:st={max(length - float(t['fade_out']), 0):.3f}:d={t['fade_out']}")
        chain += [f"volume={t.get('volume', 1)}", "aresample=48000", f"adelay={int(start * 1000)}:all=1"]
        lab = f"ta{j}"
        fc.append(f"[{n}:a]{','.join(chain)}[{lab}]")
        audio_labels.append(lab)
        timeline.append({"audio": j, "src": t["src"], "start": round(start, 2), "end": round(start + length, 2)})

    # ---- text overlays
    vcur = cur
    fontrel = "renders/_tmp/font.ttf"
    if not (tmp / "font.ttf").exists():
        shutil.copy(FONT, tmp / "font.ttf")
    scale = 1.0
    for j, t in enumerate(spec.get("text") or []):
        (tmp / f"text{j}.txt").write_text(t["text"], encoding="utf-8")
        size = int(t.get("size", 80))
        pos = t.get("pos", "center")
        y = {"top": f"h*0.12", "center": "(h-text_h)/2", "bottom": "h*0.78-text_h"}.get(pos, pos)
        box = ":box=1:boxcolor=black@0.5:boxborderw=24" if t.get("box") else ""
        s, e = float(t.get("start", 0)), float(t.get("end", total))
        fc.append(f"[{vcur}]drawtext=fontfile={fontrel}:textfile=renders/_tmp/text{j}.txt:fontsize={size}"
                  f":fontcolor={t.get('color', 'white')}:borderw={t.get('outline', 5)}:bordercolor=black"
                  f":line_spacing=12:x=(w-text_w)/2:y={y}{box}:enable='between(t,{s:.3f},{e:.3f})'[tx{j}]")
        vcur = f"tx{j}"

    # ---- burned captions
    cap = spec.get("captions")
    if cap:
        subs = srt_read(p / cap["srt"])
        off = float(cap.get("offset", 0))
        srt_write(tmp / "captions.srt", [(s + off, e + off, t) for s, e, t in subs])
        style = (f"FontName=Arial,FontSize={cap.get('size', 12)},Bold=1,PrimaryColour=&H00FFFFFF,"
                 f"OutlineColour=&H00000000,BorderStyle=1,Outline=2,Shadow=0,Alignment=2,MarginV={cap.get('margin', 70)}")
        fc.append(f"[{vcur}]subtitles=filename=renders/_tmp/captions.srt:force_style='{style}'[cap]")
        vcur = "cap"

    if not a.final:
        fc.append(f"[{vcur}]scale={W // 2 // 2 * 2}:{H // 2 // 2 * 2}[vout]")
    else:
        fc.append(f"[{vcur}]null[vout]")

    if audio_labels:
        fc.append("".join(f"[{l}]" for l in audio_labels) +
                  f"amix=inputs={len(audio_labels)}:normalize=0:duration=longest,apad,atrim=end={total:.3f},"
                  f"alimiter=limit=0.95[aout]")
    else:
        fc.append(f"anullsrc=r=48000:cl=stereo,atrim=end={total:.3f}[aout]")

    script = tmp / "graph.txt"
    script.write_text(";\n".join(fc), encoding="utf-8")
    name = "preview.mp4" if not a.final else f"final_{time.strftime('%Y%m%d_%H%M%S')}.mp4"
    out = p / "renders" / name
    enc = (["-c:v", "libx264", "-preset", "veryfast", "-crf", "28", "-c:a", "aac", "-b:a", "128k"] if not a.final
           else ["-c:v", "libx264", "-preset", "medium", "-crf", "18", "-c:a", "aac", "-b:a", "192k"])
    t0 = time.time()
    run([FFMPEG, "-v", "error", "-y", *inputs, "-/filter_complex", script.relative_to(p).as_posix(),
         "-map", "[vout]", "-map", "[aout]", "-t", f"{total:.3f}", *enc, "-pix_fmt", "yuv420p", "-ac", "2", "-movflags", "+faststart", str(out)], cwd=p)
    (p / "renders" / "timeline.json").write_text(json.dumps({"total": round(total, 2), "items": timeline}, indent=1))
    print(f"rendered {out} ({total:.1f}s video, took {time.time() - t0:.0f}s)")
    for it in timeline:
        print(f"  {hms(it['start'])}-{hms(it['end'])}  {it['src']}")


# ---------------------------------------------------------------- check
def cmd_check(a):
    v = Path(a.video).resolve()
    info = probe(v)
    out = v.with_name(v.stem + "_check.jpg")
    fontarg = esc_path(FONT)
    if a.at:
        outs = []
        for t in a.at:
            o = v.with_name(f"{v.stem}_at{t:.1f}.jpg")
            run([FFMPEG, "-v", "error", "-y", "-ss", str(t), "-i", str(v), "-frames:v", "1", "-q:v", "3", str(o)])
            outs.append(str(o))
        print("\n".join(outs))
        return
    iv = max(info["duration"] / a.n, 0.25)
    rows = math.ceil(a.n / 4)
    run([FFMPEG, "-v", "error", "-y", "-i", str(v), "-vf",
         f"fps=1/{iv:.3f},scale=270:-2,drawtext=fontfile='{fontarg}':text='%{{pts\\:hms}}':x=4:y=4:fontsize=18"
         f":fontcolor=white:box=1:boxcolor=black@0.6,tile=4x{rows}", "-frames:v", "1", "-q:v", "3", str(out)])
    print(f"{out}  (duration {info['duration']:.2f}s, a frame every {iv:.2f}s)")


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("new"); s.add_argument("project"); s.set_defaults(fn=cmd_new)
    s = sp.add_parser("ingest"); s.add_argument("project"); s.add_argument("--model", default="base")
    s.add_argument("--lang", default="en"); s.add_argument("--no-transcribe", action="store_true")
    s.set_defaults(fn=cmd_ingest)
    s = sp.add_parser("render"); s.add_argument("project"); s.add_argument("--final", action="store_true")
    s.set_defaults(fn=cmd_render)
    s = sp.add_parser("check"); s.add_argument("video"); s.add_argument("--n", type=int, default=12)
    s.add_argument("--at", type=float, nargs="*"); s.set_defaults(fn=cmd_check)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
