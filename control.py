"""Start, stop and check HeyIsland. Standard library only, so every part can use it:
the app window and tray (system Python), the Super+J shortcut, start.sh and heyisland.py itself.

    engine  = heyisland.py: the microphone, speech-to-text and commands (uses the .venv)
    app     = app.py: the tray icon and the HeyIsland window (one copy at a time)
"""
import ast
import math
import os
import re
import struct
import subprocess
import tempfile
import wave
from pathlib import Path

import settings

HERE = Path(__file__).resolve().parent
ENGINE = "bin/python -u .*/heyisland[.]py"
APP = "python3 .*/heyisland/app[.]py"


def _running(pattern):
    return subprocess.run(["pgrep", "-f", pattern], capture_output=True).returncode == 0


def engine_running():
    return _running(ENGINE)


def app_running():
    return _running(APP)


def ensure_app():
    """Start the tray icon (no window) if it isn't running, so it always comes with HeyIsland."""
    if not app_running():
        settings.CONF_DIR.mkdir(parents=True, exist_ok=True)
        log = settings.CONF_DIR / "app-errors.log"                   # the app's own errors, to find silent failures
        mode = "w" if log.exists() and log.stat().st_size > 1_000_000 else "a"
        errors = open(log, mode)
        subprocess.Popen(["/usr/bin/python3", str(HERE / "app.py"), "--hidden"], stdout=subprocess.DEVNULL,
                         stderr=errors, start_new_session=True, env={**os.environ, "DISPLAY": os.environ.get("DISPLAY", ":0")})


def start():
    settings.set_enabled(True)
    subprocess.Popen([str(HERE / "start.sh")], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


def stop():
    settings.set_enabled(False)
    subprocess.run([str(HERE / "stop.sh")], capture_output=True)


def toggle():
    """Turn HeyIsland on or off. Returns True if it is now on."""
    if engine_running():
        stop()
        return False
    start()
    return True


def beep(on):
    """Tiny confirmation sound: rising = on, falling = off."""
    rate, out = 22050, b""
    for f in ((1000, 1500) if on else (1500, 900)):
        n = int(rate * 0.05)
        out += b"".join(struct.pack("<h", int(3200 * math.sin(2 * math.pi * f * i / rate) * math.sin(math.pi * i / n)))
                        for i in range(n))
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as fh:
        with wave.open(fh, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(rate)
            w.writeframes(out)
    subprocess.Popen(["sh", "-c", f'paplay "{fh.name}"; rm -f "{fh.name}"'])


def parse_history(text):
    """Commands from the HeyIsland log, newest first: [{time, said, cmd, kind, result}]."""
    items = []
    for line in text.splitlines():
        m = re.match(r"(\d\d:\d\d:\d\d) (.*)", line)
        if not m:
            continue
        t, rest = m.groups()
        h = re.match(r"heard: (.+?) -> (.+)$", rest)
        if h:
            try:
                said, cmd = ast.literal_eval(h.group(1)), ast.literal_eval(h.group(2))
            except (ValueError, SyntaxError):
                continue
            if cmd:                                 # None = ignored, "" = just "hey"
                items.append({"time": t, "said": said, "cmd": cmd, "kind": "", "result": ""})
            continue
        if not items or items[-1]["kind"]:
            continue
        for kind, pat in (("done", r"done: (.*)"), ("answer", r"answer \([^)]*\): (.*)"),
                          ("fail", r"failed: (.*)"), ("background", r"running in background: (.*)")):
            r = re.match(pat, rest)
            if r:
                items[-1]["kind"] = kind
                items[-1]["result"] = "Working on it in the background" if kind == "background" else r.group(1)
                break
    return items[::-1]
