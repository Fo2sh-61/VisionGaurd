# Danger areas — slice 1 note

Design file = `VisionGuard-Console.dc.html` (DC). Line numbers refer to it. Nursery profile only.

## 1. DESIGN

### Page frame (DC 855-1000), Manager and Teacher
Route key `danger` (nav label "Danger areas" / "مناطق الخطر", nav badge = people inside and not acknowledged, hidden when engine down; DC 5248). Scrolling column, then (when an area is selected) a right detail panel (width var(--detailW), border-inline-start, panel bg).

Top to bottom of the main column:
1. Engine-down banner (only if `down`, amber dot, bold): EN "VisionGuard isn't answering. Last update 15:20." / AR "VisionGuard لا يستجيب. آخر تحديث 15:20." (DC 859, 5260). Real equivalent: engine unreachable, no time invented.
2. Header row. Left: H1 "Danger areas" / "مناطق الخطر"; lead "Places children must never reach, and the whole building after closing." / "أماكن يجب ألا يصل إليها الأطفال أبدًا، والمبنى كله بعد الإغلاق." Right: 
   - Teacher only: grey note "Only a manager can edit danger areas." / "المديرة فقط تعدّل مناطق الخطر."
   - Wall button (both roles), icon = four corner brackets (expand), label t.wallBtn (existing console string for wall/full-screen). Opens the camera wall filtered to danger cameras, title "Danger areas · full screen" / "مناطق الخطر · ملء الشاشة" (DC 5281).
   - Manager only: primary button "+ Add an area" / "+ إضافة منطقة".
3. States (exclusive):
   - loading: grid of 6 skeleton cards (16:9 block pulsing + two bars).
   - empty: centred card. Manager: "No danger areas yet. Start with the stairs and the main exit." / "لا مناطق خطر بعد. ابدأ بالسلالم والمخرج الرئيسي." + button "+ Add an area". Teacher: "A manager hasn't set up danger areas yet." / "لم تُعِدّ المديرة مناطق الخطر بعد." (no button).
   - not running (feature on for no camera): "Danger areas isn't switched on for any camera. A manager can turn it on in System health." / "ميزة مناطق الخطر غير مفعّلة على أي كاميرا. يمكن للمديرة تفعيلها من حالة النظام." (DC 5327; DC states `stt` 5323).
   - normal: items 4-6.
4. Summary tiles, 4 across (DC 4904), label / value / colour:
   - "Someone inside now" / "شخص بالداخل الآن" red (count of unpaused areas with someone inside)
   - "Entries today" / "دخول اليوم" default text colour (DC hardcodes 4; real = sum of today's entries)
   - "Areas watched" / "مناطق مراقَبة" accent green (areas not paused)
   - "Paused" / "متوقفة مؤقتًا" grey (paused count)
5. Card grid (auto-fill, min 300px, gap 14). Card = 16:9 picture button + body; 2px outline: accent when selected, red when someone inside (and not paused/down), else none.
   - Picture (LTR forced): camera frame, red hatched polygon (pattern `nhatch`: red 10% fill + 45deg red 55% stripes, 2px dashed red `7 5` stroke), if inside a red person box with tag "ENTERED AREA" / "دخل المنطقة" (red bg, white text, 9.5px, bold, letter-spaced); top-left camera name.
   - Body line 1: area name (bold, click opens detail) + status chip right: "Someone inside" / "شخص بالداخل" (red), "Clear" / "خالية" (green), "Watching from 16:00" / "المراقبة من 16:00" (grey), "Paused by Dina · 14:02" / "أوقفتها دينا · 14:02" (grey), engine down "No data" / "لا بيانات".
   - Line 2 schedule: "Always" / "دائمًا" or "After closing · 16:00–07:30" / "بعد الإغلاق · 16:00–07:30".
   - Line 3: "Inside now **N**" (red bold) / "بالداخل الآن" ; "Entries today **N**" / "دخول اليوم". Manager only, pushed to end: "Watch" / "مراقبة" + on/off switch (36x20 pill; aria/title "Pause"/"Resume" = "إيقاف مؤقت"/"استئناف"). Toast on toggle: "Area paused." / "تم إيقاف المنطقة مؤقتًا."; "Area watched again." / "عادت مراقبة المنطقة."
6. Footnote: "Anyone entering counts, adult or child. Use 'After closing' for places staff use during the day, like the kitchen." / "أي شخص يدخل يُحتسب، بالغًا أو طفلًا. استخدم «بعد الإغلاق» للأماكن التي يستخدمها العاملون نهارًا مثل المطبخ."

Design sample areas (DC 3870-3878; fixtures, do not ship): Stairs/السلالم, Main exit/المخرج الرئيسي (someone inside since 15:17), Storage room/غرفة التخزين, Kitchen/المطبخ (after), Whole building/المبنى كله (after).

### Detail panel (DC 912-1000), opens on card click
Header: area name (18px bold) + camera name; close "×" (title t.close). Then:
- Status strip (tone-coloured, dot): inside = "Someone inside since 15:17" / "شخص بالداخل منذ 15:17"; else the card chip text.
- Live picture 16:9 with hatched polygon, person box "ENTERED AREA", bottom-right "LIVE · 15:20" (t.liveBadge).
- Two boxes: "Inside now" / "بالداخل الآن" (red), "Entries today" / "دخول اليوم".
- Card with two rows: "Watched: Always | After closing · 16:00–07:30" / "المراقبة: دائمًا ..." ; "Alert: immediately" / "التنبيه: فورًا".
- History block (DC 4391-4402, nHist): title/cover, period switch "7 days"/"7 أيام" and "December"/"ديسمبر"; big stat (entries count, red if >0, label "entry"/"entries" = "دخول"/"مرات دخول"), take "Entered {n} times in {d} days[, all in the afternoon]." / "دخل أحدهم {n} مرات في {d} أيام[، كلها بعد الظهر]." or "Nobody entered." / "لم يدخل أحد."; bar chart "Entries per day" / "مرات الدخول لكل يوم"; up to 3 moment thumbnails "Someone entered · still open" / "دخل شخص · ما زال مفتوحًا" / "Someone entered" / "دخل شخص"; link "All entries in Incidents →" / "كل مرات الدخول في الحوادث" (goes to Incidents = slice 3, so NOT in slice 1); empty "Nobody entered in this period." / "لم يدخل أحد في هذه الفترة."
- Events list (DC 4906-4913, data `evs`): rows time + dot + "Someone entered" / "دخل شخص" (red) or "Area clear again" / "المنطقة خالية مجددًا" (green), with "Watch clip" button on enter rows. Range chips "Today"/"اليوم", "7 days"/"7 أيام". Empty "Nobody entered today." / "لم يدخل أحد اليوم."
- Buttons: red "Acknowledge" (t.ackAlert, only when someone inside and not yet acknowledged; toast "Acknowledged — recorded under your name." / "تم التأكيد — سُجّل باسمك."). Manager only: "Pause"/"Resume" (toggle) and "Edit area" / "تعديل المنطقة". Teacher: text "Only a manager can edit danger areas." (no pause, no edit; Teacher CAN acknowledge).

### Editor (DC 773-853, shared with Rooms; danger variant)
Back link "← Danger areas" / "→ مناطق الخطر"; discard bar "Discard changes?" / "تجاهل التغييرات؟" + "Discard"/"تجاهل", "Stay"/"البقاء". Title "Add a danger area" / "إضافة منطقة خطر", edit: "Edit {n}" / "تعديل {n}". Lead "Click on the picture to draw the place children must never reach." / "اضغط على الصورة لرسم المكان الذي يجب ألا يصل إليه الأطفال أبدًا." Two columns (1.55fr / 1fr): left live camera picture (click to add points, red hatched polygon, dots, caption "N points · at least 3 points | closed shape" / "نقطة واحدة"/"{n} نقاط", "3 نقاط على الأقل"/"شكل مغلق"), buttons Undo point / Clear points (t.undoPt, t.clearPts), camera-offline warning chip. Right card: Name (placeholder "e.g. Stairs" / "مثال: السلالم"); Camera select (only cameras assigned to danger; offline ones suffixed " — offline since 09:12" / " — متوقفة منذ 09:12"); "Watched" chips: "Always"/"دائمًا", "After closing"/"بعد الإغلاق", "Custom"/"مخصص" (+ two time inputs, "to"); hint: after = "16:00–07:30, and all day on days off" / "16:00–07:30، وطوال اليوم في أيام العطلة", always = "Day and night, every day" / "ليلًا ونهارًا، كل يوم"; "Alert after [n] seconds" / "نبّه بعد ... ثانية"; Notify chips "In-app"/"داخل التطبيق", "Email"/"البريد", "Push"/"الهاتف"; Save "Save"/"حفظ" (dimmed 50% + reason under it: "Give the area a name first" / "سمِّ المنطقة أولًا", "Draw at least 3 points first" / "ارسم 3 نقاط على الأقل أولًا"); Cancel; when editing: red "Delete area" / "حذف المنطقة" -> confirm "Delete {n}? Its history stays." / "حذف {n}؟ يبقى سجلها." with Delete / "Keep"/"إبقاء". Toasts "Area saved." / "تم حفظ المنطقة.", "Area deleted." / "تم حذف المنطقة."
Teacher never sees the editor (DC 4855 `S.nEd && !teacher`).

### Camera tile AI layer (DC 4772-4788, only to know the look)
Danger tile badge: "Clear · watched always" / "خالية · مراقبة دائمًا"; "1 person inside since 15:17" / "شخص بالداخل منذ 15:17"; after-hours: "Staff at work · watched from 16:00" / "عاملة تعمل · المراقبة من 16:00" (design names staff — NOT in slice 1, see honesty).

### Home card (Teacher, DC 458-461): "Danger areas" / number in red / "person inside now" / "شخص بالداخل الآن" / "Main exit · since 15:17". Belongs to Home note; it consumes the same data.

### Role summary
Manager: all of the above. Teacher: sees page, wall, cards, detail, events, acknowledge; no Add, no switch, no Pause, no Edit, with read-only sentence. (DC 5223-5224 capability table: Teacher "Acknowledge alerts" yes; "Add and edit rooms and danger areas" no.)

## 2. CURRENT CODE

Console (`E:/VG-nursery/web/src`, LF files unless noted):
- `pages/Intrusion.tsx` (474 lines, LF) — component `Intrusion`: already has header + `StatTiles` (4: in zone now / entries today / zones watching / paused), grid of `zcard` (picture via `ZoneScene variant="card"`, status chip, switch, schedule, counts), `PageCover` large camera, `DetailPanel` with status chip, picture, counts, "Watched"/"Alert" rows, paused-by line, Event log with `Segmented` today/last7, per-row "Watch clip" / "No clip kept", Edit zone + Pause/Resume. Admin-gated by `useAccount().role === 'admin'`. Polls `getZoneCards` every 5 s, `getBreaches` every 3 s. Deep link `?scene=` via `useLinkedItem`, `?window=` from Ask.
- `app/zonesView.ts` (86 lines, LF) — pure helpers: `CHIP` tone colours, `statusText`, `scheduleText` (always / outsideWorking "Outside working hours · {a} to {b}" / custom / working), `shortDuration`, `countText` (dash when null), `zoneTotals` (watching, paused, unreadable, inNow, entriesToday, inNowUnknown), `eventIsInside`, `eventClipNote`.
- `components/AreaEditor.tsx` (473 lines) — `AreaEditor kind="zone"|"station"`, `ZoneAlertField`, `AreaBase`; zone modes `always | outsideWorking | custom`; rules in `app/areaRules.ts`.
- `components/AreaPicture.tsx` (88) — read-only picture + polygon, `withoutZone`. `components/ZoneScene.tsx` — what the zone cards draw (bodies + zone, no names).
- i18n: `i18n/v2/zones.ts` (`v2.zones.*`, English complete, Arabic draft), `i18n/v2/editor.ts` (`v2.editor.*`), old keys `zones.*` in `i18n/en.ts` and `ar.draft.ts` (title "Restricted zones").
- Data: `services/api.ts` (CRLF) `getZoneCards`, `createZone`, `updateZone`, `deleteZone`, `setZoneEnabled`, `getBreaches(period, lang, zoneId)`; mappers `toZoneCard` in `services/wire.ts`; types `ZoneCard`, `ZoneDraft`, `Breach` in `types.ts` (CRLF).
- Route `app/routes.tsx:149` `<Route path="intrusion">`; nav entry `app/navigation.ts:63` id `intrusion` (label key from line 88 `intrusion: 'zones'`).

Engine (`E:/VG-nursery/engine/vg`):
- `api/app.py` (CRLF): `GET/POST /zones`, `PATCH/DELETE /zones/{id}` (lines ~3495-3540), `GET /breaches?window&zoneId` (~3642), `GET /breaches/{id}/clip`, `POST /attention/{item_id}/ack` (~5265). 
- `api/live.py` (CRLF per AGENTS: api/*.py): `LiveStore.zones()`, `_zone_status` (statuses personInZone | clear | paused | outsideHours | cameraOffline | detectorStopped), `_wire_zone`, `update_zone`/`set_zone_enabled`, `delete_zone`, `breaches()` (one row per scene, `open` while running, `dwell_seconds`, `clip_state`), `attention()` (item `intrusion:<sceneId>`), `acknowledge()` (writes audit entry first, then `alerts_store.ack`).
- `api/schemas.py` (CRLF): `Zone` (has `breaches_today`, `in_zone_now`, `status`, `watched`, `alert_after_seconds`, `notify_in_app/email`, `paused_by`, `paused_at`), `Breach` (`at`, `status` open/resolved, `dwell_seconds`, `end_reason`), `ZoneUpdate`, `WatchedHours`.
- `features/zones.py` (ZonesWorker), `events/zones.py` (SceneStore), `areas.py` (Area/AreaStore, `paused_by`, `paused_at`; no reason field).
- Permissions: `auth/deps.py` `ADMIN_WRITE_PREFIXES` includes `/zones` (admin-only writes; nursery = Manager); `/attention` is not admin-gated so Teacher can acknowledge.
- Mobile twin exists: `mobile/src/pages/Intrusion.tsx`, `mobile/src/components/AreaEditor.tsx`, `AreaPicture.tsx`, `ZoneScene.tsx` (separate copies, not shared with web).

Facts the edit depends on:
1. The web page already implements ~90% of the design; slice 1 is a restyle + wording + role + small additions, not a rebuild.
2. "Zones" wording lives in two key families (`zones.*` old, `v2.zones.*` new) and the page title uses `zones.title`; `scheduleText` outsideWorking reads school hours from `getSchoolProfile`.
3. Admin-vs-teacher is `role === 'admin'` in the page and a path prefix list in the engine; the rename Manager/Teacher is decided elsewhere (accounts note) — do not hardcode role strings here, use the one helper the accounts slice provides.

## 3. GAP

Console (smallest edits to `Intrusion.tsx` / `zonesView.ts` / i18n):
- Rename every visible string to the design wording (table above): title "Danger areas", lead, button "Add an area" (design has no "Draw"), status chips ("Someone inside", "Clear", "Watching from {from}", "Paused by {name} · {time}"), tile labels, schedule labels ("Always", "After closing · {to}–{from}"), footnote, empty/off/read-only sentences. Add to `i18n/v2/zones.ts` in English and Arabic. Remove "feet inside / last 3 clips" footnotes only if the owner wants; they are true and may stay as a small second footnote (recommended: keep, they are honest).
- Teacher: hide Add, switch, Pause, Edit; show the read-only sentence; keep Acknowledge. 
- Wall button: add (see Cameras note for wall filter "danger"); if wall not ready, link to Cameras with the danger filter.
- Detail status strip "Someone inside since HH:MM": time = `at` of the newest breach with `open === true` for that zone. `getBreaches(period, lang, zoneId)` is already loaded for the selected zone, so no new endpoint: take `breaches.find(b => b.open && selected.enabled)?.time`.
- Acknowledge button in detail panel: the engine has `POST /attention/{item_id}/ack` with id `intrusion:<sceneId>` (acknowledges ONE scene and takes it off Home). Smallest mechanism: on click, ack the newest open scene's attention item; show toast text "Acknowledged — recorded under your name." Hide the button when there is nothing to ack. Needs a small `acknowledgeAttention(id)` in `api.ts` if Home does not already export one (check `grep ack services/api.ts`; only `acknowledgeStation` was found in this worktree, so Home may call it inline).
- Editor: reuse `AreaEditor kind="zone"`. Rename watched chips: `always` -> "Always", `outsideWorking` -> "After closing" (hint "16:00–07:30, and all day on days off" using school hours), custom unchanged. Title/lead/back/Save/Delete wording to design. Add the Push chip only if the engine can send push (it cannot today — see honesty). Keep `ZoneAlertField` ("Alert after N seconds").
- Wording must not say "zone" or "Restricted" anywhere (rename keys values, not key names, to avoid churn).

Engine: nothing is blocking for slice 1. Exact comparison of what the design needs vs what exists:

| Design element | Exists? | Where |
|---|---|---|
| Area list, polygon, camera | yes | `GET /zones` -> `ZoneCard` |
| Inside now (count) | yes | `inZoneNow` (null when unreadable) |
| Status incl. paused/outside hours/camera offline | yes | `status` |
| Entries today | yes | `breaches_today` -> `detectionsToday` (counts scenes, i.e. entries) |
| "Inside since HH:MM" | derivable | newest open `Breach.at`; no new field |
| Events list today / 7 days with clip | yes | `GET /breaches` |
| "Area clear again" rows | NO | engine logs one scene row per entry with `dwell_seconds`/`end_reason`; "clear again" = scene end time = `at + dwell`. Derive in console or omit; do not invent |
| Pause (switch/button) | yes | `PATCH /zones/{id} {enabled}` (admin), audited |
| Paused by name + time | yes | `paused_by`, `paused_at` |
| Pause reason text | NO | no field, no UI in design either; the design shows only "Paused by Dina · 14:02". Do not add a reason box |
| Schedule always / after closing / custom | yes | `watched.mode` always / outsideWorking / custom; hours from school profile |
| Alert delay | yes | `alert_after_seconds` |
| Notify in-app / email | yes | `notify_in_app`, `notify_email` |
| Notify push | NO | no push channel in the zone model |
| Area-level acknowledge | PARTIAL | only scene-level via `/attention/intrusion:<sceneId>/ack`; no "area acknowledged" state. Enough for slice 1 |
| Teacher can acknowledge | yes | `/attention` not under admin prefix |
| Teacher cannot edit/pause | yes | `/zones` is in `ADMIN_WRITE_PREFIXES` (verify the Teacher role keeps "operator" level, not admin) |
| 7-day / December history stat and bar chart | partial | derivable from `getBreaches('last7')`; "December" (month) window: `window_days` — check it supports 30 days (Ask uses last30) |
| "All entries in Incidents" link, moment thumbnails with AI overlay | NO | Incidents is slice 3 |
| Camera tile AI badge "1 person inside since 15:17" | derivable | belongs to Cameras note |
| Staff names in the kitchen / whole-building tile | NO | zones feature never names anybody (rule 1) |

## 4. HONESTY

- Everything in design lines 3870-3878 and 4766-4790 (sample areas, "Dina 14:02", "Wed 16:40", Entries = 4, "15:17", "15:20") is fixture. Ship none of it.
- "Entries today" tile: sum of real `breaches_today`; if some areas are unreadable and sum is 0, show "—" (existing `unreadable` logic) plus the existing warning "{count} zone(s) cannot be read right now…" reworded "area(s)".
- Inside now per area: dash `—` with the existing reason tooltip when the detector/camera is down (rule 4, rule 5). Never 0.
- Status chip must come from `status` (never default "Clear"). Map: personInZone -> "Someone inside", clear -> "Clear", paused -> "Paused by {name} · {time}" (use `pausedBy`/`pausedAt`, fall back to "Paused"), outsideHours -> "Watching from {from}" (from school hours; if hours missing say "Outside working hours · no working hours are set in Settings", existing key), cameraOffline / detectorStopped -> existing honest labels (engine words) rather than the design's "No data".
- Engine-down banner: show only on a real failed poll; no invented "Last update 15:20" — show last successful fetch time or omit the time.
- "Whole building"/Kitchen tile text "Staff at work · watched from 16:00": DO NOT show; zones do not identify anybody. Show only count and status.
- Push chip in the editor: omit (no push for zones). If kept visible it is a dead control. In-app and Email only.
- "Area clear again" rows: show only if derived from a scene's end (`at + dwellSeconds`, `open === false`, `endReason` not limit/shutdown). Otherwise omit; one line per entry showing "Entered · stayed {d}" (existing `evStayed`) is already truthful.
- Acknowledge: if the attention item cannot be found (already acknowledged, or alert-in-app off for that zone), hide the button rather than show a dead one. The audit entry is written by the engine before the ack (rule in `acknowledge`).
- Monthly "December" period and moment thumbnails, "All entries in Incidents": absent in slice 1 (Incidents not running); if the History block is built at all, only the 7-day bars and the take line, titled by real data.
- Alert delay semantics: with a delay, the Home/bell item appears only after the delay; the detail "Alert: immediately" must read the real rule ("After N s inside" existing key), not a hardcoded "immediately".
- Teacher read-only sentence is a real rule, keep it.
- Pause reason: none exists; do not ask for one.

## 5. TRAPS

- Do not rewrite `Intrusion.tsx` from the design HTML: it already encodes rules (rule 1: no names on the picture; `ZoneScene` draws only bodies; `CameraFrame` polls recognition boxes with names unless `detections={false}`; `ZoneScene`/`AreaPicture` use `withoutZone` and do that). Keep `ZoneScene` for every picture, including the new detail one.
- `ZoneCard.detectionsToday` is `breaches_today` (scene count). "Entries today" and "inside now" are not the same thing; an open scene counts as an entry already.
- `Intrusion.tsx` wraps the editor via early `return` when `editing !== null`; Teacher must not reach that state (guard `startEdit`, not only the buttons).
- Role check is `role === 'admin'` in the page; the accounts slice renames Manager/Teacher. Check what the role union is in `AuthContext` before editing; do not add a second check. Server decides (path prefixes in `auth/deps.py`); `/attention` ack must stay open to Teacher. Do not move `/zones` out of `ADMIN_WRITE_PREFIXES`.
- Pausing a zone uses `PATCH /zones/{id}` which is audited on the engine; keep awaiting the engine before updating UI (existing `run()` helper), as the comment says "this state is a safety claim".
- Wall button: `CameraContext.tsx`, `components/cameras/board.ts` (feature filter list uses `CameraFeature` 'intrusion') must map the design's filter id `danger` to the existing `intrusion` camera feature. Cameras note owns that; just call it.
- `v2.zones.*` Arabic is marked draft, and old `zones.*` keys exist in `en.ts` and `ar.draft.ts`; there may be a test that every English key has an Arabic twin and that no key is unused. Add both languages together.
- `mobile/src/pages/Intrusion.tsx` is a separate copy sharing nothing with web; the nursery scope for slice 1 is the console. Do not rename shared engine fields (`Zone`, `/zones`, `intrusion` kind, feature name `intrusion`); only visible strings change. Engine feature name stays `intrusion` (design FEATS uses `intrusion` too, DC 5807).
- Tests that mention zones: `engine/tests/test_api.py` (`/zones`, `zoneId`), `test_zones*.py`, `test_area_endpoints.py`; keep response shapes unchanged and they stay green. Web has check:format tests (known failing 7 — compare with HEAD).
- Files: `api.ts`, `types.ts`, `wire.ts`?, `engine/vg/api/*.py` are CRLF; `Intrusion.tsx`, `zonesView.ts`, `AreaEditor.tsx`, i18n files are LF. Edit bytes-safe; check `git diff --stat`.
- `scheduleText` for outsideWorking shows "Outside working hours"; design wants "After closing · 16:00–07:30". Nursery hours come from the school profile (`hoursFrom/hoursTo`); the design's 16:00–07:30 is "closing to opening", i.e. `hours.to`–`hours.from`, already the order used.
- Design says "Watching from 16:00" for an after-closing area during the day; engine status for that is `outsideHours` — same meaning, wording only.
