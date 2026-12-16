# VisionGuard — for AI agents

Read this first. It is the short version; the full rules are in `.specify/memory/constitution.md`.

## What to read, in order

1. `.specify/memory/constitution.md` — the rules. Highest authority.
2. `docs/PLAN.md` — what to build, in what order.
3. `STATUS.md` — what is real today.
4. `docs/archive/` — history only. **Never plan from it.**

If a document disagrees with the code, the code wins and the document gets fixed.

## Rules that must never break

1. **A face names a person; clothing only says "same body."** Never merge them into one number or colour. Green = face, blue = clothing, amber = unidentified.
2. **Tracking never uses recognition to track.** A name is a live annotation on a body, never a stored binding carried forward. A leaked binding is what once made every person read as "Mohamed Fouad".
3. **Each feature draws its own overlay** — `_boxes(camera_id, feature)`. Tracking IDs on the attendance page was a real bug.
4. **Never show anything untrue.** No fixtures, random values, fake saves, or dead buttons in a production path. If something is unavailable, say so plainly with a reason.
5. **Never claim precision the code lacks.** Counting sums across cameras with no de-duplication. No capacity set means no percentage shown.
6. **Geometry crosses the API as fractions of the frame, never pixels.**
7. **Degradation is payload, never a 5xx.** System Health stays 200 even when everything it describes is broken.
8. **A subsystem that fails to start must say so in the UI**, not only in the log.
9. **A feature must never require another feature to be switched on.**
10. **Weapon detections always wait for a human.** False alarms stay in history; there is no delete.
11. **Track searches write the audit entry before returning the result.**

## Settled — do not reopen

- SFace is the permanent face model. Changing it invalidates every enrolment.
- The owner supplies all models. Never source, train, or download one.
- Database is the source of truth; `engine.yaml` is only the bootstrap seed.
- Ship `.pt`; build `.engine` on the target machine.
- ByteTrack and the appearance matcher are **not** neural nets and have **no GPU path**. Do not promise one.

## Adding a feature — four files, nothing else

| Step | File | What |
|---|---|---|
| 1 | `engine/vg/infer/<model>.py` | Load weights, return typed detections. Copy `infer/persons.py` |
| 2 | `engine/vg/features/<feature>.py` | Subclass `FeatureWorker`, implement `analyse(frame)`. Threading, rate limiting and boost are inherited — **write no concurrency code** |
| 3 | `engine/vg/events/<feature>.py` | Persist events. Copy `events/sightings.py` |
| 4 | `engine/vg/api/live.py` | Add the store method on `LiveStore` (and to the `Store` protocol); it answers from real data or says why it cannot |

Then add a `models:` entry in `engine.yaml` and the feature name to the camera's `features:` list. The API contract and both front ends stay untouched.

## Where things live

| Path | What |
|---|---|
| `engine/vg/config.py` | Reads `engine.yaml` + `.env`, validates everything |
| `engine/vg/ingest/` | Camera capture, reconnect, frame bus |
| `engine/vg/infer/` | Model runners — one file per model |
| `engine/vg/features/` | One file per product feature |
| `engine/vg/events/` | Database writes |
| `engine/vg/api/app.py` | Every endpoint |
| `engine/vg/api/store.py` | The `Store` protocol and the small shared base. No fixtures live here; test fixtures are in `engine/tests/fixture_store.py` |
| `engine/vg/api/live.py` | `LiveStore` — **what it doesn't override is the to-do list** |
| `engine/vg/developer/` | Developer access (spec 032): signed commands, box list, panel sections. The console itself is `engine/tools/dev_console.py` + `web/src/devconsole/`, owner's PC only |
| `web/src/services/api.ts` | The only place the UI talks to the engine |
| `models/README.md` | What each model actually is. **Read before touching weapons** |
| `engine/data/footage/` | Recorded clips + 21 labelled ground-truth marks — the regression suite |

## Idioms — copy these, do not re-derive them

Every feature needs these and none of them change per feature. If something
here disagrees with the code, the code wins and this section gets fixed.

**Tests** (`engine/tests/conftest.py`)

| Fixture | Gives you |
|---|---|
| `authed(app, role="admin")` | `TestClient` already carrying a session |
| `sign_in(app, role)` | a bearer token, and attaches `app.state.users` |
| `bare_live_store` | `LiveStore` with every subsystem absent |
| `live_ish_store` | `LiveStore` with cameras configured |

A store with real data is built by hand, not by fixture — copy the `store`
fixture in `test_groups.py`: throwaway `FaceGallery` + `SightingStore` in a
`TemporaryDirectory`, `LiveStore(config=vgconfig.load(), registry=...)`.
**Close the gallery before the tempdir**, or Windows fails the teardown.
`@pytest.mark.camera` is skipped unless `--camera`.

**Engine helpers**

- `_instant(when, clock)` in `api/live.py` — datetime → wire `Instant`. Never
  build one by hand; the offset is per-instant, not per-startup.
- `self._log(actor, action, subject, detail)` — the audit entry. Written
  **before** the thing it records, always.
- Permissions are decided by **path**, in `auth/deps.py` (`ADMIN_PREFIXES`,
  `ADMIN_WRITE_PREFIXES`). Never a decorator — the one endpoint somebody
  forgets to decorate is the one that leaks.
- `SubsystemUnavailable` (`api/store.py`) → 503. "Nothing is running" is not
  the same answer as "not found".
- Wire types subclass `Wire`: snake_case in Python, camelCase out,
  `extra="forbid"`. `Fraction`/`Confidence` are validated 0..1 — clamp before
  sending or the response 500s.

**Console**

- `ui.tsx`: `Card`, `CardHeader`, `PageHeader`, `Badge tone=`, `Empty`,
  `LoadError`, `DataNotice`, `Field`, `Select`, `Toggle`, `Stats`.
- `useAsync(load, deps, initial, refreshMs?)` → `{data, error, loading, reload}`.
- `useAccount().role === 'admin'` is an interface hint only; the server decides.
- CSS: `.row` is a grid — set `gridTemplateColumns` inline. `.list-row` is a
  full-width button. Buttons are `chip-btn chip-btn--on|--off` or `linkbtn`.
- `format.ts` owns every rendered string: `formatEventTime`, `formatTime`,
  `attendanceLabel`, `attendanceTone`, `toCamera`, `boxColor`. The engine
  sends numbers and enums; sentences are built here.
- `CameraFrame` with `live` **also polls recognition boxes, which carry
  names**. Pass `detections={false}` on any page that must not show an
  identity.

**The repo has mixed line endings and no `.gitattributes`.** `api/*.py`,
`services/*.ts`, `types.ts` and `STATUS.md` are CRLF; most other files are LF.
Editing with a script that reads and writes text rewrites every ending and
turns a six-line change into a whole-file diff. Read/write bytes, or check
`b"\r\n" in path.read_bytes()` first. `git diff --stat` catches it.

## How to work

```powershell
.\dev.ps1 doctor          # pre-flight
.\dev.ps1 up              # the engine and the console, empty, on this PC's own data
.\dev.ps1 down            # frees ports 8000 / 5173
```

**VG starts empty.** A new install has no cameras, rooms, people or events, and
there is no fixture mode: no `-Mock`, no `-Clip`, no `VG_MOCK`. Only cameras
that are really connected exist (webcam, USB, RTSP, NVR), added in Settings.
Fixture data may live only under `engine/tests`.

**There is no `.venv` yet** (DEV_PLAN.md 1.4, blocked on the re-ID handover),
so every `dev.ps1` command that starts the engine needs `-AllowSystemPython`
or it refuses outright.

`.\launch.ps1` — or the **VisionGuard desktop shortcut**, which is the same
thing double-clickable — wraps `dev.ps1 up` and adds the two things a
double-click needs: it detects the missing venv and passes the flag itself,
and it puts itself in a Win32 job object marked `KILL_ON_JOB_CLOSE`, so
**closing the window really does stop everything** — which `dev.ps1`'s
`finally` cannot promise when somebody clicks the X. It opens the console
once `/healthz` answers, never before. `-Mobile` and
`-NoBrowser` pass through; the **VisionGuard Mobile** shortcut is the same
launcher with `-Mobile`, and its tab opens on the phone app instead. Re-create
the shortcuts with `.\tools\install-shortcut.ps1` (`-Mobile` for the phone
app's). The icons come from the owner's pack in `assets/brand/`:
`python tools/install_brand_icons.py` puts them everywhere (website, console, phone app,
Windows shortcuts, the Jetson's desktop). Replace the pack, run it again.

### Starting on Ubuntu (Jetson)

```bash
./launch.sh                 # engine + the built console, in its own window
./launch.sh --no-browser    # start it, open nothing
tools/install-shortcut.sh   # menu entry + trusted Desktop icon (--remove undoes it)
```

`launch.sh` is `launch.ps1`'s counterpart. There is **no dev server**: the engine
serves `web/dist` itself when `VG_CONSOLE_DIR` is set, so build once with
`cd web && npm ci && npm run build`. The window is `chromium-browser --app`
with its own profile under `$HOME` (the snap refuses one elsewhere); closing it
stops the engine — SIGINT first, SIGKILL after 10 s, and `setpriv --pdeathsig
KILL` if the launcher itself is killed. Errors show in `zenity`, else
`notify-send`, else the terminal; the engine's log is
`~/.local/state/visionguard/engine.log`. Clips are saved as H.264 through the
`ffmpeg` program (`PIPE_X264`), because OpenCV's Linux wheel cannot.

**The Jetson reached over SSH is a test bench only.** Do not install VisionGuard
on it or connect to it from a task; the launcher is checked on the new board.
On Windows nothing changes: `VG_CONSOLE_DIR` is unset and Media Foundation is
still the first encoder.

- **Tests use the recorded footage as test data.** `engine/data/footage/` (the clip and its 21 labelled ground-truth marks) is the regression suite, read by `pytest`. No launcher plays it. It is not in git, so tests that need it skip where it is missing.
- **By-eye checks use a real connected camera, on a throwaway empty box.** Never test on this PC's own `engine/data`. `VG_CONFIG` names the yaml and `VG_DATA_DIR` moves every data path (database, clips, logs, keys), so the box starts empty and your own data is not touched. From the repository root (build the console once with `cd web; npm run build`):

  ```powershell
  $box = Join-Path $env:TEMP 'vg-box'
  New-Item -ItemType Directory -Force "$box\data" | Out-Null
  Set-Content -Path "$box\engine.yaml" -Value 'cameras: []' -Encoding ascii
  $env:VG_CONFIG       = "$box\engine.yaml"
  $env:VG_DATA_DIR     = "$box\data"
  $env:VG_CONSOLE_DIR  = "$PWD\web\dist"
  $env:VG_CONSOLE_UPDATES = '0'
  $env:VG_DEV_SIGNIN   = 'admin'      # optional, development only: opens signed in
  python engine\tools\serve.py --port 8100
  ```

  Open `http://127.0.0.1:8100`. The first screen asks for the administrator; then add the webcam in Settings, Cameras & recorders ("Camera plugged into this box (USB)", number 0). Stop it with Ctrl+C, then `Remove-Item -Recurse -Force $box`. This does not use ports 8000 / 5173, so it can run beside `dev.ps1 up`.
- **Tests beat hot reload.** Write a test and run `pytest` — milliseconds, no server. Do not enable `--reload` on the engine; it orphans processes on Windows.
- Check types with `npx tsc -b --force`, never `tsc --noEmit` (project references make it a silent no-op).
- Every fix to a known bug ships **with its regression test in the same commit**.

## Verify your own work

You have a terminal. Use it — never hand back a change you have not run.

Before calling any task done:

1. `python -m pytest engine` — must be green, and the count must not drop.
2. `cd web; npx tsc -b --force` — must be clean.
3. `python -m pyflakes engine/vg engine/tools engine/tests` — catches the exact bug class that once silently killed face recognition.
4. For anything touching the pipeline: run the footage tests (`python -m pytest engine`), then start the throwaway empty box above, add a real connected camera, and confirm the behaviour on it. If no camera is connected, say so; do not fake one.

If a test fails and you did not cause it, say so plainly rather than fixing it quietly — a pre-existing failure is information.

Ask Mohamed for a manual check when something can only be confirmed by eye: camera latency, overlay correctness, a real face being recognised, or anything needing a live webcam.

**Temporary — seeing a page yourself:** add `-DevSignIn admin` (or `it`) to any `.\dev.ps1 up` and the console opens signed in, no password (so does the phone app, with `-Mobile`). Development only; Mohamed removes it before deployment. Fences: `engine/vg/auth/dev_signin.py`.

## Working with Mohamed

- Ask about four short questions before acting on a non-trivial request. Surface the choices; don't decide for him.
- He prefers simple, plain language over jargon.
- Specs should be short. Fill the template's sections and stop.
- Report honestly. "Two of five tasks done, one blocked because X" is worth more than a claim of completion.

## Spec Kit

`/speckit-specify` → `/speckit-plan` → `/speckit-tasks` → `/speckit-implement`.
Optional: `/speckit-clarify` before planning, `/speckit-analyze` before implementing.

Keep specs short — the template in `.specify/templates/spec-template.md` is deliberately lean. Fill its sections and stop.

Requirement numbering: `FR-xx` belongs to `docs/PLAN.md` (product level). Inside a spec, prefix with the phase — `P0-FR-001`. Never mix the two.
