#!/usr/bin/python3
"""Render the HeyIsland window offscreen with FAKE data, for docs and design checks. Nothing appears on screen.

    /usr/bin/python3 tools/screenshots.py OUTDIR [--size 1000x700] [--fresh] [--pages home,phone] [--search word]

    tools/screenshots.py /tmp/shots                         every page, everything connected
    tools/screenshots.py /tmp/shots --fresh --pages home    a first run with nothing set up
    GTK_THEME=Adwaita tools/screenshots.py /tmp/light       light theme
    GDK_DPI_SCALE=1.5 tools/screenshots.py /tmp/big --size 680x640    large text, narrow window

It uses a temporary settings folder, so your own keys, chat id, files and history never appear.
"""
import argparse
import json
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

FAKE_LOG = """09:01:02 heard: 'Hey, open YouTube.' -> 'open youtube'
09:01:03 done: Opening YouTube
09:03:10 heard: "Hey, what's the gold rate?" -> "what's the gold rate"
09:03:12 answer (web): Gold is about 7,820 rupees a gram today (24 carat).
09:05:40 heard: 'Hey, send this photo to my phone.' -> 'send this photo to my phone'
09:05:40 running in background: send this photo to my phone
"""
FAKE_RECEIVED = [
    {"time": "2026-12-17T09:10:00", "kind": "photo", "name": "2026-12-17 09.10 photo.jpg", "path": "/tmp/photo.jpg"},
    {"time": "2026-12-17T09:12:00", "kind": "link", "text": "https://example.com/article"},
    {"time": "2026-12-17T09:15:00", "kind": "text", "text": "Buy milk on the way home"},
]


def fake_config(connected):
    """A temporary settings folder. Must run before settings.py is imported."""
    tmp = Path(tempfile.mkdtemp())
    os.environ["XDG_CONFIG_HOME"] = str(tmp)
    for k in ("GROQ_API_KEY", "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID"):
        os.environ.pop(k, None)
    conf = tmp / "heyisland"
    conf.mkdir()
    (conf / "heyisland.log").write_text(FAKE_LOG)
    if connected:
        example = (ROOT / "config.example.toml").read_text()
        (conf / "config.toml").write_text(example.replace("receive = false", "receive = true"))
        (conf / "secrets.env").write_text("GROQ_API_KEY=gsk_demo_key_1234\nTELEGRAM_BOT_TOKEN=111:demo\nTELEGRAM_CHAT_ID=1000\n")
        (conf / "received.jsonl").write_text("".join(json.dumps(x) + "\n" for x in FAKE_RECEIVED))


def settle(gtk, seconds):
    end = time.time() + seconds
    while time.time() < end:
        while gtk.events_pending():
            gtk.main_iteration()
        time.sleep(0.02)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("outdir", type=Path)
    ap.add_argument("--size", default="1000x700")
    ap.add_argument("--fresh", action="store_true", help="nothing set up yet")
    ap.add_argument("--pages", default="")
    ap.add_argument("--search", default="", help="text for the Features search box")
    args = ap.parse_args()
    width, height = (int(n) for n in args.size.split("x"))
    fake_config(connected=not args.fresh)

    sys.path.insert(0, str(ROOT))
    import gi
    gi.require_version("Gtk", "3.0")
    gi.require_version("Gdk", "3.0")
    gi.require_version("XApp", "1.0")
    from gi.repository import Gdk, Gtk

    import app
    import phonelink

    class FakeApp(Gtk.Application):
        loading_until = 0
        receiver = phonelink.Receiver()
        cfg = app.HeyIslandApp.cfg

        def state(self):
            return "on"

        def open_inbox(self):
            pass

        def restart_receiver(self):
            pass

        def copy_text(self, text):
            pass

    css = Gtk.CssProvider()
    css.load_from_data(app.pick_colors())
    Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    fake = FakeApp(application_id=f"io.github.kalyanram003.HeyIsland.Screenshots{os.getpid()}")
    fake.register(None)
    if not args.fresh:
        fake.receiver.state = "receiving"
        fake.receiver.text = "Receiving. Anything you send the bot is saved in ~/Island Files."

    win = app.Window(fake)
    body = win.get_child()
    win.remove(body)
    off = Gtk.OffscreenWindow()
    off.set_size_request(width, height)
    off.add(body)
    off.show_all()
    args.outdir.mkdir(parents=True, exist_ok=True)
    pages = [p for p in args.pages.split(",") if p] or [p[0] for p in app.PAGES]
    for page in pages:
        win.show_page(page)
        if page == "features" and args.search:
            win.feature_search.set_text(args.search)
        settle(Gtk, 0.8)
        off.queue_draw()
        settle(Gtk, 0.4)
        off.get_pixbuf().savev(str(args.outdir / f"{page}.png"), "png", [], [])
    print(f"Saved {', '.join(pages)} to {args.outdir}")


if __name__ == "__main__":
    main()
