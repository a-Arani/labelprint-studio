"""macOS (and Linux) support: printing through CUPS, the label PDF, finding the app's processes, fonts."""
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import fonts, printing, procs  # noqa: E402
from tests.test_printing import sample_page  # noqa: E402


class Done:
    def __init__(self, out="", code=0, err=""):
        self.stdout, self.stderr, self.returncode = out.encode(), err.encode(), code


def fake_cups(monkeypatch, outputs: dict, calls: list):
    def run(args, input=None, **kw):
        calls.append((args, input))
        key = " ".join(args[:2]) if args[0] != "lpoptions" else " ".join(a for a in args if a != args[2])
        return outputs.get(" ".join(args), outputs.get(key, Done()))
    monkeypatch.setattr(printing, "IS_CUPS", True)
    monkeypatch.setattr(printing.subprocess, "run", run)


def test_cups_printer_list(monkeypatch):
    calls = []
    fake_cups(monkeypatch, {
        "lpstat -e": Done("TSC_TE200\nOffice_Laser\n"),
        "lpstat -v": Done("device for TSC_TE200: usb://TSC/TE200?serial=1\ndevice for Office_Laser: ipp://10.0.0.5/ipp\n"),
        "lpstat -d": Done("system default destination: Office_Laser\n"),
        "lpoptions -p TSC_TE200": Done("printer-info='TSC TE200' printer-make-and-model='Generic PostScript Printer'"),
    }, calls)
    res = printing.list_printers()
    assert [p["name"] for p in res["printers"]] == ["TSC_TE200", "Office_Laser"]
    assert res["default"] == "Office_Laser"
    assert res["printers"][0]["port"].startswith("usb://") and res["printers"][0]["driver"] == "Generic PostScript Printer"
    assert printing.resolve_printer("TSC_TE200") == "TSC_TE200"


def test_cups_raw_tspl(monkeypatch):
    calls = []
    fake_cups(monkeypatch, {"lpstat -e": Done("TSC_TE200\n")}, calls)
    res = printing.print_pages([sample_page()], {"method": "tspl", "printer": "TSC_TE200"}, "My label")
    args, data = calls[-1]
    assert args[:3] == ["lp", "-d", "TSC_TE200"] and "raw" in args and "My label" in args
    assert data.startswith(b"SIZE ") and res["bytes"] == len(data)


def test_cups_error_is_reported(monkeypatch):
    calls = []
    fake_cups(monkeypatch, {"lpstat -e": Done("TSC\n"), "lp -d": Done(code=1, err="lp: The printer is not responding.")}, calls)
    try:
        printing.print_pages([sample_page()], {"method": "tspl", "printer": "TSC"})
    except printing.PrintError as ex:
        assert ex.code == "print.start_failed" and "not responding" in str(ex)
    else:
        raise AssertionError("no error")


def test_cups_driver_sends_a_label_sized_pdf(monkeypatch):
    calls, sent = [], {}

    def run(args, input=None, **kw):
        calls.append(args)
        if args[0] == "lp":
            sent["pdf"] = Path(args[-1]).read_bytes()
        return Done("Office_Laser\n" if args[:2] == ["lpstat", "-e"] else "")
    monkeypatch.setattr(printing, "IS_CUPS", True)
    monkeypatch.setattr(printing.subprocess, "run", run)
    pg = sample_page(812, 406)  # 100 x 50 mm at 203 dpi
    res = printing.print_pages([pg], {"method": "driver", "printer": "Office_Laser", "dpi": 203})
    lp = next(a for a in calls if a[0] == "lp")
    assert "media=Custom.101.60x50.80mm" in lp or any(a.startswith("media=Custom.") for a in lp)
    assert res["pages"] == 2 and sent["pdf"].startswith(b"%PDF") and sent["pdf"].rstrip().endswith(b"%%EOF")
    assert not Path(lp[-1]).exists()  # the temporary file is removed


def test_label_pdf_structure():
    pg = sample_page(203, 80)
    pdf = printing.label_pdf([pg], 203)
    assert pdf.count(b"/Type /Page ") == 2                      # one page per copy
    assert b"/MediaBox [0 0 72.0000 28.3744]" in pdf             # 1 inch wide at 203 dpi
    start = pdf.index(b"stream\n") + len(b"stream\n")
    assert zlib.decompress(pdf[start:pdf.index(b"\nendstream")]) == pg["bits"]
    # the cross-reference table points at every object
    xref = int(pdf.rsplit(b"startxref\n", 1)[1].split(b"\n")[0])
    offsets = [int(ln[:10]) for ln in pdf[xref:].split(b"\n")[3:] if ln[10:16] == b" 00000"]
    assert all(pdf[o:].split(b" ", 1)[0].isdigit() and b" 0 obj" in pdf[o:o + 20] for o in offsets)


def test_cups_resolution(monkeypatch):
    fake_cups(monkeypatch, {"lpoptions -p -l": Done("PageSize/Media Size: w288h432 *Custom\nResolution/Resolution: 203dpi *300dpi\n")}, [])
    assert printing.printer_caps("TSC") == {"dpiX": 300, "dpiY": 300}


def test_mac_processes_are_found(monkeypatch):
    """The packaged app: Python inside "LabelPrint Studio.app" (a path with spaces, unquoted by ps), and Chrome."""
    tmp = Path(tempfile.mkdtemp())
    res = tmp / "Applications" / "LabelPrint Studio.app" / "Contents" / "Resources"
    for p in ("run.py", "app/server.py", "web/index.html", "python/bin/python3.12"):
        (res / p).parent.mkdir(parents=True, exist_ok=True)
        (res / p).write_text("", encoding="utf-8")
    profile = "/Users/a/Library/Application Support/LabelPrintStudio/browser"
    rows = [
        {"ProcessId": 31, "Name": "python3.12", "ExecutablePath": str(res / "python/bin/python3.12"),
         "CommandLine": f"{res / 'python/bin/python3'} {res / 'run.py'}"},
        {"ProcessId": 32, "Name": "google chrome", "ExecutablePath": "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
         "CommandLine": f"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome --app=http://127.0.0.1:8803/ --user-data-dir={profile}"},
        {"ProcessId": 33, "Name": "google chrome", "ExecutablePath": "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
         "CommandLine": "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"},
    ]
    monkeypatch.setattr(procs, "IS_WIN", False)
    monkeypatch.setattr(procs, "_list", lambda: rows)
    found = {p["pid"]: p for p in procs.find(exclude=1)}
    assert sorted(found) == [31, 32]
    assert found[31]["kind"] == "server" and found[31]["install"] == str(res.resolve())
    assert found[32]["kind"] == "window"


def test_lsof_listeners(monkeypatch):
    out = "p501\nn127.0.0.1:8803\np777\nn*:631\nn[::1]:631\n"
    monkeypatch.setattr(procs, "IS_WIN", False)
    monkeypatch.setattr(procs.subprocess, "run", lambda *a, **kw: Done(out))
    assert procs.listening_pid(8803) == 501 and procs.listening_pid(631) == 777 and procs.listening_pid(9) is None


def test_real_process_is_found_and_stopped_posix():
    if sys.platform == "win32":
        return
    folder = Path(tempfile.mkdtemp()) / "copy with space"
    for p in ("app/server.py", "web/index.html"):
        (folder / p).parent.mkdir(parents=True, exist_ok=True)
        (folder / p).write_text("", encoding="utf-8")
    (folder / "run.py").write_text("import time\ntime.sleep(60)\n", encoding="utf-8")
    p = subprocess.Popen([sys.executable, str(folder / "run.py")])
    try:
        mine = [f for f in procs.find() if f["pid"] == p.pid]
        assert mine and mine[0]["kind"] == "server" and mine[0]["install"] == str(folder.resolve())
        assert procs.stop(mine) == mine
        assert p.wait(10) is not None
    finally:
        if p.poll() is None:
            p.kill()


def test_fonts_are_found_outside_windows():
    if sys.platform == "win32":
        return
    dirs = fonts.MAC_FONT_DIRS if sys.platform == "darwin" else fonts.LINUX_FONT_DIRS
    if not any(Path(d).is_dir() for d in dirs):
        return
    assert fonts.list_fonts(refresh=True)


def test_data_folder_outside_an_app_bundle():
    import run
    assert run.user_dir().name == "LabelPrintStudio"
    if sys.platform == "darwin":
        assert "Library/Application Support" in str(run.user_dir())
