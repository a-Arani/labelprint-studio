#!/bin/bash
# Stops every running part of LabelPrint Studio (server and app window, also of other copies or older versions),
# for example before deleting or replacing the app. Double-click it in Finder.
HERE="$(cd "$(dirname "$0")" && pwd)"
RES="$HERE/LabelPrint Studio.app/Contents/Resources"
if [ -x "$RES/python/bin/python3" ]; then
  PY="$RES/python/bin/python3"; RUN="$RES/run.py"
elif [ -f "$HERE/run.py" ]; then
  PY="$(command -v python3)"; RUN="$HERE/run.py"
else
  RES="/Applications/LabelPrint Studio.app/Contents/Resources"
  PY="$RES/python/bin/python3"; RUN="$RES/run.py"
fi
cd /tmp
"$PY" "$RUN" --stop
read -n 1 -s -r -p "Press any key to close this window..."
echo
