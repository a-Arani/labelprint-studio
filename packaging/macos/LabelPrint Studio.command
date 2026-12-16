#!/bin/bash
# Run LabelPrint Studio straight from the source folder on a Mac (double-click in Finder, or run in Terminal).
# Needs Python 3.10 or newer (python.org or Homebrew); the Python that comes with Apple's developer tools (3.9)
# is too old. The packaged "LabelPrint Studio.app" has its own Python and needs nothing.
cd "$(dirname "$0")"
[ -f run.py ] || cd ../..          # also works when run from packaging/macos
for PY in python3.13 python3.12 python3.11 python3.10 python3; do
  if command -v "$PY" >/dev/null 2>&1 && "$PY" -c 'import sys; sys.exit(sys.version_info < (3, 10))'; then
    exec "$PY" run.py "$@"
  fi
done
echo "LabelPrint Studio needs Python 3.10 or newer."
echo "Install it from https://www.python.org/downloads/macos/ (or: brew install python), then try again."
read -n 1 -s -r -p "Press any key to close this window..."
echo
