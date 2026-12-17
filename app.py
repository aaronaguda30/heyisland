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
import threading
from pathlib import Path

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("XApp", "1.0")
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk, XApp  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import connect  # noqa: E402
import control  # noqa: E402
import phonelink  # noqa: E402
import settings  # noqa: E402
from settings import MODEL_DEFAULTS  # noqa: E402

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
    ("Laptop → phone", ["send this photo to my phone", "send these files to my phone",
                        "send this photo to my phone saying look at this", "send this screenshot to my phone",
                        "send a screenshot to my phone", "send this window to my phone", "send my resume to my phone",
                        "send the latest download to my phone", "message my phone I'll be late",
                        "send a message to my phone", "send this to my phone", "send what i copied to my phone"]),
    ("Phone → laptop", ["open island files", "what did i get from my phone", "open the last photo from my phone",
                        "copy the last link from my phone", "show the last message from my phone"]),
    ("HeyIsland", ["open settings", "open git settings", "reload settings", "shut down Jarvis"]),
]
PAGES = [("home", "Home", "go-home-symbolic"), ("connections", "Connections", "network-wireless-symbolic"),
         ("history", "History", "document-open-recent-symbolic"),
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


def secret_entry(placeholder):
    e = Gtk.Entry(visibility=False, placeholder_text=placeholder, hexpand=True,
                  input_purpose=Gtk.InputPurpose.PASSWORD)
    e.set_icon_from_icon_name(Gtk.EntryIconPosition.SECONDARY, "view-reveal-symbolic")
    e.set_icon_tooltip_text(Gtk.EntryIconPosition.SECONDARY, "Show or hide")
    e.connect("icon-press", lambda w, *_: w.set_visibility(not w.get_visibility()))
    return e


def link_button(text, url):
    b = Gtk.LinkButton(uri=url, label=text)
    return b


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
        self.stack.add_named(self.connections_page(), "connections")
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
        setup = Gtk.Button(label="Connect Groq", halign=Gtk.Align.START)
        setup.get_style_context().add_class("suggested-action")
        setup.connect("clicked", lambda *_: self.show_page("connections"))
        self.setup_banner = card(label("Finish setting up", "h2"),
                                 label("HeyIsland already controls your laptop. Connect a free Groq key so it can also "
                                       "answer questions, read pages and help with your screen. It takes a minute.",
                                       wrap=True), setup)
        self.setup_banner.set_no_show_all(True)
        box.pack_start(self.setup_banner, False, False, 0)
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
        manage = Gtk.Button(label="Manage connections", halign=Gtk.Align.START)
        manage.connect("clicked", lambda *_: self.show_page("connections"))
        grid.attach(card(label("Connections", "h2"), self.keys_box,
                         label("Keys stay on this computer and are never shown in full.", "small", "muted", wrap=True),
                         manage), 1, 0, 1, 1)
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

    # ------------------------------------------------------------------ connections
    def connections_page(self):
        scroll, box = page_box("Connections", "Keys are saved only on this computer, in ~/.config/heyisland/secrets.env "
                                              "(private to you), and are only sent to the service they belong to.")

        # ---- Groq
        self.groq_status = label("", wrap=True)
        self.groq_entry = secret_entry("gsk_...   (leave empty to keep the current key)")
        self.groq_result = label("", "small", wrap=True)
        get = link_button("Get a free key", "https://console.groq.com/keys")
        test = Gtk.Button(label="Test")
        test.connect("clicked", lambda *_: self.groq_test())
        save = Gtk.Button(label="Save key")
        save.get_style_context().add_class("suggested-action")
        save.connect("clicked", lambda *_: self.groq_save())
        remove = Gtk.Button(label="Remove saved key")
        remove.connect("clicked", lambda *_: self.groq_save(remove=True))
        row = Gtk.Box(spacing=8)
        for b in (test, save, remove, get):
            row.pack_start(b, False, False, 0)
        box.pack_start(card(
            label("Groq", "h2"),
            label("Answers questions, searches the web for live scores and prices, reads your screen and pages, and "
                  "writes commit messages. The free plan is enough for daily use; with a paid plan, pick bigger "
                  "models below.", "muted", wrap=True),
            self.groq_status, self.groq_entry, row, self.groq_result), False, False, 0)

        # ---- models
        self.model_boxes = {}
        grid = Gtk.Grid(column_spacing=14, row_spacing=6)
        rows = [("answers", "Answers", "Normal questions and selected-text actions"),
                ("answers_backup", "Answers backup", "Used if the first model fails or hits its limit"),
                ("web_search", "Web search", "Live questions. Needs Groq's browser search: the gpt-oss models"),
                ("web_search_backup", "Web search backup", ""),
                ("vision", "Screen", "\"What's on my screen\". Needs a model that reads images")]
        for r, (k, title, note) in enumerate(rows):
            combo = Gtk.ComboBoxText.new_with_entry()
            combo.set_hexpand(True)
            self.model_boxes[k] = combo
            grid.attach(label(title, xalign=1), 0, r * 2, 1, 1)
            grid.attach(combo, 1, r * 2, 1, 1)
            if note:
                grid.attach(label(note, "small", "muted"), 1, r * 2 + 1, 1, 1)
        self.models_result = label("", "small", wrap=True)
        msave = Gtk.Button(label="Save models")
        msave.get_style_context().add_class("suggested-action")
        msave.connect("clicked", lambda *_: self.models_save())
        mreset = Gtk.Button(label="Free-plan defaults")
        mreset.connect("clicked", lambda *_: self.models_fill(defaults=True))
        mrow = Gtk.Box(spacing=8)
        for b in (msave, mreset, link_button("All Groq models", "https://console.groq.com/docs/models")):
            mrow.pack_start(b, False, False, 0)
        box.pack_start(card(label("Models", "h2"),
                            label("Press Test above to list every model your key can use.", "muted", wrap=True),
                            grid, mrow, self.models_result), False, False, 0)
        self.models_fill()

        # ---- phone
        self.tg_status = label("", wrap=True)
        self.tg_token = secret_entry("123456789:AA...   (leave empty to keep the current token)")
        self.tg_chat = Gtk.Entry(placeholder_text="your chat id, e.g. 123456789")
        self.tg_result = label("", "small", wrap=True)
        self.tg_bot_name = ""
        check = Gtk.Button(label="Check token")
        check.connect("clicked", lambda *_: self.tg_check())
        self.open_bot = Gtk.Button(label="Open your bot", sensitive=False)
        self.open_bot.connect("clicked", lambda *_: Gtk.show_uri_on_window(self, f"https://t.me/{self.tg_bot_name}",
                                                                         Gdk.CURRENT_TIME))
        find = Gtk.Button(label="Find my chat")
        find.connect("clicked", lambda *_: self.tg_find())
        send = Gtk.Button(label="Send a test message")
        send.connect("clicked", lambda *_: self.tg_test())
        tsave = Gtk.Button(label="Save")
        tsave.get_style_context().add_class("suggested-action")
        tsave.connect("clicked", lambda *_: self.tg_save())
        tremove = Gtk.Button(label="Remove saved phone")
        tremove.connect("clicked", lambda *_: self.tg_save(remove=True))

        def step(n, text, *widgets):
            b = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin_top=6)
            b.pack_start(label(f"{n}.  {text}", wrap=True), False, False, 0)
            r = Gtk.Box(spacing=8, margin_start=22)
            for w in widgets:
                r.pack_start(w, isinstance(w, Gtk.Entry), isinstance(w, Gtk.Entry), 0)
            if widgets:
                b.pack_start(r, False, False, 0)
            return b

        end = Gtk.Box(spacing=8, margin_top=8)
        for b in (tsave, tremove):
            end.pack_start(b, False, False, 0)
        box.pack_start(card(
            label("Phone (Telegram)", "h2"),
            label("For \"hey, send this to my phone\", reminders and long builds. Free; you make your own bot, so "
                  "messages go only to you.", "muted", wrap=True),
            self.tg_status,
            step(1, "Open @BotFather in Telegram, send /newbot, and pick a name and a username ending in \"bot\". "
                    "It replies with a token.", link_button("Open @BotFather", "https://t.me/BotFather")),
            step(2, "Paste the token here and check it.", self.tg_token, check),
            step(3, "Open your bot, press Start or send it \"hi\", then find your chat.", self.open_bot, find),
            step(4, "Your chat id (found automatically, or type it: @userinfobot on Telegram shows it).", self.tg_chat),
            step(5, "Send a test message, then save.", send),
            end, self.tg_result), False, False, 0)

        # ---- receiving
        self.rx_switch = Gtk.Switch(valign=Gtk.Align.CENTER)
        self.rx_switch.set_active(self.app.cfg().get("phone", {}).get("receive", False))
        self.rx_switch.connect("notify::active", lambda *_: self.rx_save())
        self.rx_status = label("", wrap=True)
        self.rx_folder = Gtk.Entry(text=self.app.cfg().get("phone", {}).get("inbox", "~/Island Files"), hexpand=True)
        fsave = Gtk.Button(label="Save folder")
        fsave.connect("clicked", lambda *_: self.rx_save())
        fopen = Gtk.Button(label="Open folder")
        fopen.connect("clicked", lambda *_: self.app.open_inbox())
        head = Gtk.Box(spacing=12)
        head.pack_start(label("Receive from my phone", "h2"), True, True, 0)
        head.pack_end(self.rx_switch, False, False, 0)
        frow = Gtk.Box(spacing=8)
        frow.pack_start(self.rx_folder, True, True, 0)
        frow.pack_start(fsave, False, False, 0)
        frow.pack_start(fopen, False, False, 0)
        box.pack_start(card(
            head,
            label("Send your bot text, links, photos, videos, voice notes or files from your phone. They're saved in "
                  "this folder (Photos, Videos, Voice, Files and Messages.md), text and links are copied to your "
                  "clipboard, and you get a pop-up. Only messages from your own chat are accepted. Works even when "
                  "the microphone is off.", "muted", wrap=True),
            self.rx_status, frow,
            label("Needs a bot that only HeyIsland uses: Telegram lets one program receive per bot, so a bot shared "
                  "with another app (like an AI agent) is refused.", "small", "muted", wrap=True)), False, False, 0)
        self.connections_refresh()
        return scroll

    def connections_refresh(self):
        cfg = self.app.cfg()
        if hasattr(self, "rx_status"):
            rx = self.app.receiver
            colour = {"receiving": "#3fb950", "off": "#9aa3ad"}.get(rx.state, "#e5534b")
            self.rx_status.set_markup(f"<span foreground='{colour}'>● {GLib.markup_escape_text(rx.text)}</span>")
        for name, lab in (("GROQ_API_KEY", self.groq_status), ("TELEGRAM_BOT_TOKEN", self.tg_status)):
            value, src = settings.secret(name, cfg), settings.secret_source(name, cfg)
            if value:
                where = {"environment": "an environment variable", "secrets.env": "secrets.env"}.get(src, src)
                extra = ""
                if name == "TELEGRAM_BOT_TOKEN":
                    chat = settings.secret("TELEGRAM_CHAT_ID", cfg) or settings.secret("TELEGRAM_HOME_CHANNEL", cfg)
                    extra = "  ·  chat set" if chat else "  ·  no chat id yet"
                lab.set_markup(f"<span foreground='#3fb950'>✓ Connected</span>  ·  key …{GLib.markup_escape_text(value[-4:])} "
                               f"from {GLib.markup_escape_text(str(where))}{extra}")
            else:
                lab.set_markup("<span foreground='#e5534b'>✗ Not set up yet</span>")
        if not self.tg_chat.get_text():
            self.tg_chat.set_text(settings.secret("TELEGRAM_CHAT_ID", cfg) or settings.secret("TELEGRAM_HOME_CHANNEL", cfg) or "")

    def _key(self, entry, name):
        return entry.get_text().strip() or settings.secret(name, self.app.cfg()) or ""

    @staticmethod
    def _say(lab, ok, text):
        lab.set_markup(f"<span foreground='{'#3fb950' if ok else '#e5534b'}'>{GLib.markup_escape_text(text)}</span>")

    def _bg(self, lab, fn, args, done=None):
        lab.set_text("Checking…")

        def work():
            result = fn(*args)
            GLib.idle_add(lambda: (self._say(lab, result[0], result[1]), done and done(result)) and False)
        threading.Thread(target=work, daemon=True).start()

    # ---- Groq actions
    def groq_test(self):
        self._bg(self.groq_result, connect.groq_check, (self._key(self.groq_entry, "GROQ_API_KEY"),),
                 lambda r: r[0] and self.models_fill(available=r[2]))

    def groq_save(self, remove=False):
        key = self.groq_entry.get_text().strip()
        if remove:
            settings.set_secret("GROQ_API_KEY", "")
            self._say(self.groq_result, True, "Removed from secrets.env." + (
                " A key in another file is still used." if settings.secret("GROQ_API_KEY", self.app.cfg()) else ""))
            self.connections_refresh()
            return
        if not key:
            self._say(self.groq_result, False, "Paste a key first.")
            return

        def saved(r):
            if r[0]:
                settings.set_secret("GROQ_API_KEY", key)
                self.groq_entry.set_text("")
                self._say(self.groq_result, True, "Saved. HeyIsland uses it from your next command.")
                self.models_fill(available=r[2])
                self.connections_refresh()
                self.refresh()
        self._bg(self.groq_result, connect.groq_check, (key,), saved)

    # ---- models
    def models_fill(self, available=None, defaults=False):
        current = {**MODEL_DEFAULTS, **(self.app.cfg().get("models", {}) if not defaults else {})}
        if available is not None:
            self._available = available
        names = getattr(self, "_available", None) or sorted(set(MODEL_DEFAULTS.values()))
        for k, combo in self.model_boxes.items():
            combo.remove_all()
            for n in names:
                combo.append_text(n)
            combo.get_child().set_text(current.get(k, ""))
        if defaults:
            self.models_result.set_text("Free-plan defaults filled in. Press Save models to use them.")

    def models_save(self):
        chosen = {k: c.get_child().get_text().strip() for k, c in self.model_boxes.items()}
        if not all(chosen.values()):
            self._say(self.models_result, False, "Every model needs a name.")
            return
        known = getattr(self, "_available", None)
        unknown = [m for m in set(chosen.values()) if known and m not in known]
        cfg = self.app.cfg()
        cfg["models"] = chosen
        try:
            settings.save_config(cfg)
        except (ValueError, TypeError, OSError) as e:
            self._say(self.models_result, False, str(e))
            return
        self._say(self.models_result, not unknown, "Saved." + (f" Your key doesn't list: {', '.join(unknown)}."
                                                               if unknown else " HeyIsland uses them from your next command."))

    # ---- receiving
    def rx_save(self):
        if self.rx_switch.get_active() and self.tg_token.get_text().strip():
            self.tg_save()                        # a pasted but unsaved bot token: save it first
        cfg = self.app.cfg()
        phone = cfg.setdefault("phone", {})
        phone["receive"] = self.rx_switch.get_active()
        phone["inbox"] = self.rx_folder.get_text().strip() or "~/Island Files"
        try:
            settings.save_config(cfg)
        except (ValueError, TypeError, OSError) as e:
            self._say(self.tg_result, False, str(e))
            return
        self.app.restart_receiver()
        self.connections_refresh()

    # ---- Telegram actions
    def tg_check(self):
        def done(r):
            self.tg_bot_name = r[2]
            self.open_bot.set_sensitive(bool(r[0]))
            if r[0] and self.tg_token.get_text().strip():
                self._say(self.tg_result, True, r[1] + " Not saved yet: do steps 3 to 5 and press Save.")
        self._bg(self.tg_result, connect.telegram_bot, (self._key(self.tg_token, "TELEGRAM_BOT_TOKEN"),), done)

    def tg_find(self):
        self._bg(self.tg_result, connect.telegram_find_chat, (self._key(self.tg_token, "TELEGRAM_BOT_TOKEN"),),
                 lambda r: r[0] and self.tg_chat.set_text(r[2]))

    def tg_test(self):
        def done(r):
            if r[0] and self.tg_token.get_text().strip():
                self._say(self.tg_result, True, r[1] + " Now press Save to keep this bot.")
        self._bg(self.tg_result, connect.telegram_send,
                 (self._key(self.tg_token, "TELEGRAM_BOT_TOKEN"), self.tg_chat.get_text(),
                  "✅ HeyIsland is connected. \"Hey, send this to my phone\" will arrive here."), done)

    def tg_save(self, remove=False):
        if remove:
            settings.set_secret("TELEGRAM_BOT_TOKEN", "")
            settings.set_secret("TELEGRAM_CHAT_ID", "")
            self.tg_chat.set_text("")
            self._say(self.tg_result, True, "Removed from secrets.env.")
            self.connections_refresh()
            return
        token, chat = self.tg_token.get_text().strip(), self.tg_chat.get_text().strip()
        if not (token or settings.secret("TELEGRAM_BOT_TOKEN", self.app.cfg())):
            self._say(self.tg_result, False, "Paste the bot token first (step 2).")
            return
        if not re.fullmatch(r"-?\d{3,20}", chat):
            self._say(self.tg_result, False, "The chat id is a number. Use Find my chat (step 3).")
            return
        try:
            if token:
                settings.set_secret("TELEGRAM_BOT_TOKEN", token)
            settings.set_secret("TELEGRAM_CHAT_ID", chat)
        except ValueError as e:
            self._say(self.tg_result, False, str(e))
            return
        self.tg_token.set_text("")
        source = settings.secret_source("TELEGRAM_BOT_TOKEN", self.app.cfg())
        if not token and source not in ("secrets.env", "environment"):
            self._say(self.tg_result, False, f"Saved the chat id only: the token box was empty, so the bot is still the "
                                             f"one from {source}. Paste your new bot's token in step 2 and Save again.")
        else:
            self._say(self.tg_result, True, "Saved. \"Hey, send this to my phone\" works from your next command.")
        self.connections_refresh()
        self.refresh()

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
        has_groq = bool(settings.secret("GROQ_API_KEY", self.app.cfg()))
        self.setup_banner.set_visible(not has_groq)
        if not has_groq:
            self.setup_banner.show_all()
        self.status_title.set_text(titles[state])
        self.status_text.set_text(texts[state])
        icon = "heyisland.svg" if on else "heyisland-off.svg"
        self.status_icon.set_from_pixbuf(GdkPixbuf.Pixbuf.new_from_file_at_size(str(ICONS / icon), 64, 64))
        self.side_status.set_markup(f"<span foreground='{'#3fdc7f' if on else '#9aa3ad'}'>●</span> {titles[state]}")
        self.switch.handler_block(self.switch_handler)
        self.switch.set_active(on)
        self.switch.set_state(on)
        self.switch.handler_unblock(self.switch_handler)

        if self.stack.get_visible_child_name() == "home":         # pactl only when the mic card is visible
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
            st = settings.LOG.stat()
            stamp = (st.st_mtime_ns, st.st_size)
            if stamp != getattr(self, "_log_stamp", None):    # read the log again only when it changed
                self._log_stamp = stamp
                self.fill_history(control.parse_history(settings.LOG.read_text(errors="ignore")))
        except OSError:
            self.fill_history([])


class HeyIslandApp(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.window = None
        self.icon = None
        self.loading_until = 0
        self.receiver = phonelink.Receiver(on_item=lambda item: GLib.idle_add(self.on_received, item),
                                           on_state=lambda *_: GLib.idle_add(self.on_receiver_state),
                                           copy=self.copy_text)
        self._watched = None

    # ------------------------------------------------------------------ state
    def state(self):
        if control.engine_running():
            self.loading_until = 0
            return "on"
        if GLib.get_monotonic_time() < self.loading_until:
            return "starting"
        return "off"

    _cfg_cache = (None, {})

    @classmethod
    def cfg(cls):
        """The settings, read again only when config.toml changes (the window refreshes every 2 s)."""
        try:
            stamp = settings.CONFIG.stat().st_mtime_ns
        except OSError:
            stamp = None
        if stamp is None or stamp != cls._cfg_cache[0]:
            try:
                cls._cfg_cache = (stamp, settings.load_config())
            except Exception:
                return {}
        return cls._cfg_cache[1]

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
        self.restart_receiver()
        GLib.timeout_add_seconds(2, self.refresh)

    def do_command_line(self, cmd):
        args = cmd.get_arguments()[1:]
        welcomed = settings.CONF_DIR / "welcomed"
        if not welcomed.exists() and not settings.secret("GROQ_API_KEY", self.cfg()):
            welcomed.parent.mkdir(parents=True, exist_ok=True)
            welcomed.touch()                         # first run without keys: show the setup once
            self.show_window("connections")
            return 0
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
                 ("History", lambda *_: self.show_window("history")),
                 ("Island Files", lambda *_: self.open_inbox()), None,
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
        self.receiver.stop()
        was_on = settings.enabled()
        control.stop()
        settings.set_enabled(was_on)                 # quitting isn't "turn off": it comes back as it was at login
        self.release()
        self.quit()

    # ------------------------------------------------------------------ phone -> laptop
    def restart_receiver(self):
        cfg = self.cfg()
        self._watched = self._settings_times()
        self._wanted = phonelink.Receiver.wanted(cfg)
        self.receiver.start(cfg)

    @staticmethod
    def _settings_times():
        out = []
        for f in (settings.CONFIG, settings.SECRETS):
            try:
                out.append(f.stat().st_mtime)
            except OSError:
                out.append(0)
        return tuple(out)

    @staticmethod
    def copy_text(text):
        try:
            subprocess.run(["xclip", "-selection", "clipboard"], input=text.encode(), timeout=5)
        except (OSError, subprocess.TimeoutExpired):
            pass

    def open_inbox(self):
        box = phonelink.inbox(self.cfg())
        box.mkdir(parents=True, exist_ok=True)
        subprocess.Popen(["xdg-open", str(box)])

    def on_received(self, item):
        what = {"photo": "Photo", "video": "Video", "voice": "Voice note", "file": "File", "link": "Link",
                "text": "Message"}.get(item["kind"], "Something")
        body = item.get("name") or item.get("text", "")
        extra = "  (copied)" if item["kind"] in ("text", "link") else ""
        subprocess.Popen(["notify-send", "-i", str(ICONS / "heyisland.svg"), "-a", "HeyIsland",
                          f"📱 {what} from your phone", (body[:200] + extra).strip()])
        try:                                      # also in the island, if HeyIsland is on
            import json
            import socket
            s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
            s.sendto(json.dumps({"state": "answer", "title": f"From your phone  ·  {what}",
                                 "text": body[:600] + extra}).encode(), settings.SOCK)
        except OSError:
            pass
        return False

    def on_receiver_state(self):
        if self.window:
            self.window.connections_refresh()
        return False

    def refresh(self):
        if self._settings_times() != self._watched:      # settings or keys changed: follow them
            self._watched = self._settings_times()
            if phonelink.Receiver.wanted(self.cfg()) != getattr(self, "_wanted", None):
                self.restart_receiver()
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
