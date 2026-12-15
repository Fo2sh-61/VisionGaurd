# Quickstart: check slice 1

Run everything from `E:\VG-nursery`. The worktree borrows `web\node_modules` through a junction. `mobile\node_modules` needs the same junction before you type-check the phone app.

## 1. Automatic checks

```powershell
python -m pytest engine                       # green; count = baseline − test_registration.py + new tests
cd web; npx.cmd tsc -b --force; cd ..         # clean
cd mobile; npx.cmd tsc -b --force; cd ..      # clean (phone still builds)
python -m pyflakes engine/vg engine/tools engine/tests
python tools/check_parity.py                  # green
```

## 2. By eye (Mohamed)

```powershell
.\dev.ps1 up -Clip -AllowSystemPython -DevSignIn admin    # Manager
.\dev.ps1 up -Clip -AllowSystemPython -DevSignIn it       # Teacher (after down)
```

| Scenario | Expected |
|---|---|
| Manager sidebar | Home, Rooms, Danger areas, Incidents, Pickup log, Staff attendance, People, Insights, Cameras · SYSTEM: System health, Settings. Nothing from the office. |
| Teacher sidebar | Home, Rooms, Danger areas, Pickup log, Cameras · SYSTEM: Settings |
| Teacher types `/attendance` or `/system` | Sent back to Home. The engine answers 403. |
| Sign-in page | No "create account" link |
| Accounts → Add account (Manager) | The account is created, and an audit row is written first |
| Home | Greeting with the real name. Staff on time is real; the other KPI tiles read "—" with "Not running yet". Rooms and Pickup cards show notices. Live cameras and Needs your attention are real. |
| Danger areas | Draw an area on the clip. Someone walks in: the card goes red, an entry is counted, and Acknowledge works for a Teacher. The Teacher sees no Add, Pause or Edit. |
| Staff attendance | Staff rows only. Excuse with a reason. Last week and Last month show the timesheet, with hours labelled "first to last seen". |
| Cameras | Chips All / Rooms / Danger areas / Pickup door / Staff entrance / No signal. A pickup camera reads "Not running yet". |
| System health | Danger areas and Staff attendance rows are real; Rooms and Pickup log read "Not running yet". Still 200 when the engine is degraded. |
| Settings (Manager) | Cards as designed. WhatsApp reads "Not connected yet". No Ask switch anywhere in VisionGuard. |
| Ask off in the developer app (owner's PC) | Ask disappears from the console for every role; Ask questions are refused. On again → it comes back. |
| Settings (Teacher) | Appearance and language only |
| Rooms / Incidents / Pickup log / Insights | Each opens one plain "not running yet" page |
| Arabic + dark | Every page above, once |

## 3. Jetson (only after Mohamed's OK)

Back up the deployed `engine/` and `web/dist`. Copy the build over SSH and restart the service. Then check that `/healthz` answers 200 and the console opens through the tunnel.
