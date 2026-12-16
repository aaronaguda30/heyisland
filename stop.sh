#!/bin/sh
pkill -f "bin/python -u .*/heyisland[.]py" && echo "HeyIsland stopped" || echo "HeyIsland was not running"
pkill -f "python3 .*/heyisland/island[.]py" 2>/dev/null
exit 0
