# Cameras (nursery) - slice 1 note

Design file = `VisionGuard-Console.dc.html` (D). "NU" = nursery profile.

## 1. DESIGN

### Cameras page (D template 2964-3014 shared with standard; nursery data built at D 5270-5300 and 5385)
Top to bottom:
1. Header row. Left: H1 "Cameras" / "الكاميرات"; lead (nursery override, D 4751) "Every camera at Little Stars. Click one to watch it live." / "كل كاميرات ليتل ستارز. اضغط أي كاميرا لمشاهدتها مباشرة." (nursery name is a profile value, not a constant). Right: grid segmented 2x2 / 3x3 / 4x4 (default 3), then green accent button "Full screen" / "ملء الشاشة", title "Open these cameras as a full-screen wall" / (ar) wallBtnT at D 4134 ("فتح هذه الكاميرات كجدار بمل..." - copy the full string from D 4134).
2. Chip row (accent fill when active; "No signal" chip is red-tinted when active), each chip = label + count:
   - All / الكل (14 in design)
   - Rooms / الغرف (6)
   - Danger areas / مناطق الخطر (5)
   - Pickup door / باب الاستلام (2)
   - Staff entrance / مدخل العاملين (1)
   - No signal / لا إشارة (1)
   then the search box: placeholder "Find a camera or room" / "ابحث عن كاميرا أو غرفة" (nursery override D 4751; standard says "area").
3. Empty-match card: "No camera or area matches that." / "لا كاميرا أو منطقة تطابق ذلك." (D 4086).
4. Grid of tiles (cols = grid size), 16:9 dark frame, 2 pages' worth drawn (grid*grid*2).
   Tile: top-left camera name (en/ar by language); top-right dot + status "Live"/"مباشر" (green) or "Offline"/"متوقفة" (red); middle when down: "Offline since 09:12" / "متوقفة منذ 09:12" (design hard-codes the time; real = from last picture age); bottom-left pill = kind word: Room / غرفة, Danger area / منطقة خطر, Pickup door / باب الاستلام, Staff entrance / مدخل العاملين; bottom-right reading, coloured: rooms = the room chip (children count / state), danger area = area chip, pickup + staff = "Faces checked" / "يتم التحقق من الوجوه", down = "-". Reading colour: red #ef8c80 for red state, amber #dfa23f, else #dfe7e2. Ring (outline 2px): red when state red, amber when amber, transparent otherwise; on the Cameras page tiles the ring is forced transparent (D 5287); the wall keeps rings. Danger-area tiles draw the area polygon (dashed) over the picture (the `ai` object).
5. Footer: "Showing {n} of {m} cameras" / "عرض {n} من {m} كاميرا".

Nursery camera list in the design (D 3878-3881): rooms n1-n6 (Babies room / غرفة الرضّع, Toddlers A / الدارجون أ, Toddlers B / الدارجون ب, KG1 / روضة ١, KG2 / روضة ٢, Garden / الحديقة - down), danger n7-n11 (Stairs / السلالم, Main exit / المخرج الرئيسي, Storage room / غرفة التخزين, Kitchen / المطبخ, Hallway / الممر), pickup n12 "Pickup door", n14 "Pickup door · street side" / "باب الاستلام · جهة الشارع", staff n13. This is SAMPLE DATA - none ships.

### Wall (D 3621-3664, data D 5280-5287)
Overlay under the app top bar, near-black #0b0f0d. Header bar: title "Little Stars · all cameras" / "ليتل ستارز · كل الكاميرات" (or "Rooms · full screen" / "الغرف · ملء الشاشة", "Danger areas · full screen" / "مناطق الخطر · ملء الشاشة" when that chip is active); amber dot + "13 of 14 cameras up" / "13 من 14 كاميرا تعمل"; red pulsing "{n} alerts" / "{n} تنبيهات" (hidden at 0); spacer; clock; grid segmented 2x2/3x3/4x4; page prev/next with "1 / 3" (titles from t.prevPage/nextPage); outlined "Exit full screen (Esc)" / "الخروج من ملء الشاشة (Esc)". Body grid of tiles with ring; each tile: name, status dot, kind pill, and in the NURSERY wall the reading is moved into the status slot (the big figure is blank): status text = reading, green-ified (#7cd9a2) when normal. Down tile centre: "NO SIGNAL" / "لا إشارة" + since line.

### Full view (D 3664-3697, data D 5288-5296)
Header: name; sub-line "<kind> · Sunday, 13 December 2026" (or "Clip · {t}" / "مقطع · {t}"); red-dot badge "LIVE" / "مباشر" (hidden for a clip); prev ‹ / "3 / 14" / next › (titles "Previous camera" / "الكاميرا السابقة", "Next camera" / "الكاميرا التالية"); close ✕ ("Close"). Body: picture frame with note "<feedNote> · 1920×1080", down: "No signal — this is the last frame received, not a live view." / "لا توجد إشارة — هذا آخر إطار وصل، وليس عرضًا مباشرًا."; reading bottom-right; AI overlay chip bottom-left. Strip of 150px tiles (name + status dot/word) for the same selection, current one ringed accent. Footer: note "Faces are matched for staff, children and authorised adults. Inside rooms children are counted, not named." / "تتم مطابقة الوجوه للعاملين والأطفال والبالغين المصرّح لهم. داخل الغرف يُعدّ الأطفال ولا تُذكر أسماؤهم." (rtsp address shown), Close button, Record button (green #33705b; red #a5372c "Stop recording" / "إيقاف التسجيل"; 40% opacity when camera down; "Record"/"تسجيل").
Strings reused (standard, same in nursery): liveNote "Live view. Boxes and counts update as the engine runs." / "عرض مباشر. تتحدث الإطارات والأعداد أثناء عمل المحرك.", recNote "Recording from the moment you pressed it. Nothing before that is kept." (ar at D line ~4130s).

### Per-camera feature switches (Settings > Cameras & recorders edit panel, D 3300-ish template, data D 5807)
Label "Watch this camera for" / "الكاميرا تراقب" (t.watchFor - copy ar from D 4130s). Nursery list, in order, each "label · cost":
1. Rooms / الغرف (key counting) - "person detector" / "كاشف الأشخاص"
2. Danger areas / مناطق الخطر (key intrusion) - "shares the person detector" / "يشارك كاشف الأشخاص"
3. Staff attendance (faces) / حضور العاملين (الوجوه) (key attendance) - "needs faces ~80px wide" / "يحتاج وجوهًا بعرض ~80 بكسل"
4. Pickup door (faces) / باب الاستلام (الوجوه) (key pickup) - same cost text
Standard has 5 (counting, attendance, vehicles, intrusion, stations); nursery drops vehicles and stations. Row summary text uses short names Rooms / Danger areas / Staff attendance / Pickup door (D 5817). The "People are recognised here" faces checkbox appears when attendance is on (standard behaviour). Data sources in design (D 3915-3920): "Pickup door cameras" (features pickup, 2 channels, area "Pickup door", fps 5), "Staff entrance" (features attendance, faces true, fps 5).

### States / roles
- Engine down: Home shows "VisionGuard isn't answering. Last update 15:20." (D 5253); for Cameras the design has no special state - real code already has loading/error notes (see 2).
- Camera offline: tile as above; full view note above; "13 of 14 cameras up".
- Manager vs Teacher: Teacher sees Cameras (spec line 32, 148). Teacher must not see stream addresses (current code already hides address for non-admin). No Cameras-page difference otherwise in design. Settings > camera editing is Manager only (the Settings nav item exists for both, but the sources editor is admin).

## 2. CURRENT CODE (main as is in this worktree; the other session's uncommitted RecordControl work is NOT here)
- `web/src/pages/Cameras.tsx` (LF, 171 lines): `Cameras()`; uses `useCameraBoard()`, `useBoardParams()` (filter, q, n, camera in URL), `select/countIn/FILTERS/filterLabelKey` from `components/cameras/board.ts`, `FilterChips`, `PageHead`, `Segmented`, `BoardTile`, `CameraView`. Already has loading / error / no-cameras / no-match notes and "Showing n of m" + "Show more". Wall = `pages/CameraWall.tsx` route `/cameras/wall`.
- `components/cameras/board.ts` (LF): `BoardFilter = 'all' | WallFeature | 'offline'`; `FILTERS = all, attendance, counting, vehicles, intrusion, stations, offline`; `inFilter` (a camera appears under EVERY feature it has; offline = signal 'down'); `tileFeature` (chosen feature else first); `readOf` (count -> "N people", zone -> "N in zone"/"Zone clear" red when occupied, plate, station, unavailable-with-reason); `ringText`; `overlayFor` (attendance overlay admin-only, counting/vehicles boxes; zones drawn by `ZoneScene`).
- `BoardTile.tsx`, `CameraView.tsx` (same folder): the tile and full view (header, strip, note, address only for admin, Record via `RecordControl.tsx`).
- `web/src/i18n/v2/cameras.ts` (LF): all `v2.cameras.*` text; chips fCounting="Population", fAttendance, fVehicles, fIntrusion="Restricted zones", fStations. SHARED byte-for-byte with `mobile/src/i18n/v2/cameras.ts` (check_parity).
- Engine: `GET /cameras/wall` -> `LiveStore.camera_wall()` (`api/live.py` ~1658; CRLF) building `S.CameraWallEntry` (`api/schemas.py` 314-370; CRLF; `WallFeature = attendance|counting|vehicles|intrusion|stations`); `WALL_FEATURES` and `_wall_features(config)` (live.py 1479-1495) filter config features; `_wall_readings` makes one reading per feature; zone readings come from `_zone_areas/_zone_status` (real "inZone"). Wire mirror `services/wire.ts` (CRLF) `WallFeature`, `CameraWallEntry`.
- Per-camera switches: `components/CameraSources.tsx` (CRLF) const `FEATURES` (~144-160: counting, attendance, vehicles, intrusion, stations), renders in the "watchFor" block (~1305-1370), `recommendedRate`, faces tier checkbox shown when `has('attendance')`, licence `status(f.key)` per feature. i18n keys `source.feature.*` in `i18n/en.ts` (CRLF) / `ar.draft.ts` / `keys.ts` (CRLF).
- Engine config: `engine/vg/config.py` (CRLF) `FEATURES` frozenset (8 names) - unknown feature name is REFUSED at load (and in `CameraCreate/Patch.features`, app-side checks); `CameraConfig.features` tuple, `faces` bool, `area` text; `LiveStore._apply_features` (live.py 1109) maps names to workers: counting -> people_worker, intrusion -> zones_worker, attendance -> recogniser. There is NO "kind" field and NO pickup or rooms feature in the engine.
- Home strip: `pages/Home.tsx` uses `tileFeature`/`overlayFor`; mobile has its own copies under `mobile/src/components/cameras/*`, `mobile/src/pages/Cameras.tsx`.
- Tests: `engine/tests/test_camera_wall.py`, `test_licence_gating.py` (feature names).

## 3. GAP
Kind derivation (no new field, no migration): a camera's kind is computed from its features list, by priority, in ONE pure function in `board.ts` (`kindOf(entry)`), used by chips, tile pill, search, wall title, full view sub-line:
- has `pickup` -> Pickup door; else has `attendance` and NOT counting/intrusion -> Staff entrance; else has `intrusion` -> Danger area; else has `counting` -> Room; no feature -> no kind (shown only under All; say "No analysis" as today).
- Rule 9 safe: a camera with several features appears under each chip (keep today's `inFilter` multi-membership) but the pill shows the highest-priority kind.
Engine: add `"pickup"` to `FEATURES` in config.py and to `WallFeature` (schemas.py + wire.ts), `WALL_FEATURES`, and `_apply_features` as a feature that currently has NO worker, so it yields `FeatureNote(running=False, reason="Pickup door recognition is not running yet.")` and a wall reading `unavailable/subsystem_off`. Without this the 4th switch cannot be saved (config refuses unknown names). Pickup should reuse the identity tier (`faces: true`) later (slice 3). Check `developer.py FEATURES` and `licence/state.py FREE_FEATURES`: a new name must be in plan or tile reads "not in plan".
Console:
1. `board.ts`: replace `FILTERS` with `all, rooms, danger, pickup, staff, offline` (new type `NurseryFilter`); `inFilter` maps rooms->counting, danger->intrusion, pickup->pickup, staff->attendance, offline->signal down. Keep `parseFilter` so old `?filter=` URLs fall back to all. `tileFeature` must pick the feature for the chosen chip (rooms->counting etc.).
2. `v2/cameras.ts` en + ar (and mobile copy - parity): new chip labels (Rooms, Danger areas, Pickup door, Staff entrance, No signal / لا إشارة), kind pills (Room, Danger area, Pickup door, Staff entrance), lead and search placeholder as D, "Faces checked" reading.
3. `Cameras.tsx`: no structural change; lead/placeholder/chips come from keys; keep grid-size, wall button, foot, notes.
4. `CameraSources.tsx` `FEATURES`: replace by the 4 nursery switches in design order, labels Rooms / Danger areas / Staff attendance (faces) / Pickup door (faces); remove vehicles and stations and the gate block for nursery (nursery is the only profile, so delete, do not hide); add `fast` to none (rate recommendation = 2). Add i18n keys `source.feature.pickup(.cost)`; relabel counting/intrusion/attendance (keys.ts, en.ts, ar.draft.ts).
5. Readings: reuse `readOf`; rooms reading = "N people" is NOT the design (children count); until Rooms slice, show counting reading as "Not running" / count honest (see 4).
6. Reuse ui pieces already used (FilterChips, PageHead, Segmented, LoadError); nothing new needed.

## 4. HONESTY (what is real in slice 1)
- REAL: camera name/status/offline/age ("last picture 6 minutes ago" replaces the design's hard-coded "since 09:12"), up count "13 of 14", Danger area state (zone reading: "N in zone" / "Zone clear", red ring when occupied, zone polygon drawn by `ZoneScene`), Staff entrance tile (name, live picture; reading = none or "Faces checked" ONLY if the recogniser worker is actually watching it, else "Not running"), Record, stream address (Manager only).
- MUST NOT FAKE: room reading (children count / "children alone" / unconfirmed chips) - rooms arrive in a later slice; today's counting number is people-in-frame including staff, so do NOT label it "children". Show dash or "Not running yet" for Rooms tiles until slice 2. Pickup door tiles: "Faces checked" is untrue when no pickup worker exists - show "Not running yet" (reason from the FeatureNote). The "Faces are matched for staff, children and authorised adults..." footer in the full view: slice 1 may only say staff faces; keep the sentence but only the part that is true ("Inside rooms people are counted, not named.") or show the full sentence only when pickup runs.
- Wall: the design's "{n} alerts" must come from real alert count or be hidden at 0/unknown (no number invented). Wall title nursery name comes from the profile setting, not "Little Stars".
- Sample cameras n1-n14, 13 of 14, 09:12, 1920x1080 and rtsp addresses are design fixtures: none ships. Resolution only if the engine reports it, else omit.

## 5. TRAPS
- `config.FEATURES` refuses unknown names at load, and `_apply_features` ignores names without a worker: adding "pickup" needs BOTH, plus licence state (`licence/state.py`, `developer.py FEATURES`), or the 4th switch saves a 4xx or reads "Not in the Free plan".
- `engine.yaml` seeds and every existing DB camera still carry vehicles/stations/track/weapons/lostitems: they keep running but no chip shows them. `kindOf` must tolerate cameras with only those features (no kind, appear only in All). Do not strip them on load.
- Removing `vehicles` from the page leaves `ring.cause` values `unknown_plate`, `station_*` and `ringText` keys unused; engine wall tests (`test_camera_wall.py`) assert those features, so engine-side `WALL_FEATURES` should stay unless the whole office stack is deleted in the same commit.
- `mobile/` copies board.ts, useBoardParams.ts, i18n v2 cameras (parity check) - changing `BoardFilter` or keys in web only breaks `check_parity` and mobile tsc; `Home.tsx`/`LiveStrip` import `tileFeature`/`overlayFor`.
- `?filter=` is stored in the URL (`useBoardParams`) and the wall copies it; old values (`counting`, `vehicles`...) must fall back to `all` (`parseFilter` does this if FILTERS changes).
- Face overlay carries names: `overlayFor('attendance', admin)` is Manager-only; rule 3 (each feature its own overlay) and rule 1 hold; a Teacher account must keep seeing no names and no stream address. Role check is `useAccount().role === 'admin'` in BoardTile/CameraView/CameraSources (hint only; server decides; keep the role id even if the label becomes Manager).
- CRLF: `CameraSources.tsx`, `wire.ts`, `types.ts`, `api.ts`, `i18n/en.ts`, `keys.ts`, engine `live.py`, `schemas.py`, `config.py` are CRLF; `board.ts`, `Cameras.tsx`, `i18n/v2/cameras.ts` are LF. Edit bytes-safe; check `git diff --stat`.
- Another session has uncommitted edits in main's `Cameras.tsx`, `RecordControl.tsx`, `cameras.ts` i18n, `wire.ts`, `api.ts` (recording work); this branch is from main without them, so expect merge conflicts in those exact files and keep slice 1 edits small there.
- The chip "No signal" counts `signal === 'down'` only; a camera switched off on purpose is not in it (keep: honest, matches design "No signal" = failing).
- Tile ring on the Cameras page is transparent in the design (D 5287) while the wall shows rings; current code already draws rings only on the wall variant.
