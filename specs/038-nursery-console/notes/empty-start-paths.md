# Empty start: start paths and the first-run experience (read-only map, 16 Dec 2026, at b689680)

Scope: every way VG is started, every place that tells a person or an agent to use `-Clip` / `-Mock`, and what a
fresh box (empty `engine.yaml`, empty database, no accounts) shows on every console page and phone page.
Product code was not edited. The first-run results below are **measured**, not guessed: a scratch copy of
`engine/` + `models/` (outside the repo, in the session scratchpad) with `areas: {}`, `cameras: []`, `zones: []`
appended to its `engine.yaml` (last key wins in PyYAML), started in-process with `TestClient` through the real
lifespan, signed in as a freshly created admin, and every GET route with no path parameter was called. The repo's
own `engine/data` was never touched (the scratch copy has its own).

## 1. Start paths, and how -Clip / -Mock are built

### dev.ps1 (551 lines)

| What | Where | Notes |
|---|---|---|
| Sub-commands `up down doctor engine web mobile test help` | dev.ps1:24 (`ValidateSet`) | |
| `-Mobile` | dev.ps1:29 | phone app on 5174, same engine |
| `-Mock` | dev.ps1:32 (param); 317-322 (sets `$env:VG_MOCK='1'`, else removes it) | header doc at 7; help text at 527 |
| `-Clip` | dev.ps1:36 (param); 333-338 (sets `$env:VG_CAMERAS='cam-clip'`, else removes it) | header doc at 8; help text at 528 |
| `-AllowSystemPython` | dev.ps1:39; `Get-Python` 75-95 | the refusal message at 93 literally says `.\dev.ps1 up -Mock -AllowSystemPython` |
| `-DevSignIn admin\|it` (stays) | dev.ps1:44 (param); 326-331 sets `VG_DEV_SIGNIN`; 421 clears it in `finally` | fence in `engine/vg/auth/dev_signin.py`; it does not depend on -Clip/-Mock |
| `up` = engine job (`python engine\tools\serve.py`) + `npm run dev` in `web/` (+ `mobile/` with -Mobile) | dev.ps1:307-380 | |
| `Clear-Ports` kills whatever owns **8000, 5173, 5174** before and after every `up`/`down` | dev.ps1:111-136 | a by-eye check on other ports is not possible through dev.ps1 (ports are `$ApiPort/$WebPort/$MobilePort` constants at 48-50) |
| `doctor` | dev.ps1:140-300 | reads `engine.yaml` through `vg.config.load()`; prints `CAM` lines (none when empty - there is no "0 cameras" line and no hint); the enrolment check opens the **hard-coded** `engine/data/visionguard.db` (264), "no person table yet" is only a warning on a fresh DB |
| `test` = pytest + pyflakes + **smoke** + tsc x2 + parity + fixtures | dev.ps1:466-520; smoke at 489-493 | comment at 489 says smoke runs under `VG_MOCK` |

How the two flags work in the engine:

- `VG_MOCK=1`: `engine/vg/api/app.py:376` (`if cfg is not None and os.getenv("VG_MOCK") != "1":` guards the whole
  live bring-up, app.py:376-838); otherwise the module default `_store = MockStore()` (app.py:224) is what serves.
  Also referenced at app.py:276 (docstring), app.py:840 (log "serving mock fixtures (VG_MOCK=1 or no config)"),
  live.py:5108 (docstring), store.py:464 (comment), `engine/tools/smoke.py:16,92,99`.
- **A second, silent route into fixtures: config failure.** app.py:281-290 - if `vgconfig.load()` raises, the lifespan logs
  "config failed to load, serving fixtures" and sets `app.state.config = None`; with `cfg is None` the same
  `MockStore()` serves (app.py:224, 840). `serve.py:59-64` also swallows a `ConfigError` and starts anyway. Removing
  only `VG_MOCK` leaves this door open.
- `-Clip` = `VG_CAMERAS=cam-clip`, read by `config._apply_camera_override` (config.py:1712-1739, called at 1759;
  docstring at 1715 names `dev.ps1 up -Clip`). It flips `enabled` so only the named ids run. Unknown id is a
  `ConfigError`. With no clip camera this whole function has no caller that needs it (no test or tool sets
  `VG_CAMERAS`; checked by grep over `engine/tests` and `engine/tools`). `engine.yaml` camera `cam-clip` is
  `source: file:engine/data/footage/walk-through_cam-laptop_20260805-121705.mp4`, `enabled: false` (engine.yaml:566-578).
  The footage lives in `engine/data/`, which `.gitignore:37` excludes: it is **not in git** and is on this PC only.

### launch.ps1 (299 lines) - the double-click path

- Params `-Clip -Mock -Mobile -NoBrowser` at launch.ps1:33-36; usage text at 23-24 and 248 (comment mentions `-Mock`).
- It only forwards: `& dev.ps1 up -Clip:$Clip -Mock:$Mock -Mobile:$Mobile -AllowSystemPython:$system` (264).
  Removing the two params and the two forwarded switches is the whole change here.
- The shortcuts never pass -Clip/-Mock: `tools/install-shortcut.ps1` only sets `$Flags=' -Mobile'` (lines 39, 58, 69)
  and builds `-File "<launcher>"$Flags` (110). **Nothing to change in install-shortcut.ps1 or in any installed .lnk.**
  `launch-dev-console.ps1` and `launch-jetson.ps1` contain no -Clip / -Mock.

### launch.sh (171 lines) - Ubuntu / Jetson

- `--clip` / `--mock` at launch.sh:8-9 (usage), 32-33 (vars), 37-38 (parse), 84-89 (the "already running, cannot be
  started with --clip or --mock" refusal), 105 (`VG_MOCK=1`), 106 (`VG_CAMERAS=cam-clip`). The `-h` handler prints
  lines 2-15 of the file (line 40), so the usage text moves with the edit.
- `tools/install-shortcut.sh` has no clip/mock flags (it points at `launch.sh` with no args; checked lines 8, 46).
- The Jetson keeps its own `engine.yaml`: `tools/deploy-to-jetson.ps1:34` excludes `engine/engine.yaml` and
  `tools/vg-helper.sh:32` excludes it from the pull. **Emptying the repo's `engine.yaml` cannot reach the Jetson**; a new
  install gets the repo copy.

### .claude/launch.json

Not present in `E:\VG-nursery` (`.claude/` holds only `skills/`). It is git-excluded (`E:/VisionGuard/.git/info/exclude`
line 9) and memory says `preview_start` reads the **main** checkout's file. That file lives under `E:\VisionGuard`, which
this task may not touch, so its content was not read. Whoever owns the main checkout must check it for `-Clip` / `-Mock`
arguments (they would break the day the switches go).

### CI

`.github/workflows/ci.yml` ~93-96: "strict-mode smoke start" runs `python engine/tools/smoke.py`, which sets
`VG_MOCK=1` and `VG_STRICT=1` (smoke.py:92) and boots `serve.py` on port 8099. Comment says "No camera, no model weights, no
GPU". **This is the one start path that cannot simply drop VG_MOCK** - see section 5.

## 2. Text that tells people / agents to use -Clip / -Mock (all must change)

| File:line | Text |
|---|---|
| AGENTS.md:57 | table row "`engine/vg/api/store.py` - `MockStore` - the fixtures" |
| AGENTS.md:124-125 | `.\dev.ps1 up -Mock # UI work ...` / `.\dev.ps1 up -Clip # pipeline work ...` |
| AGENTS.md:139 | "`-Clip`, `-Mock`, `-Mobile` and `-NoBrowser` pass through" (launcher paragraph) |
| AGENTS.md:151 | `./launch.sh --clip # the labelled recording; --mock for fixtures` |
| AGENTS.md:171 ("Debug against the recorded clip, not the webcam...") | the "How to work" bullet that names the clip as the default debugging camera |
| AGENTS.md:185 | "Verify your own work" item 4: ``For anything touching the pipeline: `.\dev.ps1 up -Clip` and confirm the behaviour on the recorded clip`` |
| STATUS.md:23, 33, 36 | table rows that say anything timed "against `-Clip`", "cam-laptop" as the gate-1 camera |
| STATUS.md:249, 291, 294 | "site camera through `--clip` would replace the lot"; "`cam-laptop` lists `attendance, counting, intrusion...`"; "Under `-Clip` it is zero cameras" |
| STATUS.md:362-363 | the "Run it" block: `.\dev.ps1 up -Mock` / `.\dev.ps1 up -Clip` |
| README.md:20-21 | same two commands |
| docs/MANUAL-TEST.md:6, 43, 93 | whole manual test is written around "the recorded clip", `.\dev.ps1 up -Clip` |
| docs/box-acceptance-test.md:12 | "Record what the laptop sees on the labelled clip" (and :52 uses a `nvr-ch1-sub.mp4` file with `benchmark.py --clip` - a benchmark argument, not the camera) |
| engine/README.md:75 | `record.py --camera cam-laptop ...` |
| engine/engine.yaml:~499-608 | long comments on cam-laptop / cam-clip / cam-rtsp-1 ("Turn it on with `.\dev.ps1 up -Clip`") |
| specs/038-nursery-console/quickstart.md:18-19 | `.\dev.ps1 up -Clip -AllowSystemPython -DevSignIn admin` / `... it` - the two commands the owner is told to run for every slice's by-eye check |
| specs/038-nursery-console/tasks.md:199 (T028), plan.md:135 | "By eye ... `up -Clip`" |
| docs/archive/**, specs/003..025/** | history only (AGENTS.md: never plan from archive); leave alone |

`.claude/skills/`, `.agents/` were not scanned for these strings (not start paths).

## 3. What a FRESH box does (measured)

Setup: empty `cameras/zones/areas`, no database file, no `.env`, models present, `VG_MOCK` unset.

### Startup log (INFO)

```
loaded config for  (0 cameras)
WARNING no accounts exist yet - nobody can sign in. Create the first administrator with: python engine/tools/create_user.py
0 camera(s): 0 from engine.yaml, 0 added since
registry started with 0 camera(s)
enrolment ready - 0 enrolled, 0 faces (sface-2021dec)
no camera is enabled; not loading person detection
no camera has the 'track' feature; tracking is off
no camera has 'intrusion' yet; restricted areas wait for a zone
pickup: no cameras assigned, not starting a thread yet
no camera has the 'attendance' feature or `faces: true`; identity recognition is off
CRITICAL FACE RECOGNITION IS NOT RUNNING - attendance, the people directory and the live boxes are DEMO FIXTURES, not real data. Reason: no camera has the 'attendance' feature
```

The CRITICAL line (app.py:832-838) is **untrue on an empty box** (nothing is a fixture) and fires on every empty start,
because `store.recognition_live` (live.py:491) needs a gallery AND a sighting store, and `_start_recognition` returns
`(None, None, None, None)` when no enabled camera has `faces`/`attendance` (app.py:1113-1116). Reword or condition it.

### Endpoints (no fixture value seen anywhere in the list below)

`/site` -> `{"name":"","camerasOnline":0,"camerasTotal":0,"places":[],"areas":[]}`; `/cameras` `[]`; `/cameras/wall` `{"cameras":[],...}`;
`/sources` `[]`; `/zones` `[]`; `/rooms` `[]`; `/stations` `[]`; `/pickups` `[]` and `/pickups/summary` all zero; `/incidents` `{"items":[],...,"unavailable":[...]}`;
`/insights?period=today|week` every measure `state: noData reason: noRooms` or `unavailable reason: recognitionOff / noPickupDoor / unknownAdultOff`;
`/attendance?mode=group&subject=All&date=<today>` zeros + "Face recognition is not running, so nothing was recorded"; `/people` `[]`; `/groups` `[]`;
`/users` only the account the probe made; `/breaches`, `/weapons/*`, `/vehicles/*` empty or "not in the Free plan"; `/reports` generated skeletons with empty nursery name.
`/system/health` -> 200 with `severity: warn`, 0 of 0 cameras (rule 7 holds). `/people/ending` is a **503** with a reason (`SubsystemUnavailable`, correct).
`/system/capabilities` for the empty box: cameras *unavailable - No cameras are configured*; recording, attendance, people, groups, count, track, breaches
all *unavailable* with a reason; incidents / insights / users / attention *live*.

Non-leaks that look like leaks (checked, harmless): `GET /attendance` with no query defaults to `subject=Grade 8`, `date=2026-07-29` (app.py:4455-4456) and
`GET /count` to `place=Cafeteria` (app.py:4606) - these are only query defaults; every page sends its own values. `/vehicles/template` returns a sample
row ("Tarek Nassar", engine/vg/events/vehicles.py) - that is a downloadable CSV example, but it is invented-looking names/plates in a file; reword if "no invented rows" is meant literally.
`audit` capability says "kept in memory only" on every box (live.py:5155) - pre-existing, unrelated to empty start.

### Problems found (these are real, each reproduced)

**P1. The first camera added to an empty box does not start any analysis until the engine restarts.**
At startup the workers that need a camera to exist are simply not built: people/person detector (`_start_people`, app.py:1030-1034 "no camera is enabled; not loading person detection"),
recognition/gallery (`_start_recognition`, app.py:1113-1116), tracking, zones (depends on the person detector - capability says "Restricted zones failed to start (person detection is not running...)"),
rooms. `LiveStore.add_camera` (live.py:977-1011) writes the camera and starts **capture** (`registry.add`), then `_apply_features` (live.py:1218-1281) calls `_set_watch(None, ...)` for each missing worker.
Measured: `POST /sources` (RTSP, features `attendance, counting`, `faces: true`) -> **201**, camera listed offline/down (correct), but afterwards `/system/capabilities` still says
attendance "Face recognition is not running", people "The face gallery is not loaded", count "Person detection is not running", breaches "failed to start (person detection is not running)".
Worse, the console is never told: `add_camera` builds the `FeatureNote`s (live.py:1009) and then **drops them** - `_source_view(config, feature_notes=notes)` (live.py:1169) never uses its `feature_notes` argument, and
`CameraSource` (the POST /sources response) has no notes field; only `edit_camera` returns them (`EditCameraResult.feature_notes`, schemas.py:1455; shown at CameraSources.tsx:571). So the owner adds a doorway camera with attendance ticked, sees it in the list, and nothing says it is not being analysed. This breaks the owner's own "VG starts empty, owner adds everything from the console" and rules 8 and 9.
The same applies to the dev flow: today every dev start has cameras in the yaml, so this path has never been exercised on a real start. Two fixes exist, both a design call for the plan: (a) build the workers at startup regardless of cameras (they idle without cameras - the pickup worker already does: "no cameras assigned, not starting a thread yet"), or (b) build them lazily inside `add_camera`. Whichever, the add response must carry the notes.

**P2. People cannot be seen after enrolment on an empty box.**
`_start_enrolment` (app.py:2316-2354) builds the face pipeline and gallery with no camera (comment: "Enrolment must work on a machine with no camera"), so enrolment sessions work. But
`LiveStore` is handed `gallery` from `_start_recognition`, which is `None` with no attendance/faces camera (app.py:618-641, 665), so `LiveStore.people()` returns `[]` (live.py:6293-6297) and
`/system/capabilities` says "The face gallery is not loaded, so the directory cannot be read" (live.py:5133). A person enrolled on an empty box is saved but the People page, groups, attendance and Enrol's room/children lists show nobody until a restart with an attendance camera (and the enrolled count shown is the gallery's, `None`). Rule 9 (a feature must never require another) is broken by the gallery being tied to a camera. The fix is to pass `face_gallery` (app.py:455) to `LiveStore` when recognition is off.

**P3. A fresh box has no account and the sign-in page says nothing about it.**
First administrator exists only through `python engine/tools/create_user.py` (create_user.py:1-20: deliberate, no setup page). `Login.tsx` has no hint ("There is no sign-up here; a Manager adds accounts", Login.tsx:17); the only message is the engine log WARNING (app.py:317). `/users` and `users.none` ("No accounts yet. An admin adds the first one.", en.ts:332) are only reachable after sign-in, so that string can never be seen. For the owner's "ready to be used" it needs either a documented first step or a console notice (rule 8). `-DevSignIn admin` bypasses it in dev only.

**P4. The startup CRITICAL banner "DEMO FIXTURES" (see above) is a false statement on an empty box.** Rule 4 ("never show anything untrue") applies to logs as much as to pages.

## 4. Console pages on an empty box (web/src/app/routes.tsx, web/src/app/navigation.ts)

Sidebar (navigation.ts NAV): Rooms, Danger areas (`/intrusion`), Incidents, Pickup, Staff attendance (`/attendance`, admin), People (admin), Insights (admin), Cameras, then SYSTEM: System health (admin), Settings. Not in nav but routed: Home `/`, `/cameras/wall`, `/people/enrol`, `/plan`, `/users`, `/settings/sent`, `/report/daily|weekly`, `/weapons`, `/lost-items`, `/track`.

Legend: OK = honest empty state; WHERE = also says where to add a camera; GAP = honest but dead end (no pointer) ; BAD = misleading / broken.

| Page | File | Empty-box result | Verdict |
|---|---|---|---|
| Home `/` | pages/Home.tsx | Rooms card "No rooms are set up yet. Today's timelines will appear here." (`v2.home.roomsNone`, home.ts:198); danger card `v2.home.dangerNone` "No danger area is being watched right now." (home.ts:208); staff card `attNotRecorded` "Attendance is not being recorded, so there is no count to show." (home.ts:16); pickup `pickupNoDoor` (home.ts:185); camera strip `v2.scene.stripNone` "No camera is configured." (scene.ts:50, from LiveStrip.tsx:74-76); attention "Nothing needs your attention." | OK, GAP: none says "add a camera in Settings > Cameras & recorders"; "Nothing needs your attention" with zero cameras is a green tick (`✓`, Home.tsx:647) for a box that watches nothing - the feed's `attention` capability is *live*, so it is technically true but reads as "all clear". Check the wording. |
| Rooms | pages/Rooms.tsx:249-269 | `Empty`: `v2.rooms.off` "No room is set up on any camera yet. A manager adds one on this page." + "+ Add room" button (admin) (rooms.ts:19) | OK. GAP: the button opens `RoomEditor`/`AreaEditor` with an **empty camera dropdown** (AreaEditor.tsx:425-445) and no picture; Save is blocked by `areaMissingKey` (no picture) but there is no sentence "add a camera first". |
| Danger areas | pages/Intrusion.tsx:293-312 | `Empty`: `v2.zones.notRunning` "Danger areas isn't switched on for any camera. A manager can switch it on for a camera in Settings." (zones.ts:73) | OK (points to Settings). Same empty-dropdown editor as Rooms. The older `intrusion.noCameras` "Add one on the Cameras page" (en.ts:453) is unused and wrong (the Cameras page does not add cameras) - delete it. |
| Incidents | pages/Incidents.tsx:291-296 | "Nothing needed attention today." (`v2.incidents.emptyToday`, incidents.ts:68) plus tiles with `unavailable: [alone, unconfirmed, ratio, danger, ...]` | OK, but same "green tick" caveat: with no camera, "Nothing needed attention" is a statement about a box that is watching nothing. The tiles' `unavailable` list does carry the reason. |
| Pickup | pages/Pickup.tsx:326-335 | `v2.pickup.off` "No camera is set as a pickup or arrival door. A manager sets a camera's door type in Settings, under Camera sources." (pickup.ts:14) | OK, WHERE (Settings). |
| Staff attendance | pages/Attendance.tsx:346-349 | "Face recognition is not running, so no arrivals are being recorded and no figures are shown." (`attendance.recognitionNotRunning`, en.ts:803) or "No camera is set up as a doorway camera for attendance..." (en.ts:809) | OK, GAP (no pointer). |
| People | pages/People.tsx:386-395 | "The directory is empty. Nobody has been added yet." (`v2.people.empty`, people.ts:39) | OK for the empty list. **BAD after enrolment** (P2): an enrolled person does not appear. |
| Enrol `/people/enrol` | pages/Enrol.tsx:673-678 | `v2.people.noCamera` "No camera is sending a picture right now. Upload photos instead." (people.ts:75); `noRooms` "No rooms yet. You can save the child without a room and set it later." (people.ts:171) | OK - enrolment is the one flow that works with zero cameras (photos upload). See P2 for what happens after saving. |
| Insights | pages/Insights.tsx + components/insights/* | every figure `noData` / `unavailable` with a reason through `reasonText` (insightsView.ts); never a number | OK. No pointer to Settings. |
| Cameras | pages/Cameras.tsx:60,126 | `v2.cameras.noneSetUp` "No cameras are set up yet. Cameras are added in Settings, under Cameras & recorders." (cameras.ts:21) | OK, WHERE. Best state of all. |
| Camera wall | pages/CameraWall.tsx:192-196 | `v2.cameras.wallEmpty` "No camera matches this filter." (cameras.ts:112) when board is ready and empty | BAD-ish: with **zero cameras** it says "matches this filter", as if a filter hid cameras. Needs its own "no cameras yet" string. |
| System health | pages/SystemHealth.tsx:94-96 | `v2.health.camsNone` "No cameras are switched on." (health.ts:64) | OK. Says "switched on" for "none exist"; fine but not a pointer. |
| Settings | pages/Settings.tsx:604-610; components/CameraSources.tsx:593-614 | School profile with blank name; "Cameras & recorders" section with the card header + subtitle "0 cameras across 0 sources" (`source.subtitle`, en.ts:191) and the four add modes (Scan network / Add DVR-NVR / Add IP camera / Paste RTSP URL: en.ts:181-184). No "no cameras yet" line. | WORKS (see section 6), GAP: the page that is the answer to "where do I add one" has no empty sentence of its own; non-admin gets `v2.health.sourcesAdminOnly`. |
| Plan | pages/Plan.tsx | licence card, serial, Free 10 places | OK |
| Accounts `/users` | pages/Users.tsx:167 | "No accounts yet. An admin adds the first one." only reachable when signed in (so never empty) | n/a (P3) |
| Sent log, Reports | SentLog.tsx:254-255, Report.tsx | "Nothing has been sent yet." ; report skeleton with empty nursery name `""` | OK |
| Weapons, Lost items, Track (unlisted) | pages/Weapons.tsx:175-178, LostItems.tsx:144-146, TrackPerson.tsx | explicit not-running reasons ("No camera is set to check for knives...") | OK (and out of the menu) |
| Login | pages/Login.tsx | sign-in form, no first-run hint | see P3 |

Shell / banners: `SiteLinkBanner`, `LicenceBanner`, `DevSignInBanner` unaffected. Nothing fixture-like was found in any web page on the empty engine (every number is `0`, `null` with a reason, or absent).
The only fixture-like content comes from the **server** when `VG_MOCK=1` or the config fails (section 1), not from the pages.

## 5. Phone app (mobile/src/app/routes.tsx:171-233)

The phone app is **still the pre-nursery set** (Home, Alerts, Ask, Cameras, Wall, CameraView, Tools, Attendance, Counting, Intrusion, Weapons, Vehicles, Stations, LostItems, Track, People, Enrol, More, System health, Settings, Plan, Users). No Rooms / Incidents / Pickup / Insights pages. For the empty-box question:

| Page | Empty-box result | Verdict |
|---|---|---|
| Home | Ask card; attendance card (`attNotRecorded`); "No camera is counting people right now." (`v2.home.noCounting`, home.ts:22); cars card `noPlates` (home.ts:27) or the engine's reason; attention "Nothing needs your attention." (`v2.home.attnNone`, mobile Home.tsx:336-337) | OK, GAP (no "add a camera" pointer; green tick caveat) |
| Cameras / Wall | `v2.cameras.noneSetUp` "...Cameras are added in Settings, under Cameras & recorders." (mobile Cameras.tsx:133-134) ; Wall `tiles.length===0` (CameraWall.tsx:98) | OK / same "filter" wording gap as the console wall |
| Alerts | `v2.phone.noAlerts` "Nothing needs your attention." (phone.ts:16) | OK (caveat) |
| Attendance | doorway notice (Attendance.tsx:294) | OK |
| Counting | `v2.population.noAreas` "No area is set up for counting yet." / `noCams` "No camera is counting this area." (population.ts:32,37) | OK |
| Intrusion, Weapons, LostItems, Stations, Vehicles | explicit not-running / "not in the Free plan" reasons | OK |
| People / Enrol | same as console (empty list; "No camera ... Upload photos instead", Enrol.tsx:443-445) | OK; same P2 after saving |
| Settings | has its own `CameraSources` (mobile/src/components/CameraSources.tsx) so the phone can add cameras | OK |
| Login | same as console (P3) | |

`web/src/services/wire.ts:512` and `mobile/src/services/wire.ts:512` (mirror files, kept byte-identical by `tools/check_parity.py`) carry the comment "'demo' is invented on purpose and only reachable with VG_MOCK=1" - edit both together or parity fails.

## 6. How the first camera is added, and does it work with zero cameras

- UI: Settings -> "Cameras & recorders" -> `CameraSources` (web components/CameraSources.tsx:184-614, mobile has its own copy). Admin only (`isAdmin` at line 208; non-admin gets `v2.health.sourcesAdminOnly`). Modes: scan, DVR/NVR, IP camera, "Paste RTSP URL" (en.ts:181-184). `addSingle` (CameraSources.tsx:482-500) posts `kind: 'RTSP'` or `'IP camera'`.
- **There is no "Webcam" mode and no "file" mode in the console.** The paste box is a free text field (`rtspUrl`, CameraSources.tsx:57, 487) and the engine accepts any source string (`parse_source`, ingest/source.py:143-183: `webcam:N`, a bare digit, `rtsp(s)://`, `http(s)://`, `file:path`, an absolute path). So a developer can paste `webcam:0` (or `file:...`) into "Paste RTSP URL" and it works, but the card is labelled `RTSP` and the field's text says RTSP. The owner's "only really connected cameras of any type (webcam, RTSP, NVR)" needs a webcam entry for this PC (the dev PC's only real camera), unless the paste field is relabelled "Camera address". The `SourceType` vocabulary still has `Webcam` and `File` (config.py:25).
- Engine: `POST /sources` (app.py:4821-4842) -> `LiveStore.add_camera` (live.py:977-1011): audit entry first (`self._log`, line 985), licence check, `CameraStore.add` (ingest/store.py:107, table `camera`), `registry.add`, `_reconcile_roster`, `_apply_features`. Also `POST /sources/bulk`, `/sources/scan`, `/sources/dvr`, `/sources/test`.
- With zero cameras this works: measured `POST /sources` -> 201 `{"id":"cam-door-cam", ..., "status":"down","enabled":true}`, then `/cameras` lists it (`offline: true, offlineReason: "down"`), `/site` shows `camerasTotal: 1, places: ["All","Main door"]`, `/sources/areas` is `[]` before and the typed area after. Camera ids are slugged from the name (`cam-<slug>`, live.py `_slug`).
- What does **not** work with zero cameras at start: everything analysis-related (P1). Capture, snapshots, streams, recording ("recording: live" after the add) do.
- Camera area vocabulary: `engine.yaml` seeds `areas: Main entrance: capacity: 40` (engine.yaml:468-470); counting reads capacity from `cfg.areas` (live.py:4439). Empty-start must drop this as well (`areas: {}`), and capacity then comes only from the area store (`app.state.areas`).

## 7. engine.yaml: what the seed contains, and what must stay

Seeded today (engine.yaml): `areas` (468-470: "Main entrance", capacity 40); `cameras` (499-608: `cam-laptop` webcam:0 "Laptop webcam", `cam-clip` file source, `cam-rtsp-1` "Test camera 1" `${VG_RTSP_1:rtsp://127.0.0.1:8554/unset}`); `zones` (610-632: `zone-desk` "Test restricted area" on cam-laptop, `zone-chem` "Chemistry lab" on cam-rtsp-1). `stations:` (637-644) is only thresholds, not rows - keep it. The `hours` block (26-31) is school hours, not seed data, but `term_from/term_to` (2025-09-01 to 2026-06-20) is last school year's term: on a fresh box it is already in the past (check Settings > School shows it as-is: `/settings/school` returned `termFrom 2025-09-01, termTo 2026-06-20`). Leave to the owner.
`site_name:` is already blank on purpose. `models:` (309-466) must stay: `config.load` needs it and enrolment loads the face models even with no camera.
`config.load` validates an empty file: measured - `cameras: []`, `zones: []`, `areas: {}` all pass (no required key); `raw.get("cameras") or []` is how config.py:1757-1760 reads it. `neighbours`/`archive.channels` checks only fire when a camera lists one.

Things that read the seeded ids:
- Tests: `bare_live_store` (conftest.py:64-78) and `live_ish_store` (conftest.py:81-94) call `vgconfig.load()` on the **real** `engine.yaml`; `live_ish_store` builds `CameraRegistry(cfg.cameras)` - with an empty yaml it would have zero cameras and its purpose ("cameras actually configured") is gone. 93 call sites across ~38 test files call `vgconfig.load()` (largest: test_track_page 7, test_shell_v2 7, test_nursery_slice1 6, test_plates_v2 5, test_alerts_report 5). Those that index `cfg.cameras[0]` or `next(c for c in cfg.cameras if c.gate)`: test_recording.py:313, test_vehicle_overlay.py:82, test_plates_v2.py:88/900, test_vehicle_alerts.py:56, test_vehicles_api.py:369, test_workload.py:773. Files that name the seeded ids/places (grep count): test_track_page 11, test_areas 10, test_vehicles_api 9, test_zones_live 8, test_camera_removal 8, test_ingest 5, test_weapons_live 3, test_people_page 3, test_lost_bag 3, test_ask_lookups 3, test_api 3, plus `tests/data/ask_*.yaml` (the Ask question sets name "Main entrance", "Chemistry lab" etc.). `engine/vg/api/store.py` itself has 23 hits (the fixtures), `engine/vg/ask/menu.py` 2, `engine/vg/ask/local.py` 1, `engine/tools/record.py` 2, `engine/tools/measure_track.py` 1.
  The honest fix is a **test config** the fixtures build on (a `tests/` YAML or a `vgconfig.EngineConfig` builder with the three cameras + two zones the tests expect) so the tests keep their rich world while the shipped yaml is empty.
- `tests/test_no_fixtures.py:102` ("VG_MOCK serves fixtures on purpose. It must still admit to it.") and `test_ask_clips.py:179`, `test_smoke_start.py:68,89,105`, `test_vehicles_api.py:95` use `VG_MOCK`; `test_smoke_start.py` also has the AST guard that every degrade path calls `_reraise_if_strict` (`TestEveryDegradePathIsGuarded`, test_smoke_start.py:192).

## 8. The smoke / CI problem (needs a decision before VG_MOCK goes)

`engine/tools/smoke.py` and `test_smoke_start.py` rely on `VG_MOCK=1` precisely so they need **no weights and no camera** (their module docstring says so). Without `VG_MOCK`, an empty-yaml start still calls `_start_enrolment`, which loads YuNet+SFace from `models/` (app.py:2339-2343, `FacePipeline()`). Those `.onnx` files are **not in git** (`git ls-files models | grep onnx` is empty; only `models/reid/loiterwatch/yolov8n.pt` is tracked), so a CI runner has none; under `VG_STRICT=1` (set by smoke.py:92) `_reraise_if_strict(exc, "enrolment")` (app.py:2353) turns that into a refusal to start. So "just delete VG_MOCK" turns the CI smoke red on a fresh runner. Options for the plan: (a) smoke runs without `VG_STRICT` and asserts `/healthz` + that `/system/health` is 200 (rule 7 says degradation is payload), (b) a test-only seam that skips model loading (e.g. an explicit config flag `engine.yaml: models: {}` is not enough - the face pipeline loads regardless of `models:`), or (c) CI downloads the two small ONNX files (the owner supplies all models; never source one). Not decided here.

## 9. Running the engine against a throwaway empty data directory (no touching engine/data)

What exists today (verified by reading, then by running):
- **No environment variable or flag selects the config file or the data folder.** `vgconfig.load(path=None)` reads only `ENGINE_DIR/engine.yaml` (config.py:1744); `serve.py:59` and `app.py:281` both call `load()` with no argument; `.env` is read only from `ENGINE_DIR/.env` (config.py:1748). `VG_HOME` is mentioned only by `tools/make_vapid_keys.py:36`, not by the engine.
- `storage.database_url` (default `sqlite:///engine/data/visionguard.db`, config.py:791; yaml:43) is relative to **`REPO_DIR`**, not the cwd (app.py:309-311, 383-385, 2335-2337; docstring app.py:1349). `clips_dir` / `footage_dir` likewise (`_resolve`, config.py:1859-1861) - so editing these in the yaml to an absolute temp path would move the database and clips.
- But several files are hard-wired to `ENGINE_DIR/data` and ignore `storage.*`: `developer/machine.py:50` (engine.log), `developer/ops.py:31`, `developer/parts.py` (`engine/data/developer/parts`), `api/developer.py:473, 613, 883`, `remote/gateway.py:60-61` (site_key.pem, traffic.json), `ask/local.py:858` (ask logs), `vg/api/app.py:307` (users DB fallback when config fails). Pointing only the yaml elsewhere still writes these small files into the repo's `engine/data`.
- `dev.ps1` cannot do it: ports 8000/5173/5174 are constants and `Clear-Ports` kills whoever owns them (dev.ps1:48-50, 111-136), and `doctor` opens `engine/data/visionguard.db` by literal path (264).

**What works today with no code change (done in this review):** copy the tree and run from the copy. `ENGINE_DIR`/`REPO_DIR` are derived from the file's own location (config.py:25-26), so everything - database, clips, logs, developer files, `.env` - lands inside the copy.

```powershell
$t = Join-Path $env:TEMP 'vg-empty'          # throwaway
robocopy E:\VG-nursery\engine $t\engine /E /XD data __pycache__ tests /NFL /NDL /NJH /NJS
robocopy E:\VG-nursery\models $t\models /E /NFL /NDL /NJH /NJS   # 67 MB; the face models are needed
Add-Content $t\engine\engine.yaml "`nareas: {}`ncameras: []`nzones: []"   # until the shipped yaml is empty
cd $t
python engine\tools\serve.py --port 8100     # --port exists (serve.py argparse); relay port 8002 only if remote.enabled
```

Console on top of it without dev.ps1 and without 5173: either `VITE_ENGINE_ORIGIN=http://127.0.0.1:8100 npx vite --port 5199` from `web/` (vite.config.ts:6 reads `VITE_ENGINE_ORIGIN`; port is a CLI flag over the config's 5173; add `-DevSignIn`'s equivalent by setting `VG_DEV_SIGNIN=admin` in the engine's environment, loopback only), or build once (`npm run build` in `web/`; `web/dist` does not exist in this worktree) and set `VG_CONSOLE_DIR=<abs path to web\dist>` so the engine serves the console itself on 8100 (app.py:2439-2470; this is how launch.sh does it). Delete `$t` afterwards. `VG_STRICT=1` makes any subsystem failure refuse to start instead of degrading - useful for a by-eye run that must be honest.

For a **proper** fix the plan could add one environment variable, e.g. `VG_DATA_DIR`, that `config.py` honours for `database_url`, `clips_dir`, `footage_dir` and the six hard-wired `ENGINE_DIR/data` paths above, and one `VG_CONFIG` for the yaml path (`load()` already takes a `path`; only the two callers need to pass it). That is small, and it is what lets `dev.ps1 up -Empty` (or a `-Data <dir>` switch, plus a `-ApiPort`) exist. The owner decision says "this PC's dev DB and the Jetson are not wiped", which means developers need exactly this: a safe way to test the fresh-box path while their own database stays.

## 10. Proposed direction: verdict

Agreed with the proposed direction for the store (empty honest base, LiveStore subclasses it, fixtures to tests, module default and "no config" fallback become the empty base) - see `empty-store.md`. What this map adds that the direction does not yet cover:

1. **The "no config" and "config failed" routes (app.py:281-290, 839-840, serve.py:59-64)** are a second path into fixtures; with `MockStore` gone they must become the empty base *plus a visible reason* (rule 8: System Health says "config failed to load: ..."), not silence. Today `developer_error` is set to "the engine runs without its database (demo mode)" (app.py:374).
2. **P1 and P2 are real bugs the empty start exposes** and are not store work: workers/gallery are only built when a camera asks for them. An empty install is useless until the first restart. These must be fixed in the same slice (or the owner's first run of an empty VG will look broken); I would build the shared workers and pass the enrolment gallery to `LiveStore` regardless of cameras, and make `POST /sources` return the `FeatureNote`s.
3. **The startup CRITICAL banner** (app.py:832-838) must not say "DEMO FIXTURES" on a clean empty box.
4. **Smoke/CI** (section 8) needs a decision first.
5. **Docs/agents text** (section 2) and the **replacement for "debug against the recorded clip"**: after this change an agent's by-eye check needs a real camera or a pasted `webcam:0`/`file:` source typed in Settings. The footage stays only as pytest data (it is untracked, so those tests already skip where it is missing). AGENTS.md:185 item 4 ("For anything touching the pipeline: `.\dev.ps1 up -Clip`") needs a new sentence; this is the owner's call, not the plan's.
6. **Safety of the repo yaml change**: `engine.yaml` is excluded from the Jetson deploy (deploy-to-jetson.ps1:34, vg-helper.sh:32), so a fresh yaml reaches new installs and this PC only. On this PC the dev DB keeps rows whose ids no longer exist in the yaml (`cam-laptop` events, a stored `camera` row if any, `camera_removed` entries for yaml ids - ingest/store.py:`removed_configured`); camera/zone **configuration** from the yaml was never copied into the DB (the yaml is a live seed merged at start: `merge_cameras`, app.py:385-414), so on this PC the three seeded cameras vanish from the roster on the next start. That is the owner's intended "not wiped" trade-off (old events stay, the seeded cameras go) but it must be said to him before he runs it, because his own webcam disappears from his own console until he re-adds it in Settings.
