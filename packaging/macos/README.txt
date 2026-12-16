LabelPrint Studio for macOS
Design and print labels on thermal printers (TSC / TSPL) and any printer added to your Mac. Free and multilingual.
Designed and developed by Amirhossein Arani - https://github.com/a-Arani/labelprint-studio

GETTING STARTED
  1. Drag "LabelPrint Studio.app" into your Applications folder.
  2. The first time, right-click (or Control-click) the app and choose "Open", then "Open" again.
     The app is not signed by Apple, so macOS asks once. If macOS still refuses, open Terminal and run:
       xattr -dr com.apple.quarantine "/Applications/LabelPrint Studio.app"
  3. The app opens in its own window using Google Chrome or Microsoft Edge (whichever is installed).
     Without either, it opens in your default browser (Safari).
  Nothing else needs to be installed; Python is included inside the app.

YOUR LABELS
  Labels, settings, history and backups are kept in
    ~/Library/Application Support/LabelPrintStudio/data
  ("..." > "Open data folder" shows it in Finder). Replacing the app with a newer version never touches it.
  Coming from Windows: copy the Windows "data" folder over this one (with the app closed).

STOPPING THE APP
  Closing the app window stops everything within a few seconds. To be sure nothing of the app is running,
  double-click "Stop LabelPrint Studio.command".

PRINTING ON A MAC
  First add the printer to the Mac: System Settings > Printers & Scanners > "+".
  - TSC (or other TSPL) printer over USB: add it with any driver; if macOS offers no TSC driver,
    choose "Generic PostScript Printer". In LabelPrint Studio choose "Direct (TSPL)": the labels are sent
    as raw TSPL and the driver is not used.
  - Any other printer: choose the driver method ("macOS driver") in the print window. LabelPrint Studio
    sends pages exactly the size of the label, unscaled.
  - Network printer with an IP address: choose "Network (IP)"; it does not need to be added to the Mac.
  After changing the roll in the printer, press "Calibrate sensor" in Printer control.

KEYBOARD
  ⌘S save   ⌘P print   ⌘Z undo   ⌘⇧Z or ⌘Y redo   ⌘D duplicate   ⌘C / ⌘V copy and paste
  ⌘-click to select several items   ⌘ + scroll to zoom

WHEN SOMETHING GOES WRONG
  Everything the app does is logged in the data folder's logs\app.log, and the launcher writes to
  ~/Library/Logs/LabelPrintStudio. "..." > "App logs" > "Create diagnostics file" saves a zip on the Desktop
  that you can attach to a bug report: https://github.com/a-Arani/labelprint-studio/issues

License: MIT (see LICENSE). Third-party components: see THIRD_PARTY_NOTICES.md.
