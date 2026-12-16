"""Every running part of LabelPrint Studio on this computer: servers of any installation or version, and app windows.

Used by `run.py --stop` (the "Stop LabelPrint Studio" file in the app folder) and by the launcher, which replaces
a server of another installation or version that holds its port. Windows reads its process list with PowerShell;
macOS and Linux with `ps`, `lsof` and signals.
"""
from __future__ import annotations

import json
import os
import re
import signal
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from . import meta

IS_WIN = sys.platform == "win32"
NO_WINDOW = 0x08000000 if IS_WIN else 0  # CREATE_NO_WINDOW: no console flashes up from the windowless app
PYTHONS = ("python.exe", "pythonw.exe")
BROWSERS = ("msedge.exe", "chrome.exe")
# macOS and Linux: the main process of each browser the app window may use (not their helper processes)
POSIX_BROWSERS = ("google chrome", "microsoft edge", "chromium", "brave browser", "chrome", "msedge",
                  "microsoft-edge", "google-chrome", "chromium-browser", "brave")
_POSIX_PYTHON = re.compile(r"^python(\d+(\.\d+)*)?w?$", re.I)


def _is_python(name: str) -> bool:
    return name in PYTHONS or bool(_POSIX_PYTHON.match(name))


def _is_browser(name: str) -> bool:
    return name in BROWSERS or name in POSIX_BROWSERS
_RUN_PY = re.compile(r'"([^"]*run\.py)"|(\S*run\.py)', re.I)


def is_install(folder: Path) -> bool:
    """A LabelPrint Studio folder of any version: run.py next to app/server.py and web/index.html."""
    return all((folder / p).is_file() for p in ("run.py", "app/server.py", "web/index.html"))


def _list() -> list[dict]:
    """Python and browser processes with their command lines (from Windows' process list)."""
    if not IS_WIN:
        return _list_posix()
    names = " or ".join(f"Name='{n}'" for n in PYTHONS + BROWSERS)
    ps = ("[Console]::OutputEncoding = [Text.Encoding]::UTF8; "
          f'Get-CimInstance Win32_Process -Filter "{names}" | '
          "Select-Object ProcessId, Name, ExecutablePath, CommandLine | ConvertTo-Json -Compress")
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], capture_output=True,
                             timeout=60, creationflags=NO_WINDOW).stdout.decode("utf-8", "replace").strip()
        rows = json.loads(out) if out else []
    except (OSError, ValueError, subprocess.SubprocessError):
        return []
    return rows if isinstance(rows, list) else [rows]


def _ps(fields: str) -> dict[int, str]:
    try:
        out = subprocess.run(["ps", "-axww", "-o", f"pid=,{fields}="], capture_output=True, timeout=30,
                             env={**os.environ, "LC_ALL": "C"}).stdout.decode("utf-8", "replace")
    except (OSError, subprocess.SubprocessError):
        return {}
    rows = {}
    for line in out.splitlines():
        pid, _, rest = line.strip().partition(" ")
        if pid.isdigit():
            rows[int(pid)] = rest.strip()
    return rows


def _list_posix() -> list[dict]:
    """The same rows as on Windows, from `ps` (macOS, Linux). Two calls, since paths may contain spaces."""
    comms, args, ppids = _ps("comm"), _ps("args"), _ps("ppid")
    rows = []
    for pid, comm in comms.items():
        exe = comm
        if sys.platform.startswith("linux"):  # comm is cut to 15 characters there; the real path is in /proc
            try:
                exe = os.readlink(f"/proc/{pid}/exe")
            except OSError:
                pass
        name = os.path.basename(exe).lower()
        if not (_is_python(name) or _is_browser(name)):
            continue
        rows.append({"ProcessId": pid, "Name": name, "ExecutablePath": exe, "CommandLine": args.get(pid, ""),
                     "ParentProcessId": int(ppids.get(pid) or 0)})
    return rows


def _script_path(cmd: str) -> Path | None:
    """macOS/Linux: `ps` does not quote arguments, so a run.py path with spaces is found by trying each "/"."""
    end = cmd.lower().rfind("run.py")
    while end >= 0:
        stop = end + len("run.py")
        for i in range(end):
            if cmd[i] == "/" and (i == 0 or cmd[i - 1] == " "):
                cand = Path(cmd[i:stop])
                if cand.is_file() and is_install(cand.parent):
                    return cand
        end = cmd.lower().rfind("run.py", 0, end)
    return None


def _install_of(row: dict) -> Path | None:
    """The installation a Python process runs: from the run.py on its command line, or its bundled python folder.
    A copy whose files were deleted while it ran still counts when its server answers as this app."""
    m = _RUN_PY.search(row.get("CommandLine") or "")
    if not m:
        return None
    script = Path(m.group(1) or m.group(2))
    if not IS_WIN and not script.is_absolute():
        script = _script_path(row.get("CommandLine") or "") or script
    exe = Path(row.get("ExecutablePath") or ".")
    # The bundled Python: python\python.exe on Windows, python/bin/python3 on macOS
    folders = ([script.parent] if script.is_absolute() else []) + [exe.parent.parent, exe.parent.parent.parent]
    for folder in folders:
        if is_install(folder):
            return folder.resolve()
    bundled = exe.parent if exe.parent.name.lower() == "python" else exe.parent.parent
    if bundled.name.lower() == "python" and _answers_as_app(int(row.get("ProcessId") or 0)):
        return bundled.parent
    return None


def _answers_as_app(pid: int) -> bool:
    """The process listens on a port where this app's server answers."""
    for port, owner in _listeners().items():
        if owner != pid:
            continue
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=2) as r:
                h = json.loads(r.read().decode("utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(h, dict) and str(h.get("name", "")).replace(" ", "").lower() in ("labelprintstudio", "labelstudio"):
            return True
    return False


def find(exclude: int | None = None) -> list[dict]:
    """[{pid, kind, install}]: kind "server" (with its installation folder), "window" (the app window's own browser
    profile) or "old-window" (an app window an older version opened in the user's normal browser)."""
    exclude = os.getpid() if exclude is None else exclude
    profile = f"\\{meta.APP_ID}\\browser".lower()
    found = []
    for row in _list():
        pid, name = int(row.get("ProcessId") or 0), (row.get("Name") or "").lower()
        cmd = (row.get("CommandLine") or "").lower()
        if pid == exclude:
            continue
        if _is_python(name):
            inst = _install_of(row)
            if inst:
                found.append({"pid": pid, "kind": "server", "install": str(inst)})
        elif _is_browser(name):
            if profile in cmd.replace("/", "\\"):
                found.append({"pid": pid, "kind": "window", "install": ""})
            elif "--app=http://127.0.0.1:" in cmd and "--type=" not in cmd and "--user-data-dir" not in cmd:
                found.append({"pid": pid, "kind": "old-window", "install": ""})
    return found


def stop(found: list[dict]) -> list[dict]:
    """End these processes and everything they started; returns the ones that were still running."""
    if not IS_WIN:
        return _stop_posix(found)
    done = []
    for p in found:
        try:
            r = subprocess.run(["taskkill", "/PID", str(p["pid"]), "/T", "/F"], capture_output=True, timeout=30,
                               creationflags=NO_WINDOW)
        except (OSError, subprocess.SubprocessError):
            continue
        if r.returncode == 0:
            done.append(p)
    return done


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    try:  # a finished child of this process is a zombie until it is waited for
        return os.waitpid(pid, os.WNOHANG) == (0, 0)
    except ChildProcessError:
        return True


def _stop_posix(found: list[dict]) -> list[dict]:
    """Like `taskkill /T /F`: the process and everything it started; asked politely first, then forced."""
    parents = {pid: int(pp) for pid, pp in _ps("ppid").items() if pp.isdigit()}

    def tree(pid: int) -> list[int]:
        kids = [c for c, pp in parents.items() if pp == pid]
        return [pid] + [d for k in kids for d in tree(k)]

    done = []
    for p in found:
        pids = tree(int(p["pid"]))
        for sig in (signal.SIGTERM, signal.SIGKILL):
            for pid in pids:
                try:
                    os.kill(pid, sig)
                except (ProcessLookupError, PermissionError):
                    pass
            for _ in range(30):
                if not _alive(pids[0]):
                    break
                time.sleep(0.1)
            if not _alive(pids[0]):
                done.append(p)
                break
    return done


def _listeners_posix() -> dict[int, int]:
    """macOS/Linux: listening TCP ports from `lsof` (lines "p<pid>" then "n<address>:<port>")."""
    try:
        out = subprocess.run(["lsof", "-nP", "-iTCP", "-sTCP:LISTEN", "-Fpn"], capture_output=True,
                             timeout=30).stdout.decode("utf-8", "replace")
    except (OSError, subprocess.SubprocessError):
        return {}
    found: dict[int, int] = {}
    pid = 0
    for line in out.splitlines():
        if line.startswith("p") and line[1:].isdigit():
            pid = int(line[1:])
        elif line.startswith("n") and pid:
            port = line.rsplit(":", 1)[-1]
            if port.isdigit():
                found.setdefault(int(port), pid)
    return found


def _listeners() -> dict[int, int]:
    """Local TCP ports being listened on, with the process listening on each."""
    if not IS_WIN:
        return _listeners_posix()
    try:
        out = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True, timeout=30,
                             creationflags=NO_WINDOW).stdout.decode("ascii", "replace")
    except (OSError, subprocess.SubprocessError):
        return {}
    found = {}
    for line in out.splitlines():
        parts = line.split()
        # Only a listening socket has no remote end (the state's name depends on the Windows language)
        if len(parts) >= 5 and parts[2] in ("0.0.0.0:0", "[::]:0") and parts[-1].isdigit():
            port = parts[1].rsplit(":", 1)[-1]
            if port.isdigit():
                found.setdefault(int(port), int(parts[-1]))
    return found


def listening_pid(port: int) -> int | None:
    """The process that listens on this local TCP port."""
    return _listeners().get(port)
