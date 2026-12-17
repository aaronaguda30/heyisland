#!/usr/bin/python3
"""The HeyIsland app: the tray icon and the HeyIsland window.

    app.py                 open the window (starts the tray icon too)
    app.py --hidden        tray icon only (used at login and whenever HeyIsland starts)
    app.py --page history  open the window on a page: home, history, commands, settings, about
    app.py --settings git  open the window on a settings page

Only one copy runs: starting it again just brings the window forward.
Closing the window keeps the tray icon; "Quit HeyIsland" in the tray menu stops everything.
"""
import re
import subprocess
import sys
from pathlib import Path

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("XApp", "1.0")
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk, XApp  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import control  # noqa: E402
import settings  # noqa: E402

APP_ID = "io.github.kalyanram003.HeyIsland"
ICONS = settings.HERE / "icons"
REPO = "https://github.com/kalyanram003/heyisland"
VERSION = "0.2.0"

COMMANDS = [
    ("Media", ["pause", "play", "next", "skip 30 seconds", "volume up", "set volume to 40", "mute", "full screen"]),
    ("Browser", ["open YouTube", "open github.com", "scroll down", "new tab", "close this tab", "go back",
                 "search for weather in Hyderabad", "download this video"]),
    ("YouTube", ["play lofi music", "play Arijit Singh songs on YouTube"]),
    ("Apps", ["open terminal", "open calculator", "switch to Firefox", "close Spotify"]),
    ("Questions", ["what's the gold rate", "what's India's score", "what's the dollar rate", "weather in Delhi",
                   "explain black holes", "what time is it"]),
    ("Selected text", ["explain this", "summarize this", "fix the grammar", "make this shorter",
                       "translate this to Telugu", "reply to this", "paste it"]),
    ("Screen", ["what's this error on my screen", "explain what's on my screen", "what's on my whole screen"]),
    ("Web pages", ["summarise this page", "what's this article about", "what does this page say about pricing"]),
    ("Files", ["open my resume", "find my invoice", "open the second one", "where is my budget spreadsheet",
               "open the latest download", "open my last screenshot", "open my downloads"]),
    ("Clipboard", ["what did i copy", "paste the second one", "copy the third one", "paste the link i copied",
                   "clear my clipboard history"]),
    ("Routines", ["work mode", "start my day", "movie mode", "normal mode"]),
    ("Dev", ["project my-api", "run the tests", "build", "git status", "what changed", "show the output"]),
    ("App helper", ["is port 8080 free", "what's on port 3000", "which ports are in use", "free port 8080",
                    "start the app", "is my app running", "stop the app", "explain the last error"]),
    ("Git helper", ["write a commit message", "review my changes", "write a pr description", "which branch",
                    "last commit", "what did i do today"]),
    ("Reminders", ["remind me in 25 minutes to stretch", "remind me at 5:30 pm to call mom",
                   "set a timer for 10 minutes", "what are my reminders", "cancel all reminders"]),
    ("Notes", ["note: ask about the deadline", "read my notes", "open my notes", "send my notes to my phone"]),
    ("Phone", ["send this to my phone", "send the link to my phone", "send buy milk to my phone"]),
    ("HeyIsland", ["open settings", "open git settings", "reload settings", "shut down Jarvis"]),
]
PAGES = [("home", "Home", "go-home-symbolic"), ("history", "History", "document-open-recent-symbolic"),
         ("commands", "What you can say", "user-available-symbolic"),
         ("settings", "Settings", "emblem-system-symbolic"), ("about", "About", "help-about-symbolic")]

CSS = b"""
.sidebar { background-color: alpha(@theme_fg_color, 0.035); }
.sidebar row { padding: 9px 14px; border-radius: 8px; margin: 1px 8px; }
.brand { font-size: 1.25em; font-weight: 800; }
.muted { opacity: 0.65; }
.small { font-size: 0.9em; }
.h1 { font-size: 1.6em; font-weight: 800; }
.h2 { font-size: 1.1em; font-weight: 700; }
.card { background-color: alpha(@theme_fg_color, 0.05); border-radius: 14px; padding: 18px; }
.chip { background-color: alpha(@theme_selected_bg_color, 0.16); border-radius: 999px; padding: 4px 12px; }
.dot-on { color: #3fdc7f; }
.dot-off { color: #9aa3ad; }
.ok { color: #3fb950; }
.bad { color: #e5534b; }
.said { font-weight: 700; }
"""


def mic_volume():
    out = subprocess.run(["pactl", "get-source-volume", "@DEFAULT_SOURCE@"], capture_output=True, text=True).stdout
    m = re.search(r"(\d+)%", out)
    return int(m.group(1)) if m else None


def chip(text):
    lab = label(text, "chip", halign=Gtk.Align.START)
    return lab


def flow():
    return Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=12, column_spacing=8,
                       row_spacing=8, homogeneous=False)


def label(text, *classes, xalign=0, wrap=False, **kw):
    lab = Gtk.Label(label=text, xalign=xalign, wrap=wrap, **kw)
    for c in classes:
        lab.get_style_context().add_class(c)
    return lab


def card(*children, spacing=8):
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=spacing)
    box.get_style_context().add_class("card")
    for c in children:
        box.pack_start(c, False, False, 0)
    return box


def page_box(title, subtitle=""):
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, margin=26)
    box.pack_start(label(title, "h1"), False, False, 0)
    if subtitle:
        box.pack_start(label(subtitle, "muted", wrap=True), False, False, 0)
    scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
    scroll.add(box)
    return scroll, box


class Window(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="HeyIsland", default_width=980, default_height=680)
        self.app = app
        self.set_icon_from_file(str(ICONS / "heyisland.svg"))
        self.connect("delete-event", lambda *_: self.hide_on_delete())

        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, hexpand=True, vexpand=True)
        self.stack.add_named(self.home_page(), "home")
        self.stack.add_named(self.history_page(), "history")
        self.stack.add_named(self.commands_page(), "commands")
        import settings_ui
        self.settings_panel = settings_ui.SettingsPanel()
        self.stack.add_named(self.settings_panel, "settings")
        self.stack.add_named(self.about_page(), "about")

        side = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, width_request=220)
        side.get_style_context().add_class("sidebar")
        brand = Gtk.Box(spacing=10, margin=16)
        brand.pack_start(Gtk.Image.new_from_pixbuf(GdkPixbuf.Pixbuf.new_from_file_at_size(str(ICONS / "heyisland.svg"), 40, 40)),
                         False, False, 0)
        names = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        names.pack_start(label("HeyIsland", "brand"), False, False, 0)
        self.side_status = label("", "small", "muted")
        names.pack_start(self.side_status, False, False, 0)
        brand.pack_start(names, False, False, 0)
        side.pack_start(brand, False, False, 0)
        self.nav = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE)
        self.nav.get_style_context().add_class("sidebar")
        for name, title, icon in PAGES:
            row = Gtk.ListBoxRow()
            row.page = name
            b = Gtk.Box(spacing=10)
            b.pack_start(Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.MENU), False, False, 0)
            b.pack_start(label(title), False, False, 0)
            row.add(b)
            self.nav.add(row)
        self.nav.connect("row-selected", lambda _lb, row: row and self.stack.set_visible_child_name(row.page))
        side.pack_start(self.nav, True, True, 0)
        side.pack_end(label(f"  v{VERSION}", "small", "muted", margin=12), False, False, 0)

        body = Gtk.Box()
        body.pack_start(side, False, False, 0)
        body.pack_start(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL), False, False, 0)
        body.pack_start(self.stack, True, True, 0)
        self.add(body)
        self.show_page("home")
        self.refresh()

    def show_page(self, name, sub=None):
        for row in self.nav.get_children():
            if row.page == name:
                self.nav.select_row(row)
        self.stack.set_visible_child_name(name)
        if name == "settings" and sub:
            self.settings_panel.show_page(sub)

    # ------------------------------------------------------------------ home
    def home_page(self):
        scroll, box = page_box("Home")
        self.status_icon = Gtk.Image()
        self.status_title = label("", "h1")
        self.status_text = label("", "muted", wrap=True)
        self.switch = Gtk.Switch(valign=Gtk.Align.CENTER)
        self.switch_handler = self.switch.connect("state-set", self.on_switch)
        row = Gtk.Box(spacing=16)
        row.pack_start(self.status_icon, False, False, 0)
        texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, valign=Gtk.Align.CENTER)
        texts.pack_start(self.status_title, False, False, 0)
        texts.pack_start(self.status_text, False, False, 0)
        row.pack_start(texts, True, True, 0)
        row.pack_end(self.switch, False, False, 0)
        box.pack_start(card(row), False, False, 0)

        grid = Gtk.Grid(column_spacing=14, row_spacing=14, column_homogeneous=True)
        self.mic_text = label("", wrap=True)
        fix = Gtk.Button(label="Set to 35%", halign=Gtk.Align.START)
        fix.connect("clicked", lambda *_: (subprocess.run(["pactl", "set-source-volume", "@DEFAULT_SOURCE@", "35%"]),
                                          self.refresh()))
        grid.attach(card(label("Microphone", "h2"), self.mic_text,
                         label("30–40% works best. Louder distorts your voice and the wake word misses it.",
                               "small", "muted", wrap=True), fix), 0, 0, 1, 1)
        self.keys_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        grid.attach(card(label("Connections", "h2"), self.keys_box,
                         label("Keys are read from secrets.env or your [secrets] files; they are never shown here.",
                               "small", "muted", wrap=True)), 1, 0, 1, 1)
        box.pack_start(grid, False, False, 0)

        chips = flow()
        for s in ["hey, open YouTube", "hey, what's the gold rate", "hey, open my resume", "hey, what did i copy",
                  "hey, what's this error on my screen", "hey, summarise this page", "hey, is port 8080 free",
                  "hey, write a commit message", "hey, work mode", "hey, remind me in 10 minutes to stretch"]:
            chips.add(chip(s))
        more = Gtk.Button(label="Everything you can say", halign=Gtk.Align.START)
        more.connect("clicked", lambda *_: self.show_page("commands"))
        box.pack_start(card(label("Try saying", "h2"), chips, more), False, False, 0)

        self.recent = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        allh = Gtk.Button(label="All history", halign=Gtk.Align.START)
        allh.connect("clicked", lambda *_: self.show_page("history"))
        box.pack_start(card(label("Recent", "h2"), self.recent, allh), False, False, 0)
        return scroll

    def on_switch(self, _sw, state):
        if state != control.engine_running():
            control.start() if state else control.stop()
            control.beep(state)
            self.app.loading_until = GLib.get_monotonic_time() + 12_000_000 if state else 0
        GLib.timeout_add(300, self.app.refresh)
        return False

    # ------------------------------------------------------------------ history
    def history_page(self):
        scroll, box = page_box("History", "What HeyIsland did since it last started. Speech without \"hey\" is never "
                                          "logged. The log stays on this computer.")
        self.history_list = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.pack_start(self.history_list, False, False, 0)
        log = Gtk.Button(label="Open the log file", halign=Gtk.Align.START)
        log.connect("clicked", lambda *_: subprocess.Popen(["xdg-open", str(settings.LOG)]))
        box.pack_start(log, False, False, 0)
        return scroll

    def history_row(self, h, compact=False):
        icon = {"done": "emblem-ok-symbolic", "answer": "dialog-information-symbolic", "fail": "dialog-warning-symbolic",
                "background": "content-loading-symbolic"}.get(h["kind"], "content-loading-symbolic")
        row = Gtk.Box(spacing=12)
        row.pack_start(label(h["time"][:5], "muted", "small", valign=Gtk.Align.START), False, False, 0)
        row.pack_start(Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.MENU), False, False, 0)
        texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        texts.pack_start(label(f"“{h['cmd']}”", "said", wrap=True), False, False, 0)
        result = h["result"] or "…"
        if compact and len(result) > 140:
            result = result[:139] + "…"
        lab = label(result, "muted", "bad" if h["kind"] == "fail" else "muted", wrap=True, selectable=not compact)
        texts.pack_start(lab, False, False, 0)
        row.pack_start(texts, True, True, 0)
        return row

    def fill_history(self, items):
        key = repr(items[:50])
        if getattr(self, "_history_key", None) == key:
            return
        self._history_key = key
        for box, rows, compact in ((self.history_list, items[:50], False), (self.recent, items[:4], True)):
            for c in box.get_children():
                c.destroy()
            if not rows:
                box.pack_start(label("Nothing yet. Try \"hey, what time is it\".", "muted"), False, False, 0)
            for h in rows:
                box.pack_start(card(self.history_row(h, compact)) if not compact else self.history_row(h, True),
                               False, False, 0)
            box.show_all()

    # ------------------------------------------------------------------ commands
    def commands_page(self):
        scroll, box = page_box("What you can say", "Start with \"hey\". \"Hey Jarvis\" and \"Hey Island\" work too.")
        search = Gtk.SearchEntry(placeholder_text="Search, e.g. port, clipboard, screen")
        box.pack_start(search, False, False, 0)
        groups = []
        for title, examples in COMMANDS:
            fb = flow()
            chips = []
            for e in examples:
                c_ = chip(f"hey, {e}")
                fb.add(c_)
                chips.append((e, c_.get_parent()))
            c = card(label(title, "h2"), fb)
            box.pack_start(c, False, False, 0)
            groups.append((title, chips, c))

        def on_search(entry):
            q = entry.get_text().lower().strip()
            for title, chips, c in groups:
                hit = False
                for e, child in chips:
                    show = not q or q in e.lower() or q in title.lower()
                    child.set_visible(show)
                    hit |= show
                c.set_visible(hit)
        search.connect("search-changed", on_search)
        return scroll

    # ------------------------------------------------------------------ about
    def about_page(self):
        scroll, box = page_box("About")
        head = Gtk.Box(spacing=18)
        head.pack_start(Gtk.Image.new_from_pixbuf(GdkPixbuf.Pixbuf.new_from_file_at_size(str(ICONS / "heyisland.svg"), 96, 96)),
                        False, False, 0)
        t = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, valign=Gtk.Align.CENTER)
        t.pack_start(label("HeyIsland", "h1"), False, False, 0)
        t.pack_start(label(f"Version {VERSION}  ·  MIT license", "muted"), False, False, 0)
        t.pack_start(label("A private voice assistant for the Linux desktop. Say \"hey…\" and the answer grows out "
                           "of your taskbar clock.", wrap=True), False, False, 0)
        head.pack_start(t, True, True, 0)
        box.pack_start(head, False, False, 0)
        privacy = ("Your voice never leaves this computer: listening and speech-to-text run here, and anything you say "
                   "without \"hey\" is dropped. Questions go to Groq. Your screen, the open page, a git diff or selected "
                   "text are sent only when you ask about them. Clipboard history and file searches stay in memory.")
        box.pack_start(card(label("Privacy", "h2"), label(privacy, wrap=True)), False, False, 0)
        btns = Gtk.Box(spacing=8)
        for text, act in (("GitHub", lambda *_: Gtk.show_uri_on_window(self, REPO, Gdk.CURRENT_TIME)),
                          ("Report a bug", lambda *_: Gtk.show_uri_on_window(self, REPO + "/issues/new/choose", Gdk.CURRENT_TIME)),
                          ("Open the settings folder", lambda *_: subprocess.Popen(["xdg-open", str(settings.CONF_DIR)])),
                          ("Open the log", lambda *_: subprocess.Popen(["xdg-open", str(settings.LOG)]))):
            b = Gtk.Button(label=text)
            b.connect("clicked", act)
            btns.pack_start(b, False, False, 0)
        box.pack_start(btns, False, False, 0)
        box.pack_start(label("Shortcut: Super+J turns HeyIsland on or off from anywhere.", "muted"), False, False, 0)
        return scroll

    # ------------------------------------------------------------------ refresh
    def refresh(self):
        state = self.app.state()
        on = state != "off"
        titles = {"on": "Listening", "starting": "Starting…", "off": "Off"}
        texts = {"on": "Say \"hey, …\". Super+J or the switch turns it off.",
                 "starting": "Loading the speech models, a few seconds.",
                 "off": "The microphone is closed and its memory is freed. Turn it on with the switch or Super+J."}
        self.status_title.set_text(titles[state])
        self.status_text.set_text(texts[state])
        icon = "heyisland.svg" if on else "heyisland-off.svg"
        self.status_icon.set_from_pixbuf(GdkPixbuf.Pixbuf.new_from_file_at_size(str(ICONS / icon), 64, 64))
        self.side_status.set_markup(f"<span foreground='{'#3fdc7f' if on else '#9aa3ad'}'>●</span> {titles[state]}")
        self.switch.handler_block(self.switch_handler)
        self.switch.set_active(on)
        self.switch.set_state(on)
        self.switch.handler_unblock(self.switch_handler)

        vol = mic_volume()
        if vol is None:
            self.mic_text.set_text("No microphone found.")
        else:
            good = 25 <= vol <= 50
            self.mic_text.set_markup(f"Input level <b>{vol}%</b>  <span foreground='{'#3fb950' if good else '#e5534b'}'>"
                                     f"{'good' if good else 'too loud' if vol > 50 else 'too quiet'}</span>")
        cfg = self.app.cfg()
        keys = [("Groq (answers)", bool(settings.secret("GROQ_API_KEY", cfg))),
                ("Telegram (phone)", bool(settings.secret("TELEGRAM_BOT_TOKEN", cfg)))]
        if keys != getattr(self, "_keys", None):
            self._keys = keys
            for c in self.keys_box.get_children():
                c.destroy()
        for name, ok in (keys if not self.keys_box.get_children() else []):
            self.keys_box.pack_start(label(f"{'✓' if ok else '✗'}  {name}" + ("" if ok else ": no key"),
                                           "ok" if ok else "bad"), False, False, 0)
        self.keys_box.show_all()
        try:
            self.fill_history(control.parse_history(settings.LOG.read_text(errors="ignore")))
        except OSError:
            self.fill_history([])


class HeyIslandApp(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.window = None
        self.icon = None
        self.loading_until = 0

    # ------------------------------------------------------------------ state
    def state(self):
        if control.engine_running():
            self.loading_until = 0
            return "on"
        if GLib.get_monotonic_time() < self.loading_until:
            return "starting"
        return "off"

    @staticmethod
    def cfg():
        try:
            return settings.load_config()
        except Exception:
            return {}

    # ------------------------------------------------------------------ lifecycle
    def do_startup(self):
        Gtk.Application.do_startup(self)
        css = Gtk.CssProvider()
        css.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.hold()                                  # keep running with only the tray icon
        self.make_tray()
        if settings.enabled() and not control.engine_running():
            control.start()
            self.loading_until = GLib.get_monotonic_time() + 12_000_000
        GLib.timeout_add_seconds(2, self.refresh)

    def do_command_line(self, cmd):
        args = cmd.get_arguments()[1:]
        if "--hidden" in args:
            self.refresh()
            return 0
        page, sub = "home", None
        if "--page" in args and args.index("--page") + 1 < len(args):
            page = args[args.index("--page") + 1]
        if "--settings" in args:
            page = "settings"
            i = args.index("--settings") + 1
            sub = args[i] if i < len(args) else None
        self.show_window(page, sub)
        return 0

    def show_window(self, page="home", sub=None):
        if not self.window:
            self.window = Window(self)
            self.window.show_all()
        self.window.show_page(page if page in dict((p[0], 1) for p in PAGES) else "home", sub)
        self.window.present()
        self.window.refresh()

    # ------------------------------------------------------------------ tray
    def make_tray(self):
        self.icon = XApp.StatusIcon()
        self.icon.set_name("heyisland")
        self.icon.connect("activate", lambda _i, button, _t: button == 1 and self.toggle())
        menu = Gtk.Menu()
        self.toggle_item = Gtk.MenuItem(label="Turn HeyIsland off")
        self.toggle_item.connect("activate", lambda *_: self.toggle())
        items = [("Open HeyIsland", lambda *_: self.show_window("home")), None,
                 (self.toggle_item, None),
                 ("Settings", lambda *_: self.show_window("settings")),
                 ("History", lambda *_: self.show_window("history")), None,
                 ("Quit HeyIsland", lambda *_: self.quit_all())]
        for it in items:
            if it is None:
                menu.append(Gtk.SeparatorMenuItem())
                continue
            text, act = it
            mi = text if isinstance(text, Gtk.MenuItem) else Gtk.MenuItem(label=text)
            if act:
                mi.connect("activate", act)
            menu.append(mi)
        menu.show_all()
        self.icon.set_secondary_menu(menu)
        self.refresh()

    def toggle(self):
        on = control.toggle()
        control.beep(on)
        self.loading_until = GLib.get_monotonic_time() + 12_000_000 if on else 0
        self.refresh()

    def quit_all(self):
        was_on = settings.enabled()
        control.stop()
        settings.set_enabled(was_on)                 # quitting isn't "turn off": it comes back as it was at login
        self.release()
        self.quit()

    def refresh(self):
        state = self.state()
        on = state != "off"
        self.icon.set_icon_name(str(ICONS / ("heyisland-on.svg" if on else "heyisland-off.svg")))
        self.icon.set_tooltip_text({"on": "HeyIsland: listening for \"hey…\"\nClick to turn off",
                                    "starting": "HeyIsland: starting…",
                                    "off": "HeyIsland: off (microphone closed)\nClick to turn on"}[state])
        self.icon.set_label("")
        self.toggle_item.set_label("Turn HeyIsland off" if on else "Turn HeyIsland on")
        if self.window and self.window.get_visible():
            self.window.refresh()
        return True


if __name__ == "__main__":
    GLib.set_prgname("heyisland")
    GLib.set_application_name("HeyIsland")
    sys.exit(HeyIslandApp().run(sys.argv))
