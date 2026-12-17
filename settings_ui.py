#!/usr/bin/python3
"""HeyIsland settings window: every option as a text field, switch or list.

Open it from the tray menu, with "hey, open settings" ("hey, open git settings" jumps to a page), or:
    /usr/bin/python3 settings_ui.py [page]
Saving writes ~/.config/heyisland/config.toml (the old one is kept as config.toml.bak).
HeyIsland picks the change up on your next command.
"""
import copy
import subprocess
import sys
import tomllib
from pathlib import Path

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, Gtk  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import settings  # noqa: E402

TITLES = {
    "assistant": "About you", "secrets": "Keys", "browser": "Browser", "sites": "Websites", "apps": "Apps",
    "island": "Island", "routines": "Routines", "dev": "Dev commands", "app": "App helper", "git": "Git helper",
    "files": "Files", "clipboard": "Clipboard", "screen": "Screen", "page": "Web pages", "phone": "Phone",
}
HIDDEN = {"models"}                     # edited on the app's AI answers page
ORDER = ["assistant", "routines", "dev", "app", "git", "files", "clipboard", "screen", "page", "browser",
         "sites", "apps", "island", "phone", "secrets"]
MAP_HELP = "One per line:  name = value"
LIST_HELP = "One per line"
ROUTINE_FIELDS = {"say": [], "open_urls": [], "open_apps": [], "close_apps": [], "volume": 0,
                  "do_not_disturb": False, "pause_media": False, "project": ""}


def merged():
    example = tomllib.loads(settings.EXAMPLE.read_text())
    try:
        user = settings.load_config()
    except (OSError, tomllib.TOMLDecodeError):
        user = {}
    out = copy.deepcopy(example)
    for sec, val in user.items():
        if not isinstance(val, dict) or sec in ("sites", "apps", "routines"):
            out[sec] = val                       # your own lists replace the examples
            continue
        base = out.setdefault(sec, {})
        for k, v in val.items():
            base[k] = v                          # includes dev.commands: yours replace the examples
    order = [s for s in ORDER if s in out] + [s for s in out if s not in ORDER]
    return {s: out[s] for s in order}


def nice(key):
    words = key.replace("_", " ").capitalize()
    for a, b in (("Pr ", "PR "), ("urls", "URLs"), ("Url", "URL"), ("url", "URL")):
        words = words.replace(a, b)
    return words


class Field:
    """One setting: builds its widget and reads the value back."""

    def __init__(self, key, value, note=""):
        self.key, self.kind = key, type(value)
        if isinstance(value, bool):
            self.widget = Gtk.Switch(active=value, halign=Gtk.Align.START, valign=Gtk.Align.CENTER)
        elif isinstance(value, int):
            self.widget = Gtk.SpinButton.new_with_range(0, 100000, 1)
            self.widget.set_value(value)
            self.widget.set_halign(Gtk.Align.START)
        elif isinstance(value, float):
            self.widget = Gtk.SpinButton.new_with_range(0, 1000, 0.1)
            self.widget.set_digits(2)
            self.widget.set_value(value)
            self.widget.set_halign(Gtk.Align.START)
        elif isinstance(value, (list, dict)) or (isinstance(value, str) and (len(value) > 70 or "instructions" in key)):
            self.buffer = Gtk.TextBuffer()
            if isinstance(value, list):
                self.buffer.set_text("\n".join(str(x) for x in value))
                note = (note + "  ·  " if note else "") + LIST_HELP
            elif isinstance(value, dict):
                self.buffer.set_text("\n".join(f"{k} = {v}" for k, v in value.items()))
                note = (note + "  ·  " if note else "") + MAP_HELP
            else:
                self.buffer.set_text(value)
            view = Gtk.TextView(buffer=self.buffer, wrap_mode=Gtk.WrapMode.WORD_CHAR, top_margin=6, bottom_margin=6,
                                left_margin=8, right_margin=8)
            view.get_style_context().add_class("field")
            lines = max(2, min(8, (len(value) if isinstance(value, (list, dict)) else len(value) // 70 + 1)))
            self.widget = Gtk.ScrolledWindow(min_content_height=lines * 22 + 14, hexpand=True)
            self.widget.add(view)
        else:
            self.widget = Gtk.Entry(text=str(value), hexpand=True)
        self.note = note
        # the name a screen reader says: the label shown next to it, plus its note
        target = self.widget.get_child() if isinstance(self.widget, Gtk.ScrolledWindow) else self.widget
        target.get_accessible().set_name(nice(key))
        if note:
            target.get_accessible().set_description(note)

    def value(self):
        if self.kind is bool:
            return self.widget.get_active()
        if self.kind is int:
            return int(self.widget.get_value())
        if self.kind is float:
            return round(self.widget.get_value(), 3)
        if hasattr(self, "buffer"):
            b = self.buffer
            text = b.get_text(b.get_start_iter(), b.get_end_iter(), False)
            lines = [x.strip() for x in text.splitlines() if x.strip()]
            if self.kind is list:
                return lines
            if self.kind is dict:
                out = {}
                for line in lines:
                    if "=" not in line:
                        raise ValueError(f"{self.key}: \"{line}\" needs  name = value")
                    k, v = line.split("=", 1)
                    out[k.strip()] = v.strip()
                return out
            return text.strip()
        return self.widget.get_text()


class SettingsPanel(Gtk.Box):
    """All settings pages with a Save bar. Used by the HeyIsland app window and SettingsWindow."""

    def __init__(self, extra_buttons=()):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.notes, self.about = settings.example_notes()
        self.data = merged()
        self.fields = {}                        # (section, key) -> Field
        self.routine_fields = {}                # name -> {key: Field}

        css = Gtk.CssProvider()
        css.load_from_data(b"""
            .field { border: 1px solid alpha(currentColor, 0.25); border-radius: 6px; }
            .note { opacity: 0.65; font-size: 0.9em; }
            .about { opacity: 0.8; margin-bottom: 8px; }
            .page-title { font-size: 1.4em; font-weight: bold; }
        """)
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, hexpand=True, vexpand=True)
        side = Gtk.StackSidebar(stack=self.stack, width_request=170)
        for sec, val in self.data.items():
            if not isinstance(val, dict) or sec in HIDDEN:
                continue
            page = self.routines_page(val) if sec == "routines" else self.section_page(sec, val)
            self.stack.add_titled(page, sec, TITLES.get(sec, sec.replace("_", " ").capitalize()))

        self.status = Gtk.Label(xalign=0, hexpand=True)
        save = Gtk.Button(label="Save")
        save.get_style_context().add_class("suggested-action")
        save.connect("clicked", self.on_save)
        raw = Gtk.Button(label="Edit the file")
        raw.set_tooltip_text(str(settings.CONFIG))
        raw.connect("clicked", lambda *_: subprocess.Popen(["xdg-open", str(settings.CONFIG)]))
        bar = Gtk.Box(spacing=8, margin=10)
        for w in (self.status, raw, *extra_buttons, save):
            bar.pack_start(w, w is self.status, True, 0)

        body = Gtk.Box()
        body.pack_start(side, False, False, 0)
        body.pack_start(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL), False, False, 0)
        body.pack_start(self.stack, True, True, 0)
        self.pack_start(body, True, True, 0)
        self.pack_start(Gtk.Separator(), False, False, 0)
        self.pack_start(bar, False, False, 0)

    def show_page(self, want):
        want = (want or "").lower()
        for sec, title in TITLES.items():
            if want in (sec, title.lower(), title.lower().split()[0]) and self.stack.get_child_by_name(sec):
                self.stack.set_visible_child_name(sec)
                return True
        return False

    # ------------------------------------------------------------------ pages
    def _page(self, title, about):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, margin=18)
        box.pack_start(Gtk.Label(label=title, xalign=0, name="t"), False, False, 0)
        box.get_children()[0].get_style_context().add_class("page-title")
        if about:
            lab = Gtk.Label(label=about, xalign=0, wrap=True, max_width_chars=90)
            lab.get_style_context().add_class("about")
            box.pack_start(lab, False, False, 0)
        scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        scroll.add(box)
        return scroll, box

    def _grid(self, rows):
        grid = Gtk.Grid(column_spacing=14, row_spacing=4, margin_top=6)
        r = 0
        for label, field in rows:
            lab = Gtk.Label(label=label, xalign=1, yalign=0.5 if not hasattr(field, "buffer") else 0.1)
            grid.attach(lab, 0, r, 1, 1)
            grid.attach(field.widget, 1, r, 1, 1)
            r += 1
            if field.note:
                note = Gtk.Label(label=field.note, xalign=0, wrap=True, max_width_chars=80)
                note.get_style_context().add_class("note")
                grid.attach(note, 1, r, 1, 1)
                r += 1
            grid.attach(Gtk.Box(height_request=6), 1, r, 1, 1)
            r += 1
        return grid

    def section_page(self, sec, val):
        title = TITLES.get(sec, sec.capitalize())
        scroll, box = self._page(title, self.about.get(sec, ""))
        rows = []
        if sec in ("sites", "apps"):
            f = Field(sec, {k: str(v) for k, v in val.items()})
            self.fields[(sec, None)] = f
            rows.append(("Entries", f))
        else:
            for k, v in val.items():
                if isinstance(v, dict):
                    f = Field(k, {a: str(b) for a, b in v.items()}, self.notes.get((f"{sec}.{k}", ""), ""))
                    label = "Voice commands" if (sec, k) == ("dev", "commands") else k.replace("_", " ")
                    if (sec, k) == ("dev", "commands"):
                        f.note = "One per line:  what you say = shell command   ({tests} and {build} are detected)"
                else:
                    f = Field(k, v, self.notes.get((sec, k), ""))
                    label = nice(k)
                self.fields[(sec, k)] = f
                rows.append((label, f))
        box.pack_start(self._grid(rows), False, False, 0)
        return scroll

    def routines_page(self, routines):
        scroll, box = self._page("Routines", "Say a routine's name (\"hey, work mode\") to open your tabs and apps, "
                                             "close distractions, set the volume and Do Not Disturb.")
        self.routine_box = box
        for name, r in routines.items():
            self.add_routine(name, r)
        add = Gtk.Box(spacing=8, margin_top=10)
        self.new_name = Gtk.Entry(placeholder_text="new routine name, e.g. study")
        self.new_name.get_accessible().set_name("New routine name")
        btn = Gtk.Button(label="Add routine")
        btn.connect("clicked", self.on_add_routine)
        add.pack_start(self.new_name, False, False, 0)
        add.pack_start(btn, False, False, 0)
        box.pack_end(add, False, False, 0)
        return scroll

    def add_routine(self, name, r):
        frame = Gtk.Frame(label=f"  {name} mode  ", margin_top=10)
        inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, margin=10)
        values = {**ROUTINE_FIELDS, **r}
        fields = {k: Field(k, v) for k, v in values.items()}
        fields["say"].note = "Phrases that start it, one per line (\"<name> mode\" always works)"
        fields["open_urls"].note = "Web pages to open, one per line"
        fields["open_apps"].note = "Apps or commands to start, one per line"
        fields["close_apps"].note = "Window titles to close, one per line"
        fields["volume"].note = "0 = leave the volume as it is"
        fields["project"].note = "Dev project to switch to (optional)"
        inner.pack_start(self._grid([(nice(k), f) for k, f in fields.items()]), False, False, 0)
        remove = Gtk.Button(label=f"Remove {name}", halign=Gtk.Align.END)
        remove.connect("clicked", lambda *_: (self.routine_fields.pop(name, None), frame.destroy()))
        inner.pack_start(remove, False, False, 0)
        frame.add(inner)
        self.routine_box.pack_start(frame, False, False, 0)
        frame.show_all()
        self.routine_fields[name] = fields

    def on_add_routine(self, *_):
        name = "".join(c for c in self.new_name.get_text().strip().lower().replace(" ", "_") if c.isalnum() or c == "_")
        if not name or name in self.routine_fields:
            self.set_status("Give the routine a new, simple name.", error=True)
            return
        self.add_routine(name, {"say": [f"{name.replace('_', ' ')} mode"]})
        self.new_name.set_text("")

    # ------------------------------------------------------------------ save
    def collect(self):
        """Your current settings with the shown pages replaced (sections not shown here are kept)."""
        try:
            current = settings.load_config()
        except (OSError, tomllib.TOMLDecodeError):
            current = {}
        out = {s: v for s, v in current.items() if s in HIDDEN or s not in self.data}
        for (sec, key), f in self.fields.items():
            if key is None:
                out[sec] = f.value()
            else:
                out.setdefault(sec, {})[key] = f.value()
        out["routines"] = {}
        for name, fields in self.routine_fields.items():
            r = {k: f.value() for k, f in fields.items()}
            out["routines"][name] = {k: v for k, v in r.items() if v not in ("", [], 0, False) or k == "say"}
        order = [s for s in self.data if s in out] + [s for s in out if s not in self.data]
        return {s: out[s] for s in order}

    def on_save(self, *_):
        try:
            settings.save_config(self.collect())
        except (ValueError, TypeError, OSError) as e:
            self.set_status(str(e), error=True)
            return
        self.set_status("Saved. HeyIsland uses it from your next command.")

    def set_status(self, text, error=False):
        self.status.set_markup(f"<span foreground='{'#e5534b' if error else '#3fb950'}'>{text}</span>")


class SettingsWindow(Gtk.Window):
    """The settings on their own (the HeyIsland app shows the same panel as a page)."""

    def __init__(self):
        super().__init__(title="HeyIsland settings", default_width=860, default_height=640)
        self.set_icon_from_file(str(settings.HERE / "icons" / "heyisland.svg"))
        close = Gtk.Button(label="Close")
        close.connect("clicked", lambda *_: self.close())
        self.panel = SettingsPanel([close])
        self.add(self.panel)


def main():
    win = SettingsWindow()
    win.connect("destroy", Gtk.main_quit)
    win.show_all()
    if len(sys.argv) > 1:                       # e.g. "git" opens the Git helper page
        win.panel.show_page(sys.argv[1])
    Gtk.main()


if __name__ == "__main__":
    main()
