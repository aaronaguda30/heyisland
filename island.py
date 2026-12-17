#!/usr/bin/python3
"""HeyIsland pop-up: an island-shaped pill that grows out of the taskbar clock.

Runs with the system Python (it needs GTK). HeyIsland sends it one JSON message per
state change over a local Unix socket:
  {"state": "listening"}                         small pill, moving waveform
  {"state": "heard", "text": "open youtube"}     what HeyIsland understood
  {"state": "thinking", "text": "Searching..."}  dots while it works
  {"state": "done", "text": "Opening YouTube"}   green dot, closes by itself
  {"state": "fail", "text": "..."}               orange dot, closes by itself
  {"state": "answer", "title": q, "text": a}     expands with the answer
  {"state": "hide"}
Click the island to close it.
"""
import json
import math
import os
import socket
import subprocess
import time

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("PangoCairo", "1.0")
import cairo  # noqa: E402
from gi.repository import Gdk, GLib, Gtk, Pango, PangoCairo  # noqa: E402

import settings  # noqa: E402

SOCK = settings.SOCK
CANVAS_W, CANVAS_H = 480, 300
GAP = 6                      # space between island and taskbar
FONT = "Sans"


def panel_geometry():
    """(clock_center_x, panel_top_y) of the bottom XFCE panel, with safe fallbacks."""
    scr = Gdk.Screen.get_default()
    sw, sh = scr.get_width(), scr.get_height()
    top = sh - 33
    try:
        out = subprocess.run(["xwininfo", "-root", "-tree"], capture_output=True, text=True, timeout=3).stdout
        for line in out.splitlines():
            if '"xfce4-panel"' in line and "x" in line:
                geo = line.split(")")[-1].split()[0]          # e.g. 1920x33+0+0
                w, rest = geo.split("x")
                h = rest.split("+")[0]
                if int(w) > sw // 2 and int(h) < 100:
                    top = sh - int(h)
    except (OSError, ValueError, subprocess.SubprocessError, IndexError):
        pass
    try:
        offset = int(settings.load_config().get("island", {}).get("clock_offset_from_right", 78))
    except Exception:          # a broken config must not hide the island
        offset = 78
    return sw - offset, top, sw            # the clock's centre, measured from the right edge


class Island(Gtk.Window):
    def __init__(self):
        super().__init__(type=Gtk.WindowType.POPUP)
        self.set_app_paintable(True)
        self.set_visual(self.get_screen().get_rgba_visual())
        self.set_keep_above(True)
        self.set_accept_focus(False)
        self.set_type_hint(Gdk.WindowTypeHint.NOTIFICATION)
        self.set_size_request(CANVAS_W, CANVAS_H)
        cx, top, sw = panel_geometry()
        self.anchor_x = min(max(cx, 0), sw)          # clock x on screen
        self.win_x = min(sw - CANVAS_W, self.anchor_x - CANVAS_W // 2)
        self.move(self.win_x, top - CANVAS_H - GAP)
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
        self.connect("draw", self.on_draw)
        self.connect("button-press-event", lambda *a: self.set_state({"state": "hide"}))

        # animated values: current, velocity, target
        self.w = self.h = self.a = 0.0
        self.vw = self.vh = self.va = 0.0
        self.tw, self.th, self.ta = 60.0, 8.0, 0.0
        self.state, self.title, self.text = "hide", "", ""
        self.hide_at = None
        self.t0 = time.time()
        self.shown = False
        self.ticking = False                    # the 60 fps timer runs only while the island is on screen

    # ---------- state ----------
    def set_state(self, msg):
        if not self.ticking:
            self.ticking = True
            GLib.timeout_add(16, self.tick)
        st = msg.get("state", "hide")
        self.state = st
        self.title = msg.get("title", "")
        self.text = msg.get("text", "")
        self.hide_at = None
        if st == "hide":
            self.tw, self.th, self.ta = 60, 8, 0.0
            return
        if not self.shown:
            self.w, self.h, self.a = 60, 8, 0.0
            self.show_all()
            self.shown = True
        self.ta = 1.0
        if st == "listening":
            self.tw, self.th = 150, 36
            self.hide_at = time.time() + 8
        elif st in ("heard", "thinking", "done", "fail"):
            self.tw = min(380, 76 + 7.6 * len(self.text or " "))
            self.th = 36
            if st == "done":
                self.hide_at = time.time() + 1.8
            elif st == "fail":
                self.hide_at = time.time() + 3.0
            else:
                self.hide_at = time.time() + 30
        elif st == "answer":
            self.tw = 420
            self.th = min(CANVAS_H - 8, self.answer_height(420) + 16)
            words = len(self.text.split())
            self.hide_at = time.time() + min(25, 6 + words * 0.35)

    def answer_height(self, width):
        ctx = self.get_pango_context()
        lay = Pango.Layout.new(ctx)
        lay.set_font_description(Pango.FontDescription(f"{FONT} 11"))
        lay.set_width(int((width - 36) * Pango.SCALE))
        lay.set_wrap(Pango.WrapMode.WORD_CHAR)
        lay.set_text(self.text, -1)
        return 30 + lay.get_pixel_size()[1] + 12

    # ---------- animation ----------
    def tick(self):
        if self.hide_at and time.time() > self.hide_at:
            self.set_state({"state": "hide"})
        k, d = 0.16, 0.62                       # spring stiffness and damping
        for name in ("w", "h", "a"):
            cur, vel, tgt = getattr(self, name), getattr(self, "v" + name), getattr(self, "t" + name)
            vel = vel * d + (tgt - cur) * k
            setattr(self, name, cur + vel)
            setattr(self, "v" + name, vel)
        if self.shown:
            if self.state == "hide" and self.a < 0.03:
                self.hide()
                self.shown = False
            else:
                self.update_input_shape()
                self.queue_draw()
        if not self.shown:
            self.ticking = False                # hidden: stop waking the CPU until the next message
            return False
        return True

    def pill_rect(self):
        w, h = max(self.w, 10), max(self.h, 6)
        cx = self.anchor_x - self.win_x
        x = min(max(cx - w / 2, 4), CANVAS_W - w - 4)
        y = CANVAS_H - h
        return x, y, w, h

    def update_input_shape(self):
        x, y, w, h = self.pill_rect()
        region = cairo.Region(cairo.RectangleInt(int(x), int(y), int(w), int(h)))
        win = self.get_window()
        if win:
            win.input_shape_combine_region(region, 0, 0)

    # ---------- drawing ----------
    def on_draw(self, _w, cr):
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        a = max(0.0, min(1.0, self.a))
        if a <= 0.01:
            return
        x, y, w, h = self.pill_rect()
        r = min(h / 2, 22)
        # soft shadow, then the black pill
        for i, sa in ((6, 0.05), (3, 0.08)):
            self.rounded(cr, x - i, y - i + 2, w + 2 * i, h + 2 * i, r + i)
            cr.set_source_rgba(0, 0, 0, sa * a)
            cr.fill()
        self.rounded(cr, x, y, w, h, r)
        cr.set_source_rgba(0.02, 0.02, 0.03, 0.96 * a)
        cr.fill_preserve()
        cr.set_source_rgba(1, 1, 1, 0.08 * a)
        cr.set_line_width(1)
        cr.stroke()
        if w < 90 or h < 24:
            return
        cr.save()
        self.rounded(cr, x, y, w, h, r)
        cr.clip()
        t = time.time() - self.t0
        content = min(1.0, (w - 90) / 60) * a          # fade content in as it grows
        mid = y + h / 2
        if self.state == "listening":
            self.wave(cr, x + 22, mid, t, content)
            self.label(cr, "Listening", x + 70, mid, w - 84, 0.85 * content, 10.5)
        elif self.state == "heard":
            self.wave(cr, x + 22, mid, t, content, small=True)
            self.label(cr, self.text, x + 66, mid, w - 80, content, 10.5)
        elif self.state == "thinking":
            for i in range(3):
                p = 0.35 + 0.65 * (0.5 + 0.5 * math.sin(t * 6 - i * 0.8))
                cr.set_source_rgba(0.55, 0.75, 1.0, p * content)
                cr.arc(x + 20 + i * 10, mid, 3, 0, 2 * math.pi)
                cr.fill()
            self.label(cr, self.text or "Thinking", x + 58, mid, w - 72, 0.85 * content, 10.5)
        elif self.state in ("done", "fail"):
            col = (0.30, 0.85, 0.45) if self.state == "done" else (1.0, 0.62, 0.20)
            cr.set_source_rgba(*col, content)
            cr.arc(x + 22, mid, 5, 0, 2 * math.pi)
            cr.fill()
            self.label(cr, self.text, x + 40, mid, w - 54, content, 10.5)
        elif self.state == "answer" and h > 50:
            cr.set_source_rgba(0.55, 0.75, 1.0, content)
            cr.arc(x + 24, y + 22, 4, 0, 2 * math.pi)
            cr.fill()
            self.label(cr, self.title, x + 38, y + 22, w - 56, 0.55 * content, 9.5)
            self.paragraph(cr, self.text, x + 18, y + 38, w - 36, h - 46, content)
        cr.restore()

    @staticmethod
    def rounded(cr, x, y, w, h, r):
        cr.new_sub_path()
        cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
        cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
        cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
        cr.arc(x + r, y + r, r, math.pi, 1.5 * math.pi)
        cr.close_path()

    def wave(self, cr, x, mid, t, alpha, small=False):
        for i in range(5):
            amp = (0.35 + 0.65 * abs(math.sin(t * (5 + i) + i * 1.3))) * (7 if small else 10)
            cr.set_source_rgba(0.45 + 0.1 * i, 0.8, 1.0, alpha)
            cr.rectangle(x + i * 6 - 2, mid - amp, 3, amp * 2)
            cr.fill()

    def label(self, cr, text, x, mid, width, alpha, size):
        lay = PangoCairo.create_layout(cr)
        lay.set_font_description(Pango.FontDescription(f"{FONT} {size}"))
        lay.set_width(int(max(width, 10) * Pango.SCALE))
        lay.set_ellipsize(Pango.EllipsizeMode.END)
        lay.set_text(text, -1)
        _, th = lay.get_pixel_size()
        cr.move_to(x, mid - th / 2)
        cr.set_source_rgba(1, 1, 1, alpha)
        PangoCairo.show_layout(cr, lay)

    def paragraph(self, cr, text, x, y, width, height, alpha):
        lay = PangoCairo.create_layout(cr)
        lay.set_font_description(Pango.FontDescription(f"{FONT} 11"))
        lay.set_width(int(width * Pango.SCALE))
        lay.set_height(int(height * Pango.SCALE))
        lay.set_wrap(Pango.WrapMode.WORD_CHAR)
        lay.set_ellipsize(Pango.EllipsizeMode.END)
        lay.set_text(text, -1)
        cr.move_to(x, y)
        cr.set_source_rgba(1, 1, 1, 0.95 * alpha)
        PangoCairo.show_layout(cr, lay)


def main():
    island = Island()
    try:
        os.unlink(SOCK)
    except FileNotFoundError:
        pass
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    sock.bind(SOCK)
    os.chmod(SOCK, 0o600)

    def on_message(_src, _cond):
        try:
            island.set_state(json.loads(sock.recv(65536).decode("utf-8")))
        except (ValueError, OSError):
            pass
        return True

    GLib.io_add_watch(sock.fileno(), GLib.IO_IN, on_message)
    Gtk.main()


if __name__ == "__main__":
    main()
