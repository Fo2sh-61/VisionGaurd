# Empty start: every reference to the seeded test things (read-only map, 16 Dec 2026, at b689680)

Scope: `cam-laptop`, `cam-clip`, `cam-rtsp-1`, `zone-desk`, `zone-chem`, "Laptop webcam", "Walk-through clip",
"Test camera 1", "Test restricted area", "Chemistry lab", `VG_RTSP_1`, the footage clip, and the flags
`-Clip` / `--clip` / `-Mock` / `--mock` / `VG_MOCK` / `VG_CAMERAS`. Greps ran over the whole tree (code, tests, scripts,
docs, web, mobile, tools, launchers, yaml). Nothing was edited. Line endings are called out where they matter (the CRLF trap).

How the test claims below were proven, not guessed: a copy of `engine/` + `models/` was made in the scratchpad, its
`engine.yaml` was emptied (`cameras: []`, `zones: []`, `areas: {}`), and every test file was run against it, then the
failing files were rerun against an untouched copy. A failure that also fails on the untouched copy is NOT counted.
The copy had no `web/`, `tools/`, `launch.sh`, so tests that read those fail in both copies (artifact, ignored; listed in 7.3).

## 0. Headline

1. **`vgconfig.load()` accepts an empty roster.** `engine.yaml` with `cameras: []`, `zones: []`, `areas: {}` loads clean
   (`config.py:1753-1757` reads `raw.get("cameras") or []`, `:1778-1781` the same for zones, `:1797-1800` for areas). There is no
   "at least one camera" or "at least one zone" check anywhere in `config.py`. Verified by loading it: 0 cameras, 0 zones, `{}` areas.
2. **Emptying `engine.yaml` breaks exactly 6 test files, 41 tests (2 + 7 + 5 + 12 + 14 + 1)** (section 4), all because a fixture or test reads
   `vgconfig.load().cameras` and expects `cam-laptop`. Every one is fixed by building a camera inside the test. Nothing else in the
   suite notices.
3. **The real finding is not in the tests.** Five product paths look a camera up in the YAML list only, not in the roster that
   includes cameras added in the console (`live.py:5339`, `7531`, `7547`, `7780`, `8365`, plus `5254` and `7603`). Today the yaml seed
   hides this. With an empty yaml, **every camera is console-added, so these paths refuse every camera.** Visible effects: the
   Record button answers "There is no camera 'x'" (`live.py:8365`), Track-a-person legs and sweeps refuse
   (`7547`, `7780`), Ask "who was at <place>" finds no cameras (`5254`), the clip behind an answer refuses (`5339`). See section 5.
   Must be fixed in the same change as emptying the yaml, or the empty install ships broken for its first real camera.
4. **The Jetson is safe from the yaml change.** `tools/deploy-to-jetson.ps1:31,34` and `tools/vg-helper.sh:32` both exclude
   `engine/engine.yaml` from every update; the Jetson keeps its own. This PC's dev database keeps its rows (yaml cameras only seed;
   console-made cameras and areas live in the database).
5. **`VG_MOCK` is load-bearing in four test/tool places, not only in the launchers.** The boot tests and `engine/tools/smoke.py`
   use it to start the real lifespan with no camera, no models and no database. Removing it needs a replacement (a `VG_CONFIG`-style
   override; `load()` has none, section 6). Without one, the boot test would open the dev database at `engine/data/visionguard.db`.
6. **There is no clip camera in git.** `engine/data/` is gitignored (`.gitignore:37`); the footage and its 21-point sidecar exist only on
   this PC (`engine/data/footage/walk-through_cam-laptop_20260805-121705.{mp4,json}`). Tests that use it already skip when absent
   (`test_track_page.py:1397-1402`). Keep it as pytest data; the only change is renaming nothing.
7. **`.claude/launch.json` is not tracked in this worktree** (`git ls-files` finds no `launch.json`). The preview launch config lives in
   the main checkout only (memory note: preview_start reads the main checkout's). It was not read (E:\VisionGuard is off limits). The
   owner or the main session must check it for `-Mock` / `-Clip` arguments.

## 1. engine.yaml (CRLF file, 684 lines: edit as bytes, `git diff --stat` after)

| Lines | What it is | Becomes |
|---|---|---|
| `engine.yaml:10` `site_name:` | blank already | keep (honest) |
| `:26-31` `hours:` 06:30 to 16:00, late 08:00, `term_from 2025-09-01`, `term_to 2026-06-20` | school hours and a term that **ended in June**; the Settings page saves over it in the database, so this is only the first-run value | owner decision: keep the hours (needed to compute arrivals); blank `term_from` / `term_to` (the parser allows `""`, `config.py:729-746`) so no fake term shows. Do not guess. |
| `:189` comment "Only the demo console (-Mock) still reads `plan`" | stale once demo is gone | delete the sentence; `plan:` on `:191` is still read (`ask.plan`), keep |
| `:286` comment `cam-rtsp-1: "101"` (archive.channels example) | example only | change to a neutral id (`cam-1`) or drop |
| `:468-471` `areas:` with `Main entrance: capacity: 40` ("measured: the entrance hall holds ~40") | fake site data tied to the webcam | `areas: {}`. Loader accepts it; capacity then shows no percentage, which is the documented honest state (`config.py:557-566`) |
| `:499-559` `cam-laptop`, "Laptop webcam", `webcam:0`, area "Main entrance", `gate: 1`, `direction: entry`, `faces: true`, features attendance/counting/intrusion/track/vehicles | the seeded webcam | delete. Its long feature comment (`:507-533`) is useful teaching text: move to `engine/README.md` or a docs page before deleting |
| `:553` comment `neighbours: [cam-rtsp-1]` | dangling after the delete | delete with the block |
| `:556-578` `cam-clip` "Walk-through clip", `file:engine/data/footage/walk-through_cam-laptop_20260805-121705.mp4`, `enabled: false`; comments `:565`, `:578` mention `.\dev.ps1 up -Clip` | clip camera, owner decision 2 | delete |
| `:580-596` `cam-rtsp-1` "Test camera 1", `${VG_RTSP_1:rtsp://127.0.0.1:8554/unset}`, fps 2, the worked example of "2 not 5" (`:585-594`) | seeded RTSP camera | delete; move the fps teaching comment (`:585-594`) up into the generic `cameras:` header comment (`:475-498`) as a neutral example |
| `:597` blank, then `cameras:` becomes `cameras: []` | | keep the header comment block (`:472-498`), it documents `source:` types. Rewrite its `file:path/to.mp4` line (`:480`): `file:` sources are still accepted by `CameraSource`, only no longer shipped (decision: leave the source type, it is a developer tool, or remove; owner choice) |
| `:610-631` `zones:` `zone-desk` "Test restricted area" (camera `cam-laptop`) and `zone-chem` "Chemistry lab" (camera `cam-rtsp-1`, mon-fri 08:00-16:00) | seeded danger areas | `zones: []`. Header comment `:598-609` keep |
| `:637-648` `stations:` | **thresholds only** (`leave_confirm_seconds` etc.), not stations; the stations themselves are drawn in the console and live in the database (`:633-636`) | keep. Not fake data |
| `:650-684` `remote`, `auth`, `website`, `push` | product settings, no site data. `remote.app_origin` is the real site | keep |
| `:232-277` `alerts:` | policy numbers, `console_url: ""`, no recipients (recipients are in the database) | keep |
| `:165-231` `ask:` (`provider: local`, Gemma weights path) | product setting | keep |
| plates / models / `vehicles:` | no seeded plates; `vehicles.dedupe_seconds` is a threshold | keep |

Other yaml sections with fake site data: **only `hours.term_*` and `areas`**. There is no seeded person, plate, room, station, event or
recipient anywhere in the yaml.

`engine/.env.example:3-12` uses `VG_RTSP_1` as the worked example for a camera password, and says "adjacent British School project"
(`:4`). With no camera referencing `${VG_RTSP_1}` the example still teaches the pattern. Either keep it as a documented example or reword
to "reference it from a camera's `source:` as `${VG_RTSP_1}`" (it is then no longer used by anything shipped). Not a test dependency:
`test_developer_data.py:17,25` and `test_vapid_keys.py:41,45,71` only use the string as sample .env content. Keep.

## 2. Product code (engine/vg, engine/tools)

| file:line | What | Becomes |
|---|---|---|
| `config.py:1712-1740` `_apply_camera_override`; call `:1776`; comment `:1759-1762` | `VG_CAMERAS=cam-clip,...` switches cameras on/off. Exists only for `dev.ps1 -Clip` (`:1715` says so). With an empty yaml a leftover `VG_CAMERAS=...` in a shell would raise `ConfigError` "names unknown camera(s)" at startup | **delete** the function, the call and the comment. No test covers it (`git grep VG_CAMERAS` finds only dev.ps1, launch.sh, config.py). CRLF file |
| `app.py:224` `_store: Store = MockStore()` | module-default store | the empty/bare store (other note: `empty-store.md`). Not a seeded id, but the path that serves fixtures |
| `app.py:274-278` docstring "Set `VG_MOCK=1` to skip capture entirely and serve fixtures" | | delete the sentence |
| `app.py:283-290` config load failure: "config failed to load, serving fixtures", `cfg = None` | the "no config" fallback | serve the bare store and surface the config error on System Health (rule 8); message must stop saying fixtures |
| `app.py:374` `developer_error = "the engine runs without its database (demo mode)"` | | reword: no "demo mode" exists afterwards |
| `app.py:376` `if cfg is not None and os.getenv("VG_MOCK") != "1":` | the mock switch | `if cfg is not None:` and dedent (large block, CRLF) |
| `app.py:826-840` banner "FACE RECOGNITION IS NOT RUNNING ... DEMO FIXTURES" (critical log) and `:840` "serving mock fixtures (VG_MOCK=1 or no config)" | on an empty install this critical line fires on every start (no camera has `attendance`, `:1113-1117`) | reword: "recognition is off: no camera has the attendance feature". An empty install must not log a critical |
| `app.py:1161` comment "silently falls back to MockStore fixtures" | history | reword |
| `app.py:3504` comment "(MockStore) still ..." | | reword |
| `schemas.py:773` "`MockStore` still reads it, so demo mode keeps working" (CRLF) | | reword |
| `schemas.py:1092-1098` `DataState.DEMO = "demo"` (CRLF) | the only emitter is `MockStore.capabilities()` (`store.py:1491`) | delete the member once MockStore leaves the running path. Then also `web/src/services/wire.ts:512-513` and `mobile/src/services/wire.ts:512-513` (`DataState = 'live' | 'unavailable' | 'demo'`, CRLF, kept byte-identical by `tools/check_parity.py`), the `'demo'` branches in `web/src/components/ui.tsx:179`, `web/src/components/AlertBell.tsx:209`, `mobile/src/components/ui.tsx:257`, `mobile/src/pages/Alerts.tsx:41,55`, `mobile/src/pages/Tools.tsx:108`, and i18n key `'state.demoData'` (`web/src/i18n/en.ts:904`, `mobile/src/i18n/en.ts:904`, plus `keys.ts` and `ar.draft.ts` in both). Tests that assert it: `test_no_fixtures.py:81,102-107` |
| `live.py:3,13` module docstring "subclasses `MockStore` ... still inherited ... honest to-do list" | | rewrite (see `empty-store.md`) |
| `live.py:6146-6151` System Health text "Counting and intrusion are showing DEMO DATA." | **false today** (LiveStore no longer serves demo data); shown when people detection fails to start | reword to the true state ("not running"); rule 4 |
| `live.py:5106-5108` docstring "demo is MockStore's answer ... VG_MOCK=1" | | reword |
| `live.py:4442-4443` comment "keeps whatever the fixtures said, so the demo areas still render" | | reword |
| `store.py:585,620-621,648-649,741,1020,1767` `Chemistry lab`, `i-chem`, "Chemistry lab - door", "Chemistry lab entered out of hours" | **MockStore fixture rows** | move with the class to the test double (`engine/tests`), see `empty-store.md` |
| `store.py:1273,1587` "demo mode has no cameras" strings; `:1851` "exercised with `-Mock`" | fixture-only text | go with the class |
| `ingest/source.py:707`, `identity/enrolment.py:383`, `identity/appearance.py:7` | comments quoting "measured on the walk-through clip" | keep (measurement history, not a reference to a seeded camera) |
| `api/app.py:5428`, `web/src/services/api.ts:1332`, `mobile/src/services/api.ts:1332`, `web/src/i18n/en.ts:852`, `mobile/src/i18n/en.ts:852` | the words "laptop webcam" in the enrolment tip ("a camera people walk past recognises better than a laptop webcam") | keep: advice text, not the seeded camera |
| `engine/tools/serve.py:90-95` | prints "mode see the startup log"; already neutral | keep |
| `engine/tools/measure_track.py:21` docstring example `--camera cam-clip` | | change example to `cam-1` |
| `engine/tools/record.py:21,27` docstring examples `--camera cam-laptop`; `:91` lists cameras; `:159,168-170` | the "no enabled camera in engine.yaml; pass --source" branch already exists | change examples to a neutral id; behaviour already right |
| `engine/tools/benchmark.py:96,312,456,760,799,810,821,902-904` own `--clip PATH` | a **different flag**: it takes a path to any recording, defaults to the labelled clip | keep. It is a developer measuring tool, not a VG camera. Update only the line `:904` help text if the clip is renamed |
| `engine/tools/compare_detections.py:303` | comment about the labelled clip | keep |
| `engine/tools/ask_write.py:7,127,142` | runs `MockStore.ask` against the demo site's data | import the test double instead (it is a tool built on the fixtures); or delete the tool if the Ask-writer eval moves to tests. Owner/planner call |
| `engine/tools/smoke.py:16-22,92,99` | boots the real process with `VG_MOCK=1 VG_STRICT=1` | needs the replacement in section 6 |

Doctor (`dev.ps1:168-262`): the probe prints one `CAM` line per camera (`:219-221`) and prints nothing when there are none. It will say
"config engine.yaml parses" and be silent about cameras. Add one line: `no cameras yet (add them in the console)` as an info, not a
problem. It does not count as a failure today and must not start to.

## 3. Launchers, shortcuts, CI (all LF)

| file:line | What | Becomes |
|---|---|---|
| `dev.ps1:7-8` synopsis lines for `-Mock`, `-Clip` | | delete both |
| `dev.ps1:30-36` `[switch]$Mock`, `[switch]$Clip` params | | delete (passing the old switch then errors loudly, which is wanted) |
| `dev.ps1:93` `Write-Info '.\dev.ps1 up -Mock -AllowSystemPython'` (the "venv missing" hint) | | `.\dev.ps1 up -AllowSystemPython` |
| `dev.ps1:316-322` `if ($Mock) { $env:VG_MOCK = '1' ...} else { Remove-Item Env:\VG_MOCK }` | | delete the `if`; keep one `Remove-Item Env:\VG_MOCK` for a polluted shell for a release or two, or drop it |
| `dev.ps1:333-338` `if ($Clip) { $env:VG_CAMERAS = 'cam-clip' ...} else { Remove-Item Env:\VG_CAMERAS }` | | delete the `if`; keep the `Remove-Item Env:\VG_CAMERAS` for the same reason (else a stale value hard-fails startup unless section 2's override is deleted too; after deletion the variable is simply ignored, so drop it) |
| `dev.ps1:489-491` comment "VG_MOCK, so it opens no camera and needs no weights" (smoke step of `test`) | | reword once smoke has its replacement |
| `dev.ps1:527-528` help text for `-Mock`, `-Clip` | | delete both lines |
| `launch.ps1:23-24` usage comments; `:33-34` `[switch]$Clip`, `[switch]$Mock` params; `:248-249` comment about splatting `-Mock`; `:264` `up -Clip:$Clip -Mock:$Mock -Mobile:$Mobile -AllowSystemPython:$system` | | remove the two params, the two usage lines, and the two arguments on `:264`. The desktop shortcuts pass **no** arguments (`launch.ps1:20`, `tools/install-shortcut.ps1`), so no shortcut changes. `-Mobile` and `-NoBrowser` stay |
| `launch.sh:8-9` usage; `:32-33` `MOCK=0`, `CLIP=0`; `:37-38` `--mock`, `--clip` cases; `:84-90` the "already running ... cannot be started with --clip or --mock" refusal (`fail ... --clip or --mock`); `:105-106` `export VG_MOCK=1` / `export VG_CAMERAS=cam-clip` | | delete all of it. The `:88-90` block `if [[ $MOCK -eq 1 || $CLIP -eq 1 ]]` goes, the surrounding "already running: just open the window" behaviour stays (it is the Jetson Desktop icon path). **LF file, `bash -n` must still pass**. Unknown args then fall to the existing `-h|--help` / error branch: check what `*)` does |
| `launch-dev-console.ps1`, `launch-jetson.ps1`, `tools/install-shortcut.ps1`, `tools/install-shortcut.sh`, `tools/deploy-to-jetson.ps1`, `deploy/linux/visionguard.service` | grep finds no `-Clip`, `-Mock`, `VG_MOCK`, `VG_CAMERAS`, `cam-*` | no change. The `.lnk` shortcuts and the Jetson menu entry carry no clip/mock flags |
| `.github/workflows/ci.yml:11` "including the labelled-clip regressions" | CI has no footage (gitignored), so those tests already skip | reword to "labelled-clip regressions run where the clip exists" or leave |
| `.github/workflows/ci.yml:92-97` step "strict-mode smoke start", comment "VG_MOCK=1 + VG_STRICT=1" | | follows smoke's replacement (section 6) |
| `.claude/launch.json` | not tracked here, not readable | **owner/main session to check** (see 0.7) |

## 4. Tests that break when engine.yaml is emptied (proven by running them)

All six build their camera from `vgconfig.load()`. Fix = a test-local config: `dataclasses.replace(vgconfig.load(), cameras=(...), zones=(...))`
with `CameraConfig.parse({...}, "cameras[0]")` (`config.py:378` area, same call `test_camera_removal.py` and `test_ingest.py:296` already use).
Suggest one shared helper `engine/tests/seeded.py` (or in `conftest.py`, LF) returning a config with a named gate webcam camera, so the six
share it instead of re-inventing it.

| Test file | Failing after emptying | Why (line) | How it should get its camera |
|---|---|---|---|
| `test_config.py` | `TestShippedConfig::test_loads` (`:221` `assert loaded.cameras`); `TestGateCameras::test_the_shipped_config_has_one_gate_camera` (`:367`) | assert the shipped yaml has cameras / exactly one gate | **Rewrite, do not delete.** `test_loads` becomes "the shipped file loads and ships NO cameras, zones or areas" (the owner's rule, now guarded). Move the one-gate-camera check to a test that parses an inline camera dict; the gate parser itself (`camera(features=...)` helper, `:355-364`) is already tested inline |
| `test_plates_v2.py` | `TestGone::test_the_inside_counts_drop`; `TestPlateReaderTrouble::test_every_gate_camera_dead_is_unavailable_too`, `::test_system_health_stays_200` (fail); `::test_the_trouble_names_the_camera_and_says_out_of_memory`, `::test_every_gate_camera_failing_is_unavailable_with_the_reason_and_no_counts`, `::test_the_plate_stage_for_a_wholly_failing_reader_gives_the_reason` (setup errors, `StopIteration`); `TestPlatesAreFullPrecision::test_a_yaml_asking_for_half_and_a_plan_still_builds_fp32` (`:900-901` "engine.yaml has a gate camera") | `gate_app` fixture (`:80-100`) takes `cfg.cameras`; `:88` registry from `cfg.cameras`; `:900` roster from `cfg.cameras`; `:125` writes rows for `cam-laptop`; `:106,117` only read `.timezone` (fine) | `gate_app` and the `:900` test take a config with one gate-1 entry camera. The id string `cam-laptop` at `:125` can stay a plain label but should match the new camera id |
| `test_vehicles_api.py` | `TestMovements::test_with_no_exit_camera_pairing_is_false`, `::test_with_no_exit_camera_no_figure_is_offered_for_inside`, `::test_a_gate_row_says_pairing_is_unavailable_rather_than_zero`, `::test_a_gate_with_nothing_through_it_still_appears`; `TestAskingAboutADay::test_a_malformed_day_is_refused[/vehicles/gates]` | `:369` store from `cfg.cameras`; the docstring `:357` states "`cam-laptop` is a gate camera with `direction: entry` and no exit"; rows written at `:420,659,739` for `cam-laptop` | same shared config. `:325,333,946,954,960` use `cam-laptop` as a bare id against `bare_live_store` / `MockStore` and pass unchanged |
| `test_vehicle_overlay.py` | 12 setup errors, every test in `TestAPlateReachesTheScreen` and `TestTheColourSaysWhatTheRegisterSays` (`IndexError`) | `:82` `next((c for c in cfg.cameras if c.gate), cfg.cameras[0])` | same shared config (one gate camera) |
| `test_track_page.py` | 14: `TestTheLegEndpoints` x4 (`test_a_leg_is_audited_then_queued`, `test_chunk_urls_grow_and_serve_bytes`, `test_no_estimate_until_somebody_measures`, `test_an_estimate_appears_once_measured`), `TestSweepEstimates` x5, `TestSweepsRun` x3, `TestASweepThatLookedAtNothingSaysSo::test_the_count_reaches_the_wire`, `TestALegSurvivesAGapAtTheFront::test_the_gap_count_reaches_the_wire` | `leg_app` fixture builds `LiveStore(config=vgconfig.load(), registry=CameraRegistry([]), ...)` at `:1677,1906,2397,2683` and posts `cam-laptop` (`:1691,1921,2022,2038,2409,2445,2459,2692`); the store checks `self.config.camera(req.camera_id)` (`live.py:7547`) and `_sweep_cameras` (`live.py:7780`) and refuses | a config with that camera (id may stay `cam-laptop` as a label or become `cam-a`). **These 14 are also the regression test for section 5**: once the product looks cameras up in the roster, the tests can instead put the camera in the `CameraStore` / registry, which is closer to a real empty install |
| `test_recording.py` | `TestWhatTheConsoleIsTold::test_a_dark_camera_is_refused_before_it_wastes_fifteen_seconds` (`:313` `bare_live_store.config.cameras[0]` -> `IndexError`) | needs a configured camera that sends no frames | add the camera to a local config |

Also failing in the untouched copy (so NOT caused by emptying): `test_recording.py::TestTheWaysItCanLie::test_a_forgotten_recording_stops_itself_and_says_why`
and `test_rooms_api.py::TestAlerts::test_attention_follows_the_newest_episode_not_an_old_answer` (the known timing flakes; memory
"Flaky timing tests"), `test_config.py::...::test_declared_model_weights_exist_on_disk` (copy has partial weights).
`test_website_report.py::TestAgainstARealServer::test_a_normal_pace_keeps_reporting` failed once under the 10-way parallel run and passed
alone on both copies: timing, unrelated.

### 4.1 Tests that still PASS after emptying but now prove nothing (vacuous: fix when touching)

| file:line | Why vacuous |
|---|---|
| `conftest.py:78-93` fixture `live_ish_store` ("with its cameras actually configured", `CameraRegistry(cfg.cameras)`) | now has zero cameras. Users: `test_camera_wall.py`, `test_no_fixtures.py` (the "a live capability offers no excuse" check, `:78-81`, has nothing to check). Give it a camera |
| `conftest.py:63-75` `bare_live_store` docstring "with cameras configured" | after emptying it is a fresh install, which is what it should model; fix the docstring; tests needing a camera add one |
| `test_workload.py:773-775` `for camera in cfg.cameras: assert live_capture/face_gate` | loops over nothing. The 38-line `TestShippedConfig` sibling `:765-771` still checks `patrol_hz` and `bags.accelerate` and is fine; move the camera-field loop to a parsed inline camera |
| `test_shell_v2.py:556` `assert not any("weapons" in c.features for c in vgconfig.load().cameras)` | `any([])` is False, always passes |

### 4.2 Tests that mention the seeded ids but need NO change (they build their own objects)

`test_areas.py:251-261,293,299,334-337` (self-made `ZoneConfig` named `zone-desk` / `zone-chem`: the one-time yaml import test; keep, optionally
rename ids so a search for the seeded ids finds nothing; the import behaviour itself must stay for existing sites, `app.py:1701`
`yaml_zones=cfg.zones`), `test_camera_removal.py:30-67,61` (`SimpleNamespace` config, own camera), `test_ingest.py:296-325`,
`test_source.py:207,218` (webcam source, `@pytest.mark.camera`), `test_api.py:359-372` and `test_camera_wall.py:226-238` (`/cameras/cam-laptop/detections`
against `MockStore`: change only with the store split), `test_vehicle_alerts.py:77`, `test_vehicles_store.py:586,599`, `test_live_readings.py:230`
(comment), `test_enrolment.py:199` (comment), `test_lost_bag.py:476`, `test_vehicle_voting.py:534`, `test_weapons_live.py:1340`,
`test_zones_live.py:470` (comment), `test_zones.py:102` and `test_alerts.py:177` (strings), `test_developer_data.py:17,25`, `test_vapid_keys.py:41,45,71`
(`VG_RTSP_1` as sample .env text), `test_ask_lookups.py:83,111,121`, `test_ask_writer.py:88` ("Chemistry lab" as a place string).

**Ask corpus data** (`tests/data/ask_questions.yaml:39,134`, `ask_questions_wide.yaml:45,172,178,186,206,344`, `ask_questions_holdout.yaml:30,63-64`,
`ask_conversations.yaml:41`): "Chemistry lab" is a place name in the parser's evaluation sentences, matched against the fixture store's
zone names. It is test data. Keep it. Do not edit the holdout file (memory: never tune on hold-out).

### 4.3 Tests that exist to assert the OLD behaviour (rewrite or delete, not just repoint)

| file:line | Asserts | Becomes |
|---|---|---|
| `test_shell_v2.py:802-804` `assert "--mock" in text and "--clip" in text and "--no-browser" in text` (`TestLinuxScripts`) | the launcher HAS the flags | assert `--mock` and `--clip` are **absent** and `--no-browser` present. CRLF file |
| `test_shell_v2.py:810-818` `assert "fail" in already and "--clip" in already` ("a --clip/--mock it cannot honour still says so") | the already-running refusal mentions `--clip` | drop the second half: with the flags gone the already-running branch just opens the window |
| `test_no_fixtures.py:102-107` "VG_MOCK serves fixtures on purpose" `MockStore().capabilities()` all `DEMO` | the demo store admits it | goes with the fixtures-out-of-production change; keep only if the test double keeps `capabilities()` |
| `test_vehicles_api.py:94-` `TestTheMockStoreDoesNotInventVehicles` ("VG_MOCK=1 means the whole store is fixtures") | the mock store invents no vehicles | rename/retarget to the bare store |
| `test_alerts_api.py:365-369`, `test_alerts_feed.py:277`, `test_ask.py:619-620`, `test_sources.py:193-196` `LiveStore.x is not MockStore.x` / `LiveStore.ask is MockStore.ask` | guards against a LiveStore method falling through to fixtures | retarget at the new base class (for `ask`, `ask is Base.ask`); the "is not fixture" guards become structurally impossible once the fixtures are not in LiveStore's MRO: keep one test that asserts `MockStore` is not in `LiveStore.__mro__` |
| `test_smoke_start.py:25,68-69,89-90,105` (`VG_MOCK=1` in three boot tests; docstring `:10,25`), `test_ask_clips.py:179` (`monkeypatch.setenv("VG_MOCK", "1")`) | boot the lifespan without cameras/models | section 6 |

Importers of `MockStore` (~85 test files, `set_store(MockStore())` is the common idiom, often only as the teardown reset) are covered by
`empty-store.md` (test double under `engine/tests`). They contain no seeded camera ids.

## 5. Product code that assumes engine.yaml has the camera (found by emptying it)

These are the "does anything assume yaml has cameras" answers. None crashes on an empty list; the bug is that they look **only** at
`self.config.cameras` (the yaml) and never at the roster (yaml + console-added, `merge_cameras(cfg.cameras, cameras.all())`, `app.py:414`).

| file:line | What | Effect on an empty install, every camera console-added |
|---|---|---|
| `live.py:8365` `start_recording`: `if self.config.camera(camera_id) is None` -> "There is no camera" | Record button | **cannot record any camera** (the `RecordControl.tsx` work in the main checkout rides on this) |
| `live.py:7547` `start_leg`: `self.config.camera(req.camera_id) is None` -> `NothingThere` | Track a person, legs | refuses every camera |
| `live.py:7780` `_sweep_cameras`: `known = {c.id: c for c in self.config.cameras if c.enabled}` | sweeps | "None of those cameras are configured and switched on." |
| `live.py:5339` the clip behind an answer: `self.config.camera(req.camera_id)` | Ask clips | "There is no camera" |
| `live.py:5254` `_cameras_at(place)`: iterates `self.config.cameras` | Ask `seen_at` / headcount by place (`:5267,5302`) | no cameras at any place, so "nobody seen" answers |
| `live.py:7603` `next_to_warm(anchors, index, list(self.config.cameras), ...)` | archive pre-warm | nothing to warm |
| `live.py:7531` `_camera_name`: `self.config.camera(id)`; `:7523` falls back to registry first (fine) | names in the audit log | audit shows the raw id for a console camera |
| `live.py:964` `_zone_overlay`: `self.config.zones_for(camera_id)` | live zone outline on a tile | only yaml zones draw; console-made zones come from the area store, so check which one the tile should read |
| `live.py:4439` `self.config.areas.get(area)` capacity | People Counting % | yaml-only capacity; with `areas: {}` no percentage until capacity is stored elsewhere (honest per rule 5, but check the console can set capacity at all) |
| `live.py:1142` `remove_camera` (`forget_configured` only for yaml cameras) | removal | correct as written; with an empty yaml it is simply never taken |

Fix shape: one helper `LiveStore._camera_config(camera_id)` already exists (`live.py:1160-1166`: running worker, then disabled, then yaml).
Make the five `self.config.camera(...)` lookups call it, and `_cameras_at` / `_sweep_cameras` / `next_to_warm` iterate
`self.registry.configs()` plus disabled. This is an engine change that is *required by* the empty start, not optional polish.

Everything else is already empty-safe: `FeatureWorker.start` starts no thread for zero cameras (`features/base.py:177-180`, `app.py:1070`);
`_start_enrolment` loads the face model with no camera on purpose (`app.py:~411`); recognition/patrol/tracking return `None, ...` with an
info log when no camera qualifies (`app.py:1113-1117,1580-1582,1622-1625`); the licence needs no cameras (`licence/state.py:39`
`FREE_PLACES = 10` is a ceiling); `remote/report.py:159` handles an empty roster; `tools/record.py:168-170` and `measure_track.py:115-117`
print "no camera" and exit 2. The developer console and the website read the engine's own report, not the yaml (no `cam-*` anywhere under
`engine/vg/developer`, `web/src/devconsole`, `website/`). Health stays 200 (rule 7): `bare_live_store` is already that state and
`test_smoke_start.py:89-103` asserts it.

Honest-empty states still to verify on screen once built (rule 4/8, owner decision "honest no cameras yet on every page"): the recognition
critical banner (`app.py:826-840`, above), `app.state.recognition_error` text "no camera has the 'attendance' feature", and the doctor line.

## 6. VG_MOCK replacement for the boot path (needed before the flag can go)

`VG_MOCK` currently gives the boot tests and CI three things at once: no camera, no model weights (CI has none), and **no database**
(the LiveStore branch opens `engine/data/visionguard.db`, `app.py:381-383`, and `_start_enrolment` loads SFace). With an empty yaml the
first is free; the other two are not. Users: `engine/tools/smoke.py:16-22,92,99`, `test_smoke_start.py:68-69,89-90,105`,
`test_ask_clips.py:179`, `dev.ps1:489-491`, `ci.yml:92-97`.

`vgconfig.load()` takes a `path` argument but the lifespan always calls it with none (`app.py:~281`, `config.py:1744` default
`ENGINE_DIR / "engine.yaml"`), and there is no environment override. Smallest honest replacement: a `VG_CONFIG` variable read by
`load()` when `path` is None, pointing at a throwaway yaml with an in-temp `storage.database_url` / `clips_dir` / `footage_dir`, empty
cameras, and models absent. Then the boot test runs the real lifespan against a temp store; whatever fails to start says so (rule 8)
and `VG_STRICT=1` would make smoke fail on a code bug, as today. Without it, dropping `VG_MOCK` makes `smoke.py` and three boot tests open
the developer's real database and try to load SFace. Models: check that `_start_enrolment` degrades (returns `enrolment_error`) rather than
raises when weights are missing, or CI (no weights) cannot run smoke in strict mode.

## 7. Documentation (live docs only; history in `specs/`, `design/`, `docs/archive/` is left alone)

### 7.1 Files that must change

| file:line | Now | Becomes |
|---|---|---|
| `AGENTS.md:57` | "`MockStore` — the fixtures" | new class name/location |
| `AGENTS.md:124-125` | `.\dev.ps1 up -Mock  # UI work` / `up -Clip  # pipeline work` | delete both; "UI work" now = real console with a real camera (owner: "pages are checked on real data only") |
| `AGENTS.md:139` | "`-Clip`, `-Mock`, `-Mobile` and `-NoBrowser` pass through" | "`-Mobile` and `-NoBrowser`" |
| `AGENTS.md:151` | `./launch.sh --clip  # the labelled recording; --mock for fixtures` | delete |
| `AGENTS.md:171` "Debug against the recorded clip, not the webcam ... 21 labelled ground-truth points" and `:185` "4. For anything touching the pipeline: `.\dev.ps1 up -Clip`" | | reword: the clip is pytest data only (`engine/data/footage`, local, gitignored); step 4 becomes "start the engine with a real camera" and ask Mohamed for a by-eye check |
| `AGENTS.md:~62` table row "`engine/data/footage/` Recorded clips + 21 labelled ground-truth marks — the regression suite" | | keep: still true as test data |
| `README.md:20-21` | `up -Mock`, `up -Clip` lines | delete |
| `STATUS.md:362-363` (CRLF) | same two lines in "Run it" | delete |
| `STATUS.md:36` | "with only `cam-laptop` as gate 1 entry, the page says no exit..." | historical measurement; reword to "a gate camera with direction entry" or leave dated |
| `STATUS.md:30` | "People counting: Real for 'Main entrance' only (the laptop webcam)" | stale after the seed goes: rewrite ("real for any area a camera is assigned to") |
| `STATUS.md:23,35,249,282-294` | recorded-clip camera speed fix; `--clip` benchmark wording (`benchmark.py --clip` stays valid); "`cam-laptop` lists attendance, counting, ... Under `-Clip` it is zero cameras"; `LiveStore.connect_dvr is not MockStore.connect_dvr` | dated notes: leave, add one "16 Dec: engine.yaml ships empty" line at the top of the status table |
| `engine/README.md:47` "Right now: `vg/api/store.py::MockStore` — fixtures..." | | rewrite |
| `engine/README.md:58` `${VG_RTSP_1}` | example | keep as generic example or reword |
| `engine/README.md:75` `record.py --camera cam-laptop ...` | | `--camera <id>` |
| `docs/MANUAL-TEST.md:43,93` (CRLF) | `.\dev.ps1 up -Clip` | `.\dev.ps1 up` with a camera added in the console |
| `mobile/README.md:26` | `.\dev.ps1 up -Clip -Mobile -AllowSystemPython` | drop `-Clip` |
| `docs/PLAN.md:393,532` | "walk-through clip:" and "laptop webcam does not [have low-res substreams]" | dated product decisions; leave |

### 7.2 History, leave alone

`specs/001`..`036` (`research.md`, `context.md`, `quickstart.md`, `tasks.md`, `contracts/*`, `data-model.md`, `evidence/walk_quickstart.py:173`
which PATCHes `/sources/cam-laptop`), `design/**` (the `.dc.html` design mocks use these ids and names as mock data, ~25 hits),
`docs/archive/`, `models/Gate/gate-anpr/**` (a vendored sub-project with its own `camera-aim-test.bat`, `run.py`),
`docs/phone-v2-design-diff.md` (mock data of the design file). `specs/038-nursery-console/research.md` and `notes/rooms-engine.md:145`
mention the footage file path as regression data: still true.

### 7.3 Test failures seen only because of the partial copy (ignore)

`test_area_pictures.py` (2), `test_authorisation.py`, `test_check_parity.py` (2 errors), `test_developer_access.py`, `test_developer_accounts.py`,
`test_on_screen_tiles.py`, `test_page_states.py`, `test_people_v2.py` (2), `test_shell_v2.py` (launch.sh, install-shortcut.sh missing),
`test_stream_release.py` (2), `test_website_account_boot.py` (2), and 3 in `test_track_page.py` (`web/vite.config.ts`, `measure_track.py` path):
all read `web/`, `mobile/`, `tools/`, `website/` or `launch.sh`, which the scratch copy did not carry. They fail identically on the
untouched copy.

## 8. Direction check (what to challenge in the proposal)

* **Agreed**: `engine.yaml` ships `cameras: []`, `zones: []`, `areas: {}` and still validates (proven). `stations:` needs no change.
* **Agreed**: the fixture class leaves the running path and tests import it from `engine/tests`. About 85 test files import `MockStore`;
  most only use it as the default store or reset. See `empty-store.md` for what must stay in the base (the Ask machinery, `_log`,
  `log_access`, `note_enrolment`, the class constants).
* **Challenge 1 (section 5)**: the proposal does not mention the yaml-only camera lookups. Emptying the yaml without fixing them ships
  an install where Record, Track and Ask-by-place refuse the first camera the owner adds. Add it to the same slice, with the 14
  `test_track_page` tests as the regression net.
* **Challenge 2 (section 6)**: `VG_MOCK` is also the only way the boot tests, smoke and CI avoid the real database and models. Removing
  it needs `VG_CONFIG` (or equivalent) first, or "the full test suite passes on a fresh DB" cannot be shown.
* **Challenge 3 (the "no config" fallback)**: an "honest empty base where every method returns empty / unavailable" means about 190
  stubs, and `app.py` probes `getattr(store, "x", None)` in 20 places, so a `__getattr__` catch-all would break the probes. A smaller
  option: the fallback is a `LiveStore(config=<defaults>, registry=CameraRegistry([]))`, which is exactly `bare_live_store` and is already
  proven honest-empty (`test_no_fixtures.py`, `test_smoke_start.py:89-103`), plus the config error shown on System Health. `EngineConfig`
  has defaults for every field except `site_name, timezone, hours, api, storage, cameras, zones, models` (`config.py:1666-1678`), so a
  `vgconfig.defaults()` is a few lines. Decision for the planner; `empty-store.md` covers the same fork.
* **Not in the proposal, found**: `DataState.DEMO` and its front-end branches and i18n key (section 2); the false "DEMO DATA" text at
  `live.py:6150`; the critical "DEMO FIXTURES" log on every empty start (`app.py:835`); `hours.term_*` ended in June (section 1);
  `launch.sh` / `test_shell_v2.py` assert the flags exist (section 4.3).

## 9. Order that keeps the suite green (suggested)

1. Add `VG_CONFIG` (or equivalent) and move smoke / boot tests off `VG_MOCK`. 2. Fix the yaml-only lookups (section 5). 3. Add the shared
test config helper; repoint the six test files (section 4) and the four vacuous spots (4.1). 4. Move the fixture class to `engine/tests`,
retarget the `is not MockStore.x` guards (4.3). 5. Empty `engine.yaml`; delete `_apply_camera_override`. 6. Delete the flags from `dev.ps1`,
`launch.ps1`, `launch.sh`; flip `test_shell_v2.py:802-818`. 7. Drop `DataState.DEMO` (web + mobile + parity). 8. Docs (7.1). 9. Run
`python -m pytest engine` (count must not drop below the baseline minus deliberately deleted tests), `npx tsc -b --force` in `web` and
`mobile`, `python -m pyflakes engine/vg engine/tools engine/tests`, `python tools/check_parity.py`, `bash -n launch.sh`.
