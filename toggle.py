#!/usr/bin/python3
"""HeyIsland tray toggle (sits in the taskbar next to Wi-Fi and battery).

Left click: turn HeyIsland on or off.  Right click: menu.  `toggle.py --toggle` flips it
once (bind it to a shortcut such as Super+J).
Off means the HeyIsland process is stopped: the microphone is closed and its RAM is freed.
The choice is remembered, so it stays off after a restart if you left it off.
"""
import os
import subprocess
from pathlib import Path

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("XApp", "1.0")
from gi.repository import GLib, Gtk, XApp  # noqa: E402

import settings  # noqa: E402
from settings import enabled, set_enabled  # noqa: E402

HERE = Path(__file__).resolve().parent
ICON_ON = str(HERE / "icons/heyisland-on.svg")
ICON_OFF = str(HERE / "icons/heyisland-off.svg")
PATTERN = "bin/python -u .*/heyisland[.]py"


def running():
    return subprocess.run(["pgrep", "-f", PATTERN], capture_output=True).returncode == 0


class Toggle:
    def __init__(self):
        self.icon = XApp.StatusIcon()
        self.icon.set_name("heyisland")
        self.icon.connect("activate", self.on_click)
        self.menu = Gtk.Menu()
        self.item = Gtk.MenuItem(label="Turn HeyIsland off")
        self.item.connect("activate", lambda *_: self.toggle())
        log = Gtk.MenuItem(label="Open log")
        log.connect("activate", lambda *_: subprocess.Popen(["xdg-open", str(settings.LOG)]))
        conf = Gtk.MenuItem(label="Open settings")
        conf.connect("activate", lambda *_: subprocess.Popen(["/usr/bin/python3", str(settings.HERE / "settings_ui.py")]))
        for it in (self.item, conf, log):
            self.menu.append(it)
        self.menu.show_all()
        self.icon.set_secondary_menu(self.menu)
        self.busy_until = 0
        if enabled() and not running():
            self.start()
        self.refresh()
        GLib.timeout_add_seconds(2, self.refresh)

    def on_click(self, _icon, button, _time):
        if button == 1:
            self.toggle()

    def start(self):
        subprocess.Popen([str(HERE / "start.sh")], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def toggle(self):
        if running():
            set_enabled(False)
            subprocess.run([str(HERE / "stop.sh")], capture_output=True)
        else:
            set_enabled(True)
            self.start()
            self.busy_until = GLib.get_monotonic_time() + 10_000_000   # loading models, ~3 s
        self.refresh()

    def refresh(self):
        on = running()
        loading = not on and GLib.get_monotonic_time() < self.busy_until
        self.icon.set_icon_name(ICON_ON if (on or loading) else ICON_OFF)
        if loading:
            tip = "HeyIsland: starting..."
        elif on:
            tip = 'HeyIsland: listening for "hey..."\nClick to turn off'
        else:
            tip = "HeyIsland: off (microphone closed)\nClick to turn on"
        self.icon.set_tooltip_text(tip)
        self.icon.set_label("")
        self.item.set_label("Turn HeyIsland off" if on else "Turn HeyIsland on")
        return True


def beep(on):
    """Tiny confirmation sound: rising = on, falling = off."""
    import math
    import struct
    import tempfile
    import wave
    rate, out = 22050, b""
    for f in ((1000, 1500) if on else (1500, 900)):
        n = int(rate * 0.05)
        out += b"".join(struct.pack("<h", int(3200 * math.sin(2 * math.pi * f * i / rate)
                                               * math.sin(math.pi * i / n))) for i in range(n))
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as fh:
        with wave.open(fh, "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate); w.writeframes(out)
    subprocess.Popen(["sh", "-c", f'paplay "{fh.name}"; rm -f "{fh.name}"'])


def toggle_once():
    """For the Super+J shortcut: flip HeyIsland without opening any window."""
    if running():
        set_enabled(False)
        subprocess.run([str(HERE / "stop.sh")], capture_output=True)
        beep(False)
    else:
        set_enabled(True)
        subprocess.Popen([str(HERE / "start.sh")], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        beep(True)


if __name__ == "__main__":
    import sys
    if "--toggle" in sys.argv:
        toggle_once()
        raise SystemExit(0)
    if subprocess.run(["pgrep", "-f", "python3 .*/heyisland/toggle[.]py"], capture_output=True).stdout.count(b"\n") > 1:
        raise SystemExit("toggle already running")
    os.environ.setdefault("DISPLAY", ":0")
    Toggle()
    Gtk.main()
