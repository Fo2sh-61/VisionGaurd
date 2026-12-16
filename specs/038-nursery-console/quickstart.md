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
.\dev.ps1 up -AllowSystemPython -DevSignIn admin    # Manager
.\dev.ps1 up -AllowSystemPython -DevSignIn it       # Teacher (after down)
```

The box starts empty. Add a real camera in Settings, Cameras & recorders ("Camera plugged into this box (USB)", number 0, for this PC's webcam). To keep this PC's own data untouched, use the throwaway empty box in `AGENTS.md` (How to work); it runs on port 8100 with `VG_CONFIG` and `VG_DATA_DIR`.

| Scenario | Expected |
|---|---|
| Manager sidebar | Home, Rooms, Danger areas, Incidents, Pickup log, Staff attendance, People, Insights, Cameras · SYSTEM: System health, Settings. Nothing from the office. |
| Teacher sidebar | Home, Rooms, Danger areas, Pickup log, Cameras · SYSTEM: Settings |
| Teacher types `/attendance` or `/system` | Sent back to Home. The engine answers 403. |
| Sign-in page | No "create account" link |
| Accounts → Add account (Manager) | The account is created, and an audit row is written first |
| Home | Greeting with the real name. Staff on time is real; the other KPI tiles read "—" with "Not running yet". The Pickup card shows today's real counts (slice 3); the Rooms card follows slice 2. Live cameras and Needs your attention are real. |
| Danger areas | Draw an area on a connected camera. Someone walks in: the card goes red, an entry is counted, and Acknowledge works for a Teacher. The Teacher sees no Add, Pause or Edit. |
| Staff attendance | Staff rows only. Excuse with a reason. Last week and Last month show the timesheet, with hours labelled "first to last seen". |
| Cameras | Chips All / Rooms / Danger areas / Pickup door / Staff entrance / No signal. A pickup camera is set to an arrival or pickup door in its source settings; with no door kind it reads "Not set. This door is not watched." |
| System health | Danger areas, Staff attendance and Pickup rows are real; "Pickup: adult or child engine" reads "Off · no model supplied". Still 200 when the engine is degraded. |
| Settings (Manager) | Cards as designed. WhatsApp reads "Not connected yet". No Ask switch anywhere in VisionGuard. |
| Ask off in the developer app (owner's PC) | Ask disappears from the console for every role; Ask questions are refused. On again → it comes back. |
| Settings (Teacher) | Appearance and language only |
| Incidents / Insights | Each opens one plain "not running yet" page |
| Arabic + dark | Every page above, once |

## 2b. Slice 3 (People and Pickup), by eye

Start the same way. Generated test data only: nothing here has been seen on a real door camera.

| Scenario | Expected |
|---|---|
| People (Manager) | Chips Staff / Children / Authorised adults. Add a child and an adult: no consent step. Open a person: profile panel. |
| Link an adult to a child | Pick the child; give an optional end date. Adults whose permission ends within 30 days show in the "ending soon" tile. |
| Remove a child | Face data, profile and links are erased. Old Pickup rows say "removed". |
| Cameras | Give a camera the `pickup` feature and a door kind. The arrival and pickup windows are in Settings. |
| Pickup log | One row per child. Result authorised, not authorised (with the reason) or not sure. A Teacher sees today only and can check a "not sure" row. |
| Unknown face with a child | Row reads "not sure", the picture is kept (Settings: 7 to 90 days, default 30), and no "unknown adult" alarm is shown. |
| Parent messages | Settings and the row say they are not connected yet. |

## 3. Jetson (only after Mohamed's OK)

Back up the deployed `engine/` and `web/dist`. Copy the build over SSH and restart the service. Then check that `/healthz` answers 200 and the console opens through the tunnel.
