#!/bin/bash
# The program inside "LabelPrint Studio.app": starts the app with the Python bundled in the app.
# Labels, settings and history are kept in ~/Library/Application Support/LabelPrintStudio/data,
# so replacing the app with a newer version never touches them.
RES="$(cd "$(dirname "$0")/../Resources" && pwd)"
LOGS="$HOME/Library/Logs/LabelPrintStudio"
mkdir -p "$LOGS"
exec "$RES/python/bin/python3" "$RES/run.py" "$@" >>"$LOGS/launcher.log" 2>&1
