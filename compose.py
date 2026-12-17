#!/usr/bin/python3
"""A small box to type a message for your phone, and attach files if you like.

"hey, send a message to my phone" opens it. Prints {"text": ..., "files": [...]} as JSON when you press
Send, and nothing when you cancel. Runs on the system Python (GTK).
"""
import argparse
import json
from pathlib import Path

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, GLib, Gtk  # noqa: E402

ICON = Path(__file__).resolve().parent / "icons" / "heyisland.svg"


class Compose(Gtk.Window):
    def __init__(self, text=""):
        super().__init__(title="Send to your phone")
        self.result, self.files = None, []
        self.set_default_size(480, 260)
        self.set_position(Gtk.WindowPosition.CENTER)
        self.set_keep_above(True)
        if ICON.exists():
            self.set_icon_from_file(str(ICON))
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, margin=14)
        box.pack_start(Gtk.Label(label="Type your message. Ctrl+Enter sends it, Esc closes.", xalign=0), False, False, 0)
        self.view = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD_CHAR, left_margin=6, right_margin=6, top_margin=6)
        self.view.get_buffer().set_text(text)
        scroll = Gtk.ScrolledWindow(shadow_type=Gtk.ShadowType.IN)
        scroll.add(self.view)
        box.pack_start(scroll, True, True, 0)
        self.attached = Gtk.Label(xalign=0, wrap=True)
        box.pack_start(self.attached, False, False, 0)
        row = Gtk.Box(spacing=8)
        attach = Gtk.Button(label="Attach files…")
        attach.connect("clicked", self.attach)
        cancel = Gtk.Button(label="Cancel")
        cancel.connect("clicked", lambda *_: self.destroy())
        send = Gtk.Button(label="Send")
        send.get_style_context().add_class("suggested-action")
        send.connect("clicked", self.send)
        row.pack_start(attach, False, False, 0)
        row.pack_end(send, False, False, 0)
        row.pack_end(cancel, False, False, 0)
        box.pack_start(row, False, False, 0)
        self.add(box)
        self.connect("key-press-event", self.on_key)

    def on_key(self, _w, ev):
        if ev.keyval == Gdk.KEY_Escape:
            self.destroy()
            return True
        if ev.keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter) and ev.state & Gdk.ModifierType.CONTROL_MASK:
            self.send()
            return True
        return False

    def attach(self, *_):
        dlg = Gtk.FileChooserDialog(title="Attach files", parent=self, action=Gtk.FileChooserAction.OPEN)
        dlg.add_buttons("Cancel", Gtk.ResponseType.CANCEL, "Attach", Gtk.ResponseType.OK)
        dlg.set_select_multiple(True)
        dlg.set_current_folder(str(Path.home()))
        if dlg.run() == Gtk.ResponseType.OK:
            self.files += [f for f in dlg.get_filenames() if f not in self.files and Path(f).is_file()]
            names = ", ".join(Path(f).name for f in self.files)
            self.attached.set_text(f"📎 {len(self.files)} file{'s' if len(self.files) > 1 else ''}: {names}")
        dlg.destroy()

    def send(self, *_):
        buf = self.view.get_buffer()
        text = buf.get_text(buf.get_start_iter(), buf.get_end_iter(), False).strip()
        if not text and not self.files:
            return
        self.result = {"text": text, "files": self.files}
        self.destroy()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--text", default="")
    args = ap.parse_args()
    win = Compose(args.text)
    win.connect("destroy", Gtk.main_quit)
    win.show_all()
    GLib.timeout_add(150, lambda: win.present_with_time(Gdk.CURRENT_TIME) or win.view.grab_focus() or False)
    Gtk.main()
    if win.result:
        print(json.dumps(win.result))


if __name__ == "__main__":
    main()
