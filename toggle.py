#!/usr/bin/python3
"""Kept for old shortcuts and autostart entries.

    toggle.py --toggle   turn HeyIsland on or off with a beep (bound to Super+J)
    toggle.py            start the tray icon (same as app.py --hidden)
"""
import os
import sys

import control

if __name__ == "__main__":
    if "--toggle" in sys.argv:
        control.beep(control.toggle())
        control.ensure_app()
    else:
        os.execv("/usr/bin/python3", ["/usr/bin/python3", str(control.HERE / "app.py"), "--hidden"])
