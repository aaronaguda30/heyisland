#!/bin/sh
# Start HeyIsland once. The log stays on this computer: ~/.config/heyisland/heyisland.log
cd "$(dirname "$0")" || exit 1
pgrep -f "bin/python -u .*/heyisland[.]py" >/dev/null && { echo "HeyIsland is already running"; exit 0; }
umask 077
CONF="${XDG_CONFIG_HOME:-$HOME/.config}/heyisland"
mkdir -p "$CONF"
export DISPLAY="${DISPLAY:-:0}"
nohup .venv/bin/python -u "$PWD/heyisland.py" > "$CONF/heyisland.log" 2>&1 &
echo "HeyIsland started"
