# PC launchers for the Jetson (spec 034)

Files: `launch-jetson.ps1`, `tools/install-shortcut.ps1 -Jetson`. Icons: the dark plain mark
(`assets/brand/1-app/dark/windows/`) and the dark phone-shaped tile (`assets/visionguard-phone-tile-dark.ico`).

- **Starts nothing on the PC.** No engine, camera, model or dev server. It opens an Edge or Chrome
  app window (own profile in `%LOCALAPPDATA%\VisionGuard\jetson-window`), or the default browser if
  neither is installed.
- **Settings:** `%LOCALAPPDATA%\VisionGuard\jetson.json`
  `{ "address": "192.168.1.10", "port": 8000, "relayLink": "", "phoneLink": "" }`.
  Created with these defaults on first run, and it says so on screen.
- **Console icon:** asks `http://<address>:<port>/healthz` (2 s). Answers: opens the console and
  says "Using the site network". No answer and `relayLink` set: opens it, "Using the relay link".
  Neither: a plain dialog listing both tries with their reasons and where the address is saved.
  Never opens a blank page.
- **Mobile icon:** the Jetson does not serve the phone app, so it opens `phoneLink` (from the
  console's Settings > Remote access). Empty: the same dialog, saying it needs that link.
- **`-Check`:** same probing, prints the route and why, opens nothing. Exit 0 = a route, 1 = none.
- **Shortcuts:** `-Jetson` makes `VisionGuard Jetson.lnk`, `-Jetson -Mobile` makes
  `VisionGuard Jetson Mobile.lnk`; `-Remove` works with both. The two old shortcuts are made
  exactly as before. The installer's closing line ("Closing the window stops everything") is the
  old text and is also printed for the Jetson shortcuts.
- **Icons:** from the owner's icon pack (30 Nov 2026), installed by `python tools/install_brand_icons.py`:
  the Jetson shortcuts use the pack's dark variants so they differ at a glance from the ones that run
  the engine on this PC.
