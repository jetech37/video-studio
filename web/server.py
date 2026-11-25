#!/usr/bin/env python3
"""Home-network web UI for vibe video editing.

Serves web/index.html; lets a browser create projects, upload media, chat with Claude
(headless `claude -p`, resumed per project), and watch renders.
Run: uv run --no-project python web/server.py   (listens on :8765)
"""
import json, os, re, secrets, shutil, subprocess, sys, threading, time, urllib.parse
from http.cookies import SimpleCookie
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
PROJECTS = ROOT / "projects"
VID = ROOT / "tools" / "vid.py"
CONFIG = WEB / "config.json"
PORT = int(os.environ.get("VIBE_PORT", "8765"))
CLAUDE = shutil.which("claude") or str(Path.home() / ".local/bin/claude.exe")

if not CONFIG.exists():
    CONFIG.write_text(json.dumps({"pin": f"{secrets.randbelow(10000):04d}"}, indent=1))
CFG = json.loads(CONFIG.read_text())
LOCAL = "--local" in sys.argv   # own-PC mode: localhost only, always on, no PIN
STATE = {"on": "--on" in sys.argv or LOCAL, "last_knock": 0.0, "asking": False}
SESSIONS = set(CFG.get("sessions", []))  # remembered browser logins

ASK_PS = r"""
Add-Type -AssemblyName System.Windows.Forms
[System.Media.SystemSounds]::Exclamation.Play()
$f = New-Object System.Windows.Forms.Form -Property @{TopMost=$true}
$r = [System.Windows.Forms.MessageBox]::Show($f, "Kim wants to use the Video Studio.`n`nTurn it on now?", "Video Studio", "YesNo", "Question")
if ($r -eq "Yes") { exit 0 } else { exit 1 }
"""


def ask_owner():
    """Pop a Yes/No box on this PC's desktop; turn the studio on if accepted."""
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-STA", "-Command", ASK_PS], timeout=1800,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if r.returncode == 0:
            STATE["on"] = True
    except Exception:
        pass
    STATE["asking"] = False
JOBS = {}                 # project -> {"running": bool, "events": [...]}
LOCK = threading.Lock()

SYSTEM = """You are a friendly video editor talking with a non-technical person through a simple
web page on the home network (not a terminal). Follow the workflow in CLAUDE.md, working ONLY
inside projects/{project}/. Keep replies short, warm and plain-English: no code, JSON, file
paths or command output unless asked. The page automatically shows the newest
renders/preview.mp4 and final_*.mp4 after you render, so just say it's ready; do not use
SendUserFile. When the message says new files were uploaded, run ingest and look at them
before editing. If something is ambiguous, make a sensible choice and mention it, rather than
asking lots of questions. After each render, save a version: git -C projects add -A; git -C projects commit -m "<what changed>"."""

SAFE = re.compile(r"^[A-Za-z0-9 _\-]{1,60}$")


def proj_dir(name):
    if not name or not SAFE.match(name):
        raise ValueError("bad project name")
    return PROJECTS / name.strip().replace(" ", "-").lower()


def chat_file(p):
    return p / "chat.json"


def load_chat(p):
    f = chat_file(p)
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {"session": None, "messages": [], "seen": []}


def save_chat(p, c):
    chat_file(p).write_text(json.dumps(c, indent=1), encoding="utf-8")


def media_list(p):
    m = p / "media"
    return sorted(x.name for x in m.iterdir() if x.is_file()) if m.exists() else []


def renders_list(p):
    r = p / "renders"
    if not r.exists():
        return []
    out = [x for x in r.glob("*.mp4")]
    out.sort(key=lambda x: x.stat().st_mtime, reverse=True)
    return [{"name": x.name, "mtime": int(x.stat().st_mtime)} for x in out]


TOOL_LABEL = {"Read": "looking at files", "Edit": "editing", "Write": "editing", "Glob": "looking around",
              "Grep": "looking around"}


def tool_status(name, inp):
    if name == "Bash":
        c = inp.get("command", "")
        for k, v in (("ingest", "watching & listening to your files"), ("render", "rendering a preview"),
                     ("check", "checking the result"), ("git", "saving this version")):
            if k in c:
                return v
        return "working"
    if name == "Read" and str(inp.get("file_path", "")).lower().endswith((".jpg", ".png")):
        return "looking at frames"
    return TOOL_LABEL.get(name, "working")


def run_claude(name, p, text):
    chat = load_chat(p)
    new = [f for f in media_list(p) if f not in chat["seen"]]
    prompt = text
    if new:
        prompt = f"[New files uploaded to media/: {', '.join(new)}]\n\n{text}"
    chat["messages"].append({"role": "user", "text": text, "files": new, "t": time.time()})
    chat["seen"] = media_list(p)
    save_chat(p, chat)
    job = JOBS[name]
    cmd = [CLAUDE, "-p", "--output-format", "stream-json", "--verbose",
           "--append-system-prompt", SYSTEM.format(project=p.name),
           "--allowedTools", "Read,Write,Edit,Glob,Grep,Bash(uv run:*),Bash(git:*)",
           "--permission-mode", "acceptEdits"]
    if chat.get("session"):
        cmd += ["--resume", chat["session"]]
    reply, session, err = [], chat.get("session"), None
    try:
        proc = subprocess.Popen(cmd, cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        proc.stdin.write(prompt)
        proc.stdin.close()
        for line in proc.stdout:
            try:
                ev = json.loads(line)
            except Exception:
                continue
            if ev.get("session_id"):
                session = ev["session_id"]
            if ev.get("type") == "assistant":
                for blk in ev.get("message", {}).get("content", []):
                    if blk.get("type") == "text" and blk.get("text", "").strip():
                        reply.append(blk["text"].strip())
                        job["events"].append({"kind": "text", "text": blk["text"].strip()})
                    elif blk.get("type") == "tool_use":
                        job["events"].append({"kind": "status",
                                              "text": tool_status(blk.get("name"), blk.get("input", {}))})
            if ev.get("type") == "result" and ev.get("is_error"):
                err = ev.get("result") or "something went wrong"
        proc.wait()
    except Exception as e:
        err = str(e)
    chat = load_chat(p)
    chat["session"] = session
    final = reply[-1] if reply else ""
    if err:
        final = (final + "\n\n" if final else "") + f"(Problem: {err})"
    chat["messages"].append({"role": "assistant", "text": final, "all": reply, "t": time.time()})
    save_chat(p, chat)
    job["running"] = False
    job["events"].append({"kind": "done"})


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    # ---- helpers
    def send_json(self, obj, code=200):
        b = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def authed(self):
        if LOCAL and self.client_address[0] in ("127.0.0.1", "::1"):
            return True
        c = SimpleCookie(self.headers.get("Cookie", ""))
        return "vibe" in c and c["vibe"].value in SESSIONS

    def body_json(self):
        n = int(self.headers.get("Content-Length", 0))
        return json.loads(self.rfile.read(n) or b"{}")

    def send_file(self, f, ctype):
        size = f.stat().st_size
        rng = self.headers.get("Range")
        start, end = 0, size - 1
        if rng:
            m = re.match(r"bytes=(\d*)-(\d*)", rng)
            if m:
                if m[1]:
                    start = int(m[1])
                    end = int(m[2]) if m[2] else size - 1
                else:
                    start = size - int(m[2])
            end = min(end, size - 1)
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        else:
            self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(end - start + 1))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        with open(f, "rb") as fh:
            fh.seek(start)
            left = end - start + 1
            try:
                while left > 0:
                    chunk = fh.read(min(1 << 20, left))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    left -= len(chunk)
            except (ConnectionError, OSError):
                pass

    # ---- routes
    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        q = dict(urllib.parse.parse_qsl(u.query))
        if u.path in ("/", "/index.html"):
            return self.send_file(WEB / "index.html", "text/html; charset=utf-8")
        if u.path == "/api/me":
            return self.send_json({"authed": self.authed(), "on": STATE["on"], "asking": STATE["asking"]})
        if not STATE["on"]:
            return self.send_json({"error": "off"}, 503)
        if not self.authed():
            return self.send_json({"error": "login"}, 401)
        try:
            if u.path == "/api/projects":
                PROJECTS.mkdir(exist_ok=True)
                ps = [d for d in PROJECTS.iterdir() if (d / "edit.json").exists()]
                ps.sort(key=lambda d: d.stat().st_mtime, reverse=True)
                return self.send_json([d.name for d in ps])
            if u.path == "/api/project":
                p = proj_dir(q["name"])
                c = load_chat(p)
                job = JOBS.get(p.name, {})
                return self.send_json({"name": p.name, "media": media_list(p), "renders": renders_list(p),
                                       "messages": c["messages"], "running": job.get("running", False)})
            if u.path == "/api/events":
                p = proj_dir(q["name"])
                job = JOBS.get(p.name, {"running": False, "events": []})
                since = int(q.get("since", 0))
                return self.send_json({"running": job["running"], "events": job["events"][since:],
                                       "next": len(job["events"])})
            if u.path.startswith("/files/"):
                _, _, name, *rest = u.path.split("/")
                p = proj_dir(urllib.parse.unquote(name))
                f = (p / urllib.parse.unquote("/".join(rest))).resolve()
                if p.resolve() not in f.parents or not f.is_file():
                    return self.send_json({"error": "not found"}, 404)
                ext = f.suffix.lower()
                ctype = {".mp4": "video/mp4", ".jpg": "image/jpeg", ".png": "image/png"}.get(ext, "application/octet-stream")
                return self.send_file(f, ctype)
        except (ValueError, KeyError) as e:
            return self.send_json({"error": str(e)}, 400)
        self.send_json({"error": "not found"}, 404)

    def do_POST(self):
        u = urllib.parse.urlparse(self.path)
        q = dict(urllib.parse.parse_qsl(u.query))
        if u.path == "/api/login":
            d = self.body_json()
            if str(d.get("pin", "")).strip() == CFG["pin"]:
                tok = secrets.token_urlsafe(24)
                SESSIONS.add(tok)
                CFG["sessions"] = sorted(SESSIONS)
                CONFIG.write_text(json.dumps(CFG, indent=1))
                b = b'{"ok":true}'
                self.send_response(200)
                self.send_header("Set-Cookie", f"vibe={tok}; Path=/; Max-Age=31536000; HttpOnly; SameSite=Strict")
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                return self.wfile.write(b)
            time.sleep(1)
            return self.send_json({"error": "wrong PIN"}, 403)
        if u.path == "/api/knock":
            if not STATE["on"] and not STATE["asking"] and time.time() - STATE["last_knock"] > 60:
                STATE["asking"], STATE["last_knock"] = True, time.time()
                threading.Thread(target=ask_owner, daemon=True).start()
            return self.send_json({"on": STATE["on"], "asking": STATE["asking"]})
        if u.path == "/api/power":  # only from this PC (desktop shortcuts)
            if self.client_address[0] not in ("127.0.0.1", "::1"):
                return self.send_json({"error": "forbidden"}, 403)
            STATE["on"] = bool(self.body_json().get("on"))
            return self.send_json({"on": STATE["on"]})
        if not STATE["on"]:
            return self.send_json({"error": "off"}, 503)
        if not self.authed():
            return self.send_json({"error": "login"}, 401)
        try:
            if u.path == "/api/projects":
                d = self.body_json()
                p = proj_dir(d["name"])
                subprocess.run(["uv", "run", "--no-project", "python", str(VID), "new", p.name], cwd=ROOT,
                               capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                return self.send_json({"name": p.name})
            if u.path == "/api/upload":
                p = proj_dir(q["name"])
                fname = Path(urllib.parse.unquote(self.headers.get("X-Filename", "file"))).name
                fname = re.sub(r"[^A-Za-z0-9 ._\-()]", "_", fname) or "file"
                dest = p / "media" / fname
                dest.parent.mkdir(parents=True, exist_ok=True)
                left = int(self.headers.get("Content-Length", 0))
                tmp = dest.with_suffix(dest.suffix + ".part")
                with open(tmp, "wb") as fh:
                    while left > 0:
                        chunk = self.rfile.read(min(1 << 20, left))
                        if not chunk:
                            break
                        fh.write(chunk)
                        left -= len(chunk)
                if left:
                    tmp.unlink(missing_ok=True)
                    return self.send_json({"error": "upload interrupted"}, 400)
                tmp.replace(dest)
                return self.send_json({"ok": True, "file": fname})
            if u.path == "/api/chat":
                d = self.body_json()
                p = proj_dir(d["name"])
                with LOCK:
                    if JOBS.get(p.name, {}).get("running"):
                        return self.send_json({"error": "still working on the last message"}, 409)
                    JOBS[p.name] = {"running": True, "events": []}
                threading.Thread(target=run_claude, args=(p.name, p, d["text"]), daemon=True).start()
                return self.send_json({"ok": True})
        except (ValueError, KeyError) as e:
            return self.send_json({"error": str(e)}, 400)
        self.send_json({"error": "not found"}, 404)


if __name__ == "__main__":
    PROJECTS.mkdir(exist_ok=True)
    if not (PROJECTS / ".git").exists():
        subprocess.run(["git", "init", "-q"], cwd=PROJECTS)
    srv = ThreadingHTTPServer(("127.0.0.1" if LOCAL else "0.0.0.0", PORT), H)
    print(f"Vibe editor on http://localhost:{PORT}  studio {'ON' if STATE['on'] else 'off (doorbell)'}"
          f"  (PIN in {CONFIG})", flush=True)
    srv.serve_forever()
