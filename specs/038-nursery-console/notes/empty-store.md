# Empty start: MockStore against LiveStore (read-only map, 16 Dec 2026, at b689680)

Scope: `engine/vg/api/store.py` (`MockStore`, 193 methods: 160 public, 33 private, store.py:414-2743),
`engine/vg/api/live.py` (`LiveStore`, live.py:245), mixins `api/incidents.py` (`IncidentsMixin`), `api/insights.py` (`InsightsMixin`).
MRO: `LiveStore(InsightsMixin, IncidentsMixin, MockStore)` (live.py:245). Method sets were computed by AST, not by eye.

## 0. Headline (changes the proposed direction)

1. **No public method of MockStore that carries fixtures is reachable through a LiveStore.** Of 160 public methods, 151 are overridden
   (135 in LiveStore, 12 in IncidentsMixin, 4 in InsightsMixin). The 9 that are not are *real shared code, not fixtures*:
   `ask`, `ask_refresh`, `ask_usage`, `ask_chats`, `ask_chat`, `save_ask_chat`, `delete_ask_chat`, `log_access`, `note_enrolment`
   (plus private `_log`, `_developer_setting`, `_developer_mode`, and the `_ask_*` helpers). `ask` holds no data and is deliberately
   shared (store.py:2074-2088, test_ask.py:619 asserts `LiveStore.ask is MockStore.ask`).
2. **So the "to-do list" in live.py:13 is already empty.** `super()` appears once outside `__init__`: live.py:4523 `audit()` -> `MockStore.audit`
   (store.py:2035), which is the real in-memory audit list, not a fixture. live.py:285 `super().__init__()` is the other.
3. **Fixtures still ride along inside every LiveStore, unused.** `MockStore.__init__` (store.py:423-436) builds `_zones` (`_build_zones` :581),
   `_breaches` (:617), `_weapons` (:1040), `_attention` (:1763), `_sources` (:1434), `_people` (:1612), plus `_rng`, `_site`, `_seed_hours`,
   `_follow`, `_follow_audit`. grep `self\._(zones|breaches|weapons|attention|sources|people|rng|site|seed_hours|follow|follow_audit)` over
   live.py, incidents.py, insights.py: **zero hits**. Nothing outside store.py reads them either (checked engine/vg and engine/tools).
   `_started` (store.py:427) is read only by `MockStore.health`; LiveStore keeps its own `_started_at` (live.py:422).
   Dead weight, and a trap: any new LiveStore method that forgets to override gets fixtures with no error.
4. **Fixtures can reach production in exactly four ways** (section 3): the module default `_store` (app.py:224), the config-failed path
   (app.py:283-290 leaves `_store` untouched), `VG_MOCK=1` (app.py:376), and TestClient apps that never run the lifespan.
5. **Class-level constants LiveStore reads from MockStore** (must survive the split, they are not fixtures): `CAPABILITIES` tuple
   (store.py:1461; read at live.py:5167), `developer = None` (store.py:2040; the lifespan assigns it), `NO_ARCHIVE` (:1339),
   `NO_CAMERAS` (:1591), `NO_RECORDED_VIDEO` (:2570). Module level: `TODAY` (:49, "demo day", read once at import), `at()` (:52, fixtures only),
   `now()`, `TZ_OFFSET_MINUTES` (:35, imported by app.py:48 and used at app.py:4395/4966), `SCHOOL_NAME` (:38), `CAMERA_TOTAL` (:50),
   `_recount` (:~100, imported by live.py:57), the exception classes (`SubsystemUnavailable` etc., imported everywhere), `_ask_blocks` helpers (:2745+).

### Verdict on the proposed direction

- Right: LiveStore must stop subclassing the fixture class; the fixture class becomes a test-only double; app default and fallback must not be fixtures.
- **Challenge: do not hand-write a second 151-method "honest empty" class.** LiveStore already *is* the honest empty store: `bare_live_store`
  (conftest.py:63-78: `LiveStore(config=cfg, registry=CameraRegistry([]))`) answers every page with empty / unavailable-with-reason, and
  test_no_fixtures.py proves it for ~25 getters. A second implementation would duplicate those answers and drift (the exact failure the audit warns about).
  Cheaper and truer: 
  - **`StoreBase`** (new, ~300 lines, non-fixture code moved out of MockStore): `_log`, `_audit`, `audit`, `log_access`, `note_enrolment`,
    `developer`, `_developer_setting`, `_developer_mode`, `CAPABILITIES`, `NO_*` strings, and the whole `ask*` block (store.py:2089-2743, ~650 lines).
    `LiveStore(InsightsMixin, IncidentsMixin, StoreBase)`. live.py:4523 `super().audit` stays valid.
  - **No-config / default store = a bare `LiveStore`** where a config exists (the default `_store` can be built lazily from `vgconfig.load()`; with the
    empty engine.yaml this is cheap and is precisely `bare_live_store`).
  - **Only the config-failed case needs a tiny `UnavailableStore`** (no config object exists to give LiveStore): see section 4 for the 6 methods it must
    define explicitly, everything else via `__getattr__` -> raises `SubsystemUnavailable(reason)`. Rule 7 means `health()`, `capabilities()`, `site()` cannot 503.
- The old `Store` Protocol (store.py:161, 151 methods) stays; it lacks 11 public Mock methods (ask_chat, ask_chats, ask_clip, ask_clip_chunk,
  ask_clip_job, ask_refresh, delete_ask_chat, overlay, save_ask_chat, seen_at, set_user_role) and Mock lacks 2 protocol methods (`bulk_add`, `edit_camera`).
  Routes already reach those via `getattr` (app.py:3495, 3499, 3628, 3647, 3657, 4835-4895) which tolerates absence; keep that tolerant.
- Moving ask/audit into a base is a pure move; `MockStore.ask` calls `self.attendance/people/...` so it works on any store, including the test double.

## 1. Every public MockStore method

Legend. **Ov**: L = LiveStore (live.py line), I = IncidentsMixin (incidents.py line), S = InsightsMixin (insights.py line), **-** = not overridden.
**Endpoint**: route in api/app.py that calls it. **Pages**: console page (web/src/pages) / phone page that shows it.
**Empty answer** = what a store with nothing running must say instead of Mock's fixture. "SU503" = `SubsystemUnavailable` (-> 503 + reason).
Mock column: F = invents rows/numbers today; E = already honest-empty; SU = already raises SubsystemUnavailable; R = real logic (not a fixture).

None of the "-" rows is a fixture. Every F row below is overridden, so no F row is served by a LiveStore today.

### 1a. Not overridden (9 public + helpers) - all real logic, move to StoreBase

| Method (store.py) | Mock | Endpoint | Pages | Note |
|---|---|---|---|---|
| ask :2089 (344 lines) | R | POST /ask | Ask (console), phone Ask | calls `self.attendance/count/...`, so honest on whichever store; `TODAY` used for date words, overridden by `_ask_today` live.py:5217 |
| ask_refresh :2519 | R | POST /ask/refresh | Ask | |
| ask_usage :2615 | R | GET /ask/usage | Ask, Settings | `_ask_config` overridden live.py:5227 |
| ask_chats :2654 / ask_chat :2657 / save_ask_chat :2661 / delete_ask_chat :2665 | R | GET/POST/DELETE /ask/chats[/{id}] | Ask | in-memory `AskChats()` until the lifespan assigns a DB-backed one (app.py:745) |
| log_access :2057 | R | sign-in paths app.py:2859-3104, PUT/DELETE /remote/website (3192, 3203), api/developer.py:458 | none (audit) | |
| note_enrolment :1672 | R | POST /enrolment/sessions/{id}/commit (app.py:5482) | Enrol | writes audit only |
| _log :2064, audit-list `_audit` | R | every write | Audit (GET /audit) | audit is process memory, lost on restart (live.py:4523 comment) |

### 1b. Overridden (151). Mock fixture status, and the honest empty answer if a future store had nothing

Vehicle gate (Mock already E/SU, "do not add fixtures", store.py:462-565): vehicle_summary L:3397 (E: `gates=0, reason`), vehicle_passes L:3535, vehicle_cameras L:3584,
vehicle_register L:4025, vehicle_gates L:3700, vehicles_inside L:3737, vehicle_visits L:3745, vehicle_traffic L:3514, vehicle_alerts L:3843 (all E, `[]`),
vehicle_reader L:3597 (E), vehicle_crop L:3665 (None), plate_alphabet L:3805 (R), last_import L:4069 (None), correct_plate L:3823, dismiss_alert L:3901,
add_vehicle L:4032, edit_vehicle L:4045, remove_vehicle L:4059, import_vehicles L:4082, delete_pass L:3759, mark_gone L:3781, export_passes L:3924 (SU).
Endpoints GET/POST /vehicles/*. Pages: Plates / Gate. Empty answer = what Mock already does.

Site, zones (danger areas):
| Method | Ov | Mock | Endpoint | Pages | Empty answer |
|---|---|---|---|---|---|
| site :565 | L:1871 | F (areas list, `count("Cafeteria")` places) | GET /site, GET /path/{p} | shell, every page | name "" , `areas=[]`, `places=["All"]` only (test_no_fixtures.py:57) |
| zones :661 | L:1945 | F (Chemistry lab, Server room, Roof access, Swimming pool) | GET /zones | Danger areas / Intrusion | `[]` |
| create_zone :668, update_zone :686, delete_zone :716, set_zone_enabled :664 | L:2070, 2096, 2143, 2138 | F (edits the fixture list) | POST/PATCH/DELETE /zones | Danger areas | SU503 "danger areas are not running" |
| breaches :1006 | L:2960 | F (4 breaches, p-nassar) | GET /breaches | Danger areas history, Home | `[]` |
| clip_for_breach :1012 | L:3018 | E | GET /breaches/{id}/clip | | `(None, reason)` |
| intrusion_cameras :1016 | L:2945 | F (`i-chem`, `i-server`, `i-roof`, `i-pool`) | GET /cameras, GET /intrusion/cameras | Danger areas, Cameras | `[]` |

Stations: stations :750 L:2753, station :754 L:2760 (F: `demo-desk` "Server room desk", `demo-lab` "Lab bench 2" with an unacknowledged alert `demo-alert`, `_demo_stations` :727),
create_station :759, update_station :774, delete_station :788, acknowledge_station :797 (F, edit the fixture list; L:2784, 2813, 2845, 2856), face_reach :808 (E, L:2875).
Endpoints GET/POST/PATCH/DELETE /stations*, GET /stations/face-reach. Page: Stations. Empty: `[]`, detail None (404), writes SU503, face_reach `face_px=None`.

People, pickup, profile (all already E/SU via `_no_pickup` store.py:815): person_profile :823 L:6438, update_profile :826 L:6473, set_child_link :830 L:6485,
remove_child_link :835 L:6504, people_ending :839 L:6513, check_enrolment_profile :842 L:6528, apply_enrolment_profile :845 L:6549, pickups :849 L:6604,
pickup_summary :853 L:6610, check_pickup :856 L:6629, pickup_picture :860 L:6651, pickups_csv :863 L:6668, set_door :866 L:6701, site_today :820 L:6399.
Endpoints /people/{id}/profile, /people/ending, /pickups*, PUT /cameras/{id}/door. Pages: People, Pickup. Empty: `[]`/None reads, SU503 writes (Mock already).

Incidents, roll call, insights (Mock already E/SU, `_no_incidents` :874, `_no_insights` :912): incidents I:327, incident I:375, ack_incident I:384, set_incident_note I:404,
incidents_csv I:421, rollcall_current I:586, rollcall_start I:599, rollcall_mark I:633, rollcall_add I:650, rollcall_end I:709, rollcall_get I:595, rollcall_candidates I:685;
insights S:1069, daily_report S:1783, weekly_report S:1817, report_list S:1952. Endpoints /incidents*, /rollcalls*, /insights, /reports*. Pages: Incidents, Insights, Report.
Empty: Mock already returns `IncidentList` with `unavailable=ALL_KINDS` (never a zero that reads as "watched and clear") and SU503 for the rest. Keep as is.

Rooms (Mock already E/SU): rooms :956 L:2315, room :959 L:2338, rooms_summary :962 L:2387 (`RoomsSummary()` empty), room_history :965 L:2380, room_timeline :968 L:2346,
create_room :978 L:2433, update_room :981 L:2454, delete_room :985 L:2491, pause_room :988 L:2505, resume_room :992 L:2522, set_room_ruler :995 L:2532,
room_ruler_mark :999 L:2554, set_room_count :1002 L:2571. Endpoints /rooms*. Page: Rooms. Keep Mock's answers. Note app.py:1940 `store.room_channels(...)` is a LiveStore-only
method that is not on MockStore (route would AttributeError on a base without it): see section 5.

Weapons: weapons :1074 L:3184 (F: `_build_weapons` :1040), review_weapon :1088 L:4102 (F, edits fixture), clip_for_weapon :1108 L:4160 (E), weapon_cameras :1112 L:3264 (F).
Endpoints GET /weapons/detections, POST /weapons/{id}/review, GET /weapons/{id}/clip, GET /weapons/cameras. Page: Weapons (knife). Empty: `[]`; review -> `NothingThere`/404; cameras `[]`.
(Rule 10: false alarms are never deleted; an empty base has none to delete.)

Counting, attendance, track, follow:
| Method | Ov | Mock | Endpoint | Pages | Empty answer |
|---|---|---|---|---|---|
| attendance :1124 (+ `_attendance_all` :1133, `_entrance_cameras` :1190) | L:7062 | F (people statuses) | GET /attendance, /attendance/week | Attendance, Home | `_empty_attendance` live.py:~7040: `expected=0`, a note; never "400 expected, 0 present" |
| count :1205 (59 lines: Cafeteria 372/400, Yard A 210/500, ...) | L:4254 | F (hard-coded numbers and capacities) | GET /count | Counting, Home | areas `[]`, total absent not 0; no capacity -> no percentage (rule 5) |
| note_lost_interest :1267, camera_wall :1270 | L:3089, 1818 | E / SU | (internal), camera-wall routes app.py:3647 | Camera wall | wall: SU503 "no cameras" |
| track :1277, path_skeleton :1313 | L:7394, 7674 | F (`at(...)` fixture path) | POST /track, GET /path/{person} | Track a person | `path=[]`; the audit entry is still written first (rule 11) |
| start_leg :1342, leg :1348, leg_chunk :1351, sweep_estimate :1354, start_sweep :1363, follow_stranger :1367, sweep :1372, stop_sweep :1375 | L:7544, 7577, 7587, 7796, 7861, 7830, 7886, 7893 | SU (leg_chunk None) | /path/legs*, /path/sweep* | Track a person | SU503 |
| follow_start :1380, follow_view :1411, follow_end :1414, follow_record_start :1421, follow_record_stop :1429 | L:7957, 7977, 7988, 7997, 8014 | F (`self._follow` fake follow) | /tracking/follow* | Track a person | start: SU503 "tracking is not running"; view: None; end: None |
| overlay :441 | L:548 | E | GET /tracking/live | every live camera frame | `[]` |

System, sources, cameras:
| Method | Ov | Mock | Endpoint | Pages | Empty answer |
|---|---|---|---|---|---|
| capabilities :1482 | L:5098 | F (every capability `DataState.DEMO`) | GET /system/capabilities | every page banner | each capability UNAVAILABLE + reason (not DEMO) |
| health :1496 | L:5874 | F (gpu 0.61, cpu 0.34, storage 0.47, "Uptime 30d 99.6 %", 9 invented recorders, camera "Building C - Cam 3") | GET /system/health | System Health | 200 with `cameras_total=0`, real host metrics, stages say "no camera" (rule 7) |
| sources :1539, areas :1542, scan :1546, connect_dvr :1558, test_connection :1602 | L:4231, 4456, 8588, 8491, 8603 | F (NVR 1-2 "Main building" 192.168.1.41 ..., 3 found devices) | GET /sources, /sources/areas, POST /sources/scan, /sources/dvr, /sources/test | Cameras, Settings | `[]`; scan/test: really probe or SU503 (never canned "found" devices) |
| recording :1593, start_recording :1596, stop_recording :1599 | L:8350, 8362, 8396 | E (`NO_CAMERAS`) | /cameras/{id}/recording | Cameras | "not recording" + reason |

People directory and groups:
| Method | Ov | Mock | Endpoint | Pages | Empty answer |
|---|---|---|---|---|---|
| people :1638 | L:6286 | F (Layla Ahmed, Omar Khaled, Youssef Ali, Tarek Nassar, Samia Farouk, DHL courier) | GET /people | People | `[]` |
| remove_person :1641 | L:6341 | F (edits fixture) | DELETE /people/{id} | People | False -> 404 |
| groups :1677, group :1693, history :1702 | L:8077, 8184, 8209 | F ("Grade 8", "Grade 9", "All staff") | GET /groups, /groups/{name}, /people/{p}/history | People, Groups | `[]`, None, None (test_no_fixtures.py:62-71) |
| excuse :1658, timesheet :1664, week :1669 | L:7200, 7247, 7324 | SU / E | POST /attendance/excused, GET /attendance/timesheet, /week | Attendance | SU503 / empty sheet / `[]` |
| seen_at :2558, ask_clip :2573, ask_clip_job :2576, ask_clip_chunk :2579 | L:5257, 5332, 5355, 5362 | E / SU | /ask/clips* | Ask | |

Accounts, alerts, Home, settings, licence:
| Method | Ov | Mock | Endpoint | Pages | Empty answer |
|---|---|---|---|---|---|
| users :1746 | L:4475 | F (invented accounts with `at(...)`) | GET /users | Users | `[]` |
| set_user_role :1754, create_user :1757 | L:4495, 4509 | SU | PATCH/POST /users | Users | SU503 |
| attention :1777, acknowledge :1780 | L:4539, 4731 | F (`breach-chem` "Chemistry lab entered out of hours", `cam-c3-down`) | GET /attention, POST /attention/{id}/ack | Home, alert bell | `[]` / None |
| alert_settings :1889, update_rule :1910, add_recipient :1927, edit_recipient :1944, remove_recipient :1961, test_send :1970 | L:4822, 4866, 4875, 4883, 4896, 4906 | F (`_alert_demo` :1855; random ids at :1927) | /settings/alerts* | Settings, Alerts | SU503 "the alert database is not available" (live `_need_alerts`) |
| deliveries :1989, delete_deliveries :2013, clear_deliveries :2021, restore_deliveries :2028 | L:4976, 5001, 5009, 5016 | F | /settings/alerts/deliveries* | Sent log | `[]`, writes SU503 |
| push_key :1733, register_push_device :1737, push_devices :1740, remove_push_device :1743 | L:4932, 4953, 4965, 4968 | SU/E | /push/* | phone Alerts | `available=False` + reason; `[]` |
| school_profile :1788, save_site_settings :1810 | L:6750, 6794 | R-ish (`_seed_hours` term dates 2025-09-01..2026-06-20, "Africa/Cairo", clip days 30) | GET /settings/school, PATCH /settings/site | Settings | real defaults, no 2025/26 school-year dates; save: SU503 |
| licence :1826, activate_licence :1838 | L:1446, 1471 | F text ("This is the demo console") | GET /licence, POST /licence/activate | Plan page | "Free", places 10, no key |
| audit :2035 | L:4520 (calls `super().audit`) | R | GET /audit | Audit | real in-memory entries, `[]` when none |

## 2. Overridden but calling super() or falling back (part c)

- live.py:4523 `audit()` -> `MockStore.audit` (real in-memory log). Keep: becomes `StoreBase.audit`.
- live.py:285 `super().__init__()` -> builds the dead fixture state (section 0.3). Remove with the base split.
- No `or super().x` fallbacks remain: live.py:2955 and 4358 are comments saying they were removed. live.py:7013-7015 section header "These replace what used to be `super()` calls".
- Stale words to delete: live.py:3-13 module docstring ("Everything else keeps returning demo data", "to-do list"), live.py:246 class docstring "demo data for everything not yet built",
  live.py:1874, 4258, 4443, 4463-4473 ("not built yet" stubs section), 5105-5108 ("demo is MockStore's answer"), 5220, 8187, 8495, live.py:6150 ("showing DEMO DATA"),
  incidents.py:4, schemas.py:773, 920, 1092-1098 (`DataState.DEMO`), web/src/services/wire.ts:512-513 and mobile/src/services/wire.ts:512-513 (`'demo'` in `DataState`),
  web `components/ui.tsx:179`, `components/AlertBell.tsx:209`, mobile `components/ui.tsx:257`, `pages/Alerts.tsx:41,55`, `pages/Tools.tsx:108` (all test `state === 'demo'`),
  app.py:374 `developer_error = "the engine runs without its database (demo mode)"`, app.py:835 log "DEMO FIXTURES", app.py:840 "serving mock fixtures", app.py:4393 comment "Demo mode has no store clock".
  `DataState.DEMO` can go once MockStore leaves the tree; test_no_fixtures.py:81 and :107 reference it.

## 3. Where MockStore / VG_MOCK is constructed or imported outside tests (engine/vg, tools, scripts)

| Place | What it does today | Becomes |
|---|---|---|
| api/app.py:51 import `MockStore` | | remove |
| api/app.py:224 `_store: Store = MockStore()` | process default until the lifespan calls `set_store` (app.py:783); also what every TestClient without lifespan gets (19 test files never call `set_store`, section 6) | a lazy honest default: bare `LiveStore` (needs `vgconfig.load()`; ConfigError -> `UnavailableStore`). Keep `get_store`/`set_store` (app.py:250-257) |
| api/app.py:276-277 docstring "Set VG_MOCK=1 to skip capture entirely and serve fixtures" | | delete |
| api/app.py:283-290 `except ConfigError: ... "serving fixtures"; app.state.config = None` | `_store` stays whatever it was (MockStore on a fresh process, or the previous lifespan's LiveStore in a test run) | `set_store(UnavailableStore(reason))` and keep the reason on `app.state.config_error` so System Health shows it (rule 8; today only `log.error`) |
| api/app.py:374 `developer_error = "... (demo mode)"` | | "the engine has no config/database" with the real reason |
| api/app.py:376 `if cfg is not None and os.getenv("VG_MOCK") != "1":` | the whole real engine start is skipped under VG_MOCK | `if cfg is not None:` |
| api/app.py:836-840 `else: log.info("serving mock fixtures (VG_MOCK=1 or no config)")` | | the ConfigError branch above; no "mock" wording |
| api/app.py:1161 (comment) | "silently falls back to MockStore fixtures" | reword |
| api/app.py:3504-3507 `except TypeError: reader(camera_id, feature)` "A store that predates the colour filter (MockStore)" | MockStore has no `camera_detections`; this fallback is for old signatures | delete the `except TypeError` fallback once no store lacks the colour parameter (check LiveStore.camera_detections signature first) |
| api/app.py:4393-4396 comment "Demo mode has no store clock" | | `getattr(store,"clock",None)` stays for the base; comment reworded |
| api/incidents.py:4, api/live.py:50 (import MockStore), live.py:245 (base class), schemas.py:773 | | `StoreBase` |
| tools/smoke.py:92,99 `VG_MOCK=1` (CI: .github/workflows/ci.yml:93-96) | boots `serve.py` with no camera and no models | boot with the empty engine.yaml and no VG_MOCK; strict mode still on. Verify no model/GPU load happens with zero cameras (feature starters key off cameras: app.py:395-440) |
| tools/ask_write.py:7,127,142 `MockStore().ask` | developer evaluation of Ask phrasing against the demo site data | import the test double; `engine/tests` is not a package (no `__init__.py`, `tests/website_support.py` is imported as a top-level module), so put the double at `engine/tests/fixture_store.py` and add `engine/tests` to ask_write's `sys.path`, or move the tool into tests. It is a dev tool, not something VG runs |
| dev.ps1:7,93,318-321,489,527; launch.ps1:24,248,264; launch.sh:9,32,37,85-106 | `-Mock` / `--mock` sets `VG_MOCK=1` | delete the switch and the "already running" check for it (launch.sh:88-89) |
| engine/README.md:47; AGENTS.md "Where things live" `api/store.py | MockStore - the fixtures`; AGENTS.md "How to work" `.\dev.ps1 up -Mock`; specs/*/context.md mention | docs | rewrite |
| engine/vg/developer/ | no MockStore, no VG_MOCK | nothing |
| engine/vg/ask/menu.py:97, 327; ask/chats.py:12; ask/writer.py:259 | comments about "the demo store" | reword |
| web/mobile `wire.ts` `'demo'` | | drop with `DataState.DEMO` |

No other module in `engine/vg` imports `vg.api.store.MockStore` (grep: app.py, live.py, incidents.py reference it; insights.py imports only `SubsystemUnavailable`; ask/parser.py:18 explicitly avoids store).
engine.yaml seeds: `engine/engine.yaml:499` `cam-laptop`, `:566` `cam-clip`, `:580` `cam-rtsp-1`, `:610` `zone-desk`, `:620` `zone-chem`, `:637` stations; config parsing already tolerates
empty lists (`raw.get("cameras") or []`, config.py:1755, 1780, 1849) and `_reject_duplicates` / known-camera checks only run over what is present.

## 4. `UnavailableStore` (only for the config-failed case)

Must be explicit (never 503, rule 7): `health()` (one stage "configuration" unhealthy, reason = the ConfigError text), `capabilities()` (all UNAVAILABLE with that reason),
`site()` (empty name/areas), `licence()` (free, no key, `problem=reason`), `school_profile()`, `audit()`/`_log` (from `StoreBase`, so sign-in attempts are still recorded).
Everything else: `__getattr__` returning a callable that raises `SubsystemUnavailable(reason)` for writes and the empty value for list reads is **not** possible generically, so list reads
(`zones`, `people`, `stations`, `rooms`, `sources`, `attention`, `users`...) must be explicit `[]` too, or the page 503s where "nothing yet" would do. That list is the ~30 `list[...]`-returning
protocol methods; generate them from `Store` once and test with a loop over `Store.__dict__` (the empty base is then exactly as complete as the protocol, which a test can assert).
If that is judged too much, the smaller choice is to make ConfigError fatal at startup with a plain message (VG cannot be "empty" without a config); that contradicts rule 7/8 spirit, so ask the owner.

## 5. Gaps an empty base would hit

- `store.room_channels(room_id)` app.py:1940 (inside `_room_alert_hook`, runs only with a LiveStore) and `store.hours`, `.pickup_window`, `._teacher_number`, `._roster_name`, `._attendance_counts`,
  `.zone_channels`, `.delivery_settings`, `.report_times`, `.recognition_live` (app.py:687-773, lifespan only) are LiveStore-only and not on MockStore. They are used only inside the LiveStore branch, so they do not need to be on the base.
- `getattr(store, name, None)` probes (app.py:1270, 2739, 3495, 3499, 3628, 3647, 3657, 4395, 4396, 4835-4895, 4966) already treat a missing attribute as "not supported"; keep them tolerant.
- `bare_live_store`-style construction needs `EngineConfig` (config.py:1670). With the empty engine.yaml, `cfg.cameras == ()`; `live_ish_store` (conftest.py:81-96) then has **no cameras** and stops meaning what its docstring says (used by test_no_fixtures.py:` test_a_live_capability_offers_no_excuse`, test_camera_wall.py). It needs its cameras built in the fixture, not read from the file.

## 6. Tests

`MockStore` appears in **56 files** (54 test_*.py + `tests/website_support.py` + `tests/test_no_fixtures.py`), 246 lines. Counts from a script (reset vs setup judged by `finally`/`yield`/dedent after the line):

1. **Reset value after a test** (`app_module.set_store(MockStore())` at teardown, import only): 71 occurrences; files where this is the *only* use: test_alerts_feed, test_api(1 reset but also setup), test_authorisation (setup), test_incidents_api, test_insights_api, test_licence_gating, test_lost_bag, test_media_auth, test_nursery_slice1, test_pickup_alerts, test_pickup_api, test_plates_v2, test_push, test_remember_me, test_remote_status, test_rollcall_api, test_rooms_api, test_signin_lock, test_sources (27 of them), test_stations_endpoints, test_tiles, test_track_page (14), test_vehicle_alerts, test_vehicles_api, test_weapons_live (4), test_website_link, website_support.py, test_zones_live, test_camera_wall, test_language, test_dev_signin, test_area_endpoints, test_delivery_history, test_enrolment, test_people_page. These need only "something harmless to put back"; replace with `app_module.set_store(<empty default>)` or a `reset_store` fixture. About 37 further `set_store(MockStore())` lines are **setup**: MockStore is the store under test for an app whose routes under test do not read data (auth, sessions, enrolment, language, tiles, media). Files: test_api.py:26, test_ask_chats.py:167,183, test_ask_history.py:69, test_authorisation.py:49, test_camera_wall.py:213,224,235, test_dev_signin.py:43, test_enrolment.py:477, test_fights_removed.py:31, test_incidents_api.py:604, test_insights_api.py:469, test_language.py:27,96,110, test_licence_gating.py:367, test_media_auth.py:37, test_people_page.py:271, test_pickup_api.py:474, test_plates_v2.py:523, test_remote_status.py:73, test_rooms_api.py:332, test_shell_v2.py:68,98,294,497,587, test_tiles.py:163, test_track_page.py:853,870,1320,1776, test_vehicle_alerts.py:312, test_vehicles_api.py:42, test_website_link.py:210, website_support.py:109. Most do not depend on fixture values; the exceptions are in group 2.
2. **Data source whose fixture values the asserts depend on** (~20 files, need the double): 
   - test_api.py (`/breaches` row [0], `zoneId`, `dwellSeconds`, `/intrusion/cameras` boxes, `/weapons/detections`; its own test at :48-56 is about the demo store's breaches not ageing out, which disappears with the fixtures);
   - Ask family running `MockStore().ask(...)` over fixture people/zones/counts: test_ask.py (4 instances, `store()` fixture :55), test_ask_blocks.py, test_ask_chat.py, test_ask_chats.py, test_ask_clips.py (4 `MockStore().ask`; test_ask_clips.py:178-179 also uses `VG_MOCK`), test_ask_history.py (11), test_ask_local.py:453, test_ask_lookups.py (`store()` fixture), test_ask_usage.py:47, test_ask_writer.py (:36, :177), test_shell_v2.py:264-293;
   - test_area_pictures.py:53 (`intrusion_cameras()` vs `stations()` ids: asserts the demo stations sit on demo cameras; test of the fixture itself, delete with it);
   - test_health_restart.py:91 (`MockStore().health().pipeline` restartable stages), test_developer_settings.py:204, test_recording.py:283, test_delivery_history.py:321, test_alerts_api.py:369, test_lost_bag.py:789, test_website_report.py:108 (`build_report(MockStore(), CFG)` expects cameras `down is None` and a reason; LiveStore with no registry gives the same), test_zones_live.py:423 (`{z.name for z in MockStore().zones()}` to prove no fixture name leaks: the names must still exist somewhere to compare against);
   - fixture values also hard-coded without MockStore in test_people_page.py (32 refs), test_track_page.py (37), test_stations_endpoints.py (18), test_enrolment.py (6), test_nursery_slice1.py (5): check each; most name their own rows.
3. **Guard tests that mention MockStore on purpose** (need rewriting, not just re-importing): test_no_fixtures.py (docstring + `:105 MockStore().capabilities()` expects all `DataState.DEMO`), test_alerts_api.py:365 and test_alerts_feed.py:277 (`getattr(LiveStore, n) is not getattr(MockStore, n)`: proves each live method is overridden), test_sources.py:193,196 (`LiveStore.connect_dvr is not MockStore.connect_dvr`, `.scan`), test_ask.py:619-620 (`LiveStore.ask is MockStore.ask`, `_ask_today is not`), test_fights_removed.py:54-56 (`not hasattr(store, name)`), test_shared_detection.py:324 (`MockStore.overlay` exists), test_vehicles_api.py:94 (`TestTheMockStoreDoesNotInventVehicles`), test_shell_v2.py:93-94,293 and test_ask_history.py:111 (`monkeypatch.setattr(MockStore, "start_recording"|"ask", spy)`). With `LiveStore` no longer inheriting the double these "is not" checks become trivially true; delete them and keep test_no_fixtures.py's bare-LiveStore checks.
4. **Base for a fake**: none. No `class X(MockStore)` anywhere in engine/tests (grep `(MockStore)` finds only type annotations `-> MockStore`, `: MockStore`). The test-local fakes (`FakeWorker`, `FakeRegistry`, etc.) are independent.

Tests that need `VG_MOCK`: test_smoke_start.py:68, 89, 105 (and docstring :25), test_ask_clips.py:179, test_no_fixtures.py:102 docstring. The smoke tests rely on `VG_MOCK` to open no device and load no weights; with an empty engine.yaml there is no camera to open, but check that no model loads at lifespan with zero cameras (see section 3 smoke row).

19 test files build an app (`create_app`/`TestClient`) and never call `set_store` (test_ask_clips, test_ask_usage, test_camera_tiles, test_developer_*, test_engine_host, test_remote_*, test_smoke_start, test_website_*): they run on the module default `_store` (app.py:224). Whatever the new default is, it must not raise on an unauthenticated-store path they use.

### conftest.py fixtures

- `bare_live_store` (conftest.py:63-78): `LiveStore(config=vgconfig.load(), registry=CameraRegistry([]))`. Reads the real engine.yaml; unaffected by emptying cameras. Used by 25 files / ~330 references (test_health_load 58, test_capacity 40, test_camera_wall 32, test_shared_pass 22, test_no_fixtures 19, test_recording 14, ...). **This is the proof that a bare LiveStore is the honest empty store.**
- `live_ish_store` (conftest.py:81-96): `CameraRegistry(cfg.cameras)`; used only by conftest, test_camera_wall.py, test_no_fixtures.py. After the yaml is emptied it silently becomes bare. Give it explicit `CameraConfig`s (copy from the old yaml entries) so "a live capability offers no excuse" still has something live to check.
- `authed`, `sign_in`, `user_store`, `dev_client` (conftest.py:108-230): unaffected.

### test_no_fixtures.py (the guard to keep)

Keep: the `bare_live_store` getters (intrusion_cameras, areas, people, groups, attendance, track, site, history/group, capabilities, `test_nothing_unavailable_still_returns_rows` :115+). Rewrite: `test_demo_mode_is_labelled_demo_not_live` (:101-108, goes with `DataState.DEMO`),
`test_every_capability_declares_itself` (:78-82, drop `DEMO` from the allowed set), docstring lines 6-31. Add: a test that `LiveStore` has no attribute named `_build_*`, `_zones`, `_people`, `_sources`, `_attention`, `_breaches`, `_weapons` (so fixture state cannot creep back), and a test that a fresh `create_app()` on the empty engine.yaml answers every GET route with 200/empty or 503+reason (the spec's "pass the full test suite").

## 7. Suggested order (smallest safe steps)

1. Create `StoreBase` in store.py by moving (not copying) ask*, audit/_log/log_access/note_enrolment, developer, CAPABILITIES, NO_* strings; `LiveStore(InsightsMixin, IncidentsMixin, StoreBase)`; delete `super().__init__()` fixture builds. Suite stays green with MockStore still existing (test double subclasses StoreBase).
2. Move the rest of MockStore (fixtures, 160 - 9 methods) to `engine/tests/fixture_store.py` (`MockStore` name kept so the 56 files change one import line); `from fixture_store import MockStore`.
3. Replace app.py default/fallback, drop `VG_MOCK` (app.py, smoke.py, ci.yml, dev.ps1, launch.*), empty engine.yaml seeds, drop `DataState.DEMO` and the `'demo'` branches in web and mobile.
4. Rewrite the guard tests in group 3 above; fix `live_ish_store`; run the full suite + `pyflakes` (the move will leave unused imports in store.py: `random`, `date`, `time`, `timedelta`, `HoursConfig`, `_machine` etc.).

Counts to check in the suite after the change: the number of passing tests must not drop (AGENTS.md); deleted tests (fixture self-tests in test_api.py:48-56, test_area_pictures.py:52-58, test_no_fixtures.py:101-108, the `is not MockStore.x` guards) are deliberate and should be listed in the commit message.
