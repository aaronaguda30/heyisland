#!/bin/sh
# HeyIsland installer: Python environment, models, settings, autostart and Super+J.
# Usage: ./install.sh            (safe to run again; it skips what is already done)
set -e
cd "$(dirname "$0")"
DIR="$PWD"
CONF="${XDG_CONFIG_HOME:-$HOME/.config}/heyisland"

say() { printf '\n\033[1m%s\033[0m\n' "$*"; }

say "1/6 Checking system tools"
missing=""
for t in xdotool wmctrl playerctl xclip scrot pactl notify-send; do
    command -v "$t" >/dev/null 2>&1 || missing="$missing $t"
done
/usr/bin/python3 -c "import gi; gi.require_version('Gtk','3.0'); gi.require_version('XApp','1.0')" 2>/dev/null \
    || missing="$missing gir1.2-xapp-1.0(python3-gi)"
ldconfig -p 2>/dev/null | grep -q libportaudio || missing="$missing libportaudio2"
if [ -n "$missing" ]; then
    echo "Missing:$missing"
    echo "On Debian/Ubuntu/Mint: sudo apt install xdotool wmctrl playerctl xclip scrot pulseaudio-utils libnotify-bin libportaudio2 python3-gi gir1.2-xapp-1.0"
    exit 1
fi
echo "ok"

say "2/6 Python environment (.venv, Python 3.12)"
if command -v uv >/dev/null 2>&1; then
    [ -x .venv/bin/python ] || uv venv -q --python 3.12 .venv
    uv pip install -q --python .venv/bin/python -r requirements.txt
    uv pip install -q --python .venv/bin/python --no-deps openwakeword==0.6.0
else
    [ -x .venv/bin/python ] || python3.12 -m venv .venv
    .venv/bin/pip install -q -r requirements.txt
    .venv/bin/pip install -q --no-deps openwakeword==0.6.0
fi
echo "ok"

say "3/6 Models (wake word, speech detector, Whisper base.en + small.en: about 650 MB)"
mkdir -p models
.venv/bin/python -c "
import openwakeword.utils as u
u.download_models(model_names=['hey_jarvis'], target_directory='models')
from faster_whisper import WhisperModel
for m in ('base.en', 'small.en'):
    WhisperModel(m, device='cpu', compute_type='int8', download_root='models/whisper')
print('ok')
"
rm -f models/*.tflite

say "4/6 Settings in $CONF"
mkdir -p "$CONF"
chmod 700 "$CONF"
[ -f "$CONF/config.toml" ] || cp config.example.toml "$CONF/config.toml"
if [ ! -f "$CONF/secrets.env" ]; then
    cat > "$CONF/secrets.env" <<'EOF'
# Private keys for HeyIsland. This file never leaves your computer.
GROQ_API_KEY=
TELEGRAM_BOT_TOKEN=
TELEGRAM_CHAT_ID=
EOF
fi
chmod 600 "$CONF/config.toml" "$CONF/secrets.env"
echo "Edit $CONF/secrets.env (keys) and $CONF/config.toml (routines, sites, projects)."

say "5/6 Start at login (tray icon)"
mkdir -p "$HOME/.config/autostart"
cat > "$HOME/.config/autostart/heyisland.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=HeyIsland
Comment=Voice assistant tray toggle (starts HeyIsland if it was left on)
Exec=sh -c "sleep 8; /usr/bin/python3 $DIR/toggle.py"
X-GNOME-Autostart-enabled=true
EOF
echo "ok"

say "6/6 Super+J shortcut (Xfce only)"
if command -v xfconf-query >/dev/null 2>&1; then
    if xfconf-query -c xfce4-keyboard-shortcuts -p "/commands/custom/<Super>j" >/dev/null 2>&1; then
        echo "Super+J is already taken; skipped. Bind '/usr/bin/python3 $DIR/toggle.py --toggle' yourself."
    else
        xfconf-query -c xfce4-keyboard-shortcuts -p "/commands/custom/<Super>j" -n -t string \
            -s "/usr/bin/python3 $DIR/toggle.py --toggle"
        echo "ok"
    fi
else
    echo "Not Xfce: bind '/usr/bin/python3 $DIR/toggle.py --toggle' to a key in your desktop's settings."
fi

say "Done. Start it now with:  /usr/bin/python3 $DIR/toggle.py &"
