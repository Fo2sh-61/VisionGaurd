# Shell note (slice 1): sidebar, top bar, bell, user menu, sign-in, routes, deletions

Design file = `VisionGuard-Console.dc.html` (DC). Nursery profile only. Nursery data and render are in the script from line 3847; `nVals` starts ~4700; nav at 5247-5250; bell items 5229-5238; status card 5266-5271.
`tr(en, ar)` = English, Arabic. `teacher = !isAdmin`.

## 1. DESIGN

### 1.1 Frame (DC 156-208, 3445-3560)
- Sidebar 228 px (`--panel`), top bar 62 px with a bottom hairline, then page. Same frame as today's `AppShell`. No change to the frame itself.
- Product name in sidebar and sign-in = `VisionGuard`. Under it the nursery's own name (`siteName` = `P.name`, DC 4185). "Little Stars Nursery" is sample text: ship the real `site_name` (`useSiteName()`), blank = draw nothing.
- The design sidebar has NO plan chip, NO "Pro features" / "Paused" groups. Order: logo+name, nav list, "SYSTEM" heading, system list, spacer, status card.

### 1.2 Sidebar nav (DC 5247-5250; row style 171-185)
Row = full-width button, label on the start side, optional amber pill badge on the end side (`--am-bg`/`--am`, 11 px bold). Active = `--card` bg, `--ac` text, weight 600, shadow `--sh`. Text only, no icons.

Manager, top to bottom:
| # | id | EN | AR | badge rule in design |
|---|---|---|---|---|
| 1 | home | Home | الرئيسية | none |
| 2 | rooms | Rooms | الغرف | rooms "children alone" or "can't confirm a teacher", not acknowledged (slice 2) |
| 3 | danger | Danger areas | مناطق الخطر | areas with someone inside now, not paused; hidden once acknowledged |
| 4 | incidents | Incidents | الحوادث | open incidents not acknowledged (slice 4) |
| 5 | pickup | Pickup log | سجل الاستلام | count of pickup alerts in the bell (slice 3) |
| 6 | staffatt | Staff attendance | حضور العاملين | staff "not arrived" count, none at 0 |
| 7 | staff | People | الأشخاص | none |
| 8 | insights | Insights | الرؤى | none |
| 9 | cameras | Cameras | الكاميرات | none (Cameras is LAST of the main list) |

Heading `SYSTEM` / `النظام` (10.5 px bold, .1em tracking, `--tx3`), then: 10 health "System health" / "حالة النظام"; 11 settings "Settings" / "الإعدادات". No badges there.

Teacher (DC 5245-5250): Home, Rooms, Danger areas, Incidents, Pickup log, Cameras; system list = Settings only. Staff attendance, People, Insights, System health dropped. Accounts is in no sidebar (user menu, Manager only).
CONFLICT TO RESOLVE: the design keeps Incidents in the Teacher nav; spec.md line 28 and N1-FR-002 do not list it. Incidents is "not running yet" in slice 1 anyway. Default: follow the spec text (no Incidents for Teacher); ask the owner.
Teacher forced to a Manager screen: design does `if (teacher && [staffatt, staff, health, accounts, insights]) scr = 'home'` (same as today's `RequireRole` -> `<Navigate to="/">`).
Engine down: every badge hidden (`down ? null : ...`).

### 1.3 Status card at sidebar foot (DC 190-195, 5266-5271)
A button (card, radius 12, `--sh`, hover `--pop`): 7 px dot + title (13 px bold), sub 12 px `--tx3`. Click = go Home.
- Calm, colour `--ac`: EN "Little Stars is calm" / AR "ليتل ستارز هادئة" (nursery name inserted); sub "Nothing needs you right now." / "لا شيء يحتاجك الآن."
- Attention, colour `--am`: "{n} things need your attention" / "{n} أمور تحتاج انتباهك"; sub "Open the list on Home" / "افتح القائمة في الرئيسية". n = Home attention list (all bell items except "below target ratio").
- Engine down, `--am`: "VisionGuard isn't answering" / "VisionGuard لا يستجيب"; sub "Last update 15:20" / "آخر تحديث 15:20".

### 1.4 Top bar, left to right (DC 198-230)
1. Date, start side, 13.5 px `--tx3`, flex 1. EN "Sunday, 13 December 2026 · 3:20pm" / AR "الأحد، 13 ديسمبر 2026 · 3:20 م".
2. SEARCH box (nursery only): button 300x36, `--line` border, magnifier, placeholder EN "Search rooms, staff, adults, incidents…" / AR "ابحث عن الغرف والعاملين والبالغين والحوادث…", key chip "Ctrl K" (LTR, mono). Opens an overlay (DC 4695-4703): groups Rooms / Staff / Authorised adults / Incidents / Pages; empty "Nothing found. Try a room, a name or a family." / "لم يُعثر على شيء. جرّب غرفة أو اسمًا أو عائلة."; blank "Type a room, a name, a family or a page." / "اكتب غرفة أو اسمًا أو عائلة أو صفحة."; keys "↑ ↓ to move · Enter to open · Esc to close" / "↑ ↓ للتنقل · Enter للفتح · Esc للإغلاق". This is SLICE 5 (N5-FR-004).
3. Cameras-up status: dot + "13 of 14 cameras up" / "13 من 14 كاميرا تعمل" (amber in the sample because one camera is down). Click goes to System health.
4. EVACUATION button (nursery only): 34 px, 1.5 px `--line` border, red running-figure icon, EN "Emergency evacuation" / AR "إخلاء طارئ". Opens a full-screen overlay (DC 3496-3600): timer, exit-door face matches, "Not out yet · {n}", "End evacuation" / "إنهاء الإخلاء", also "Staff roll call" / "تفقّد العاملين". This is SLICE 4 (N4-FR-003).
5. Bell: 36 px round, red count badge at inline-end, label "Alerts" / "التنبيهات".
6. User block: name 13.5 px bold over role 11.5 px `--tx3`, then 34 px avatar (initials, `--chip`/`--ac`). Role EN "Manager" / AR "مديرة"; EN "Teacher" / AR "معلمة". Names are from the account (sample: Dina Fahmy, Sara Adel).

### 1.5 Bell popover (DC 3466-3480; items DC 5229-5238)
370 px card under the bell. Header "Alerts" / "التنبيهات" + link "Mark all read" / "تعليم الكل كمقروء". Row = 8 px dot (red / amber / grey "quiet"), bold title + time at the end, sub line 12.5 px `--tx2`; click opens the thing and closes the popover. NO acknowledge in the popover: Acknowledge is on Home's attention list ("Acknowledge" / "تأكيد الاطلاع"; toast "Acknowledged — recorded under your name." / "تم التأكيد — سُجّل باسمك."). Footer, nursery only: "See all in Incidents →" / "اعرض الكل في الحوادث ←" (slice 4). Number = open items, 0 after Mark all read. Down = empty list, no number.
Rows in the design:
1. red, Rooms: "Toddlers B: children alone · 0:45" / "الدارجون ب: أطفال بمفردهم · 0:45"; sub "No teacher seen since 15:19" / "لم تُرَ معلمة منذ 15:19"; action "Open room" / "افتح الغرفة" (slice 2)
2. red, Danger areas: "Main exit: someone inside" / "المخرج الرئيسي: شخص بالداخل"; sub "Entered 15:17 · still inside" / "دخل 15:17 · ما زال بالداخل"; action "Watch live" / "شاهد مباشرة" (SLICE 1, real)
3. red, Pickup log: "Adam Fawzy left with Samir Fawzy · not authorised" / "خرج آدم فوزي مع سمير فوزي · غير مصرّح له" (slice 3)
4. amber, Pickup log: "Unknown adult at the pickup door · 15:04" / "بالغ غير معروف عند باب الاستلام · 15:04"; sub "Not on the authorised list" / "ليس ضمن قائمة المصرّح لهم" (slice 3)
5. amber, Rooms: "KG1: can't confirm a teacher" / "روضة ١: لا يمكن تأكيد وجود معلمة"; sub "Someone is there, but no face is close enough" / "يوجد شخص، لكن لا وجه قريب بما يكفي" (slice 2)
6. grey, "Pickup · quiet note" / "الاستلام · تنبيه هادئ": "Not sure: Jana Saleh with Nadia Saleh · 71%" (slice 3)
7. amber, Rooms: "Toddlers A below target ratio 1:6" / "الدارجون أ أقل من النسبة المستهدفة 1:6" (slice 2; not in Home list or card count)
8. grey, Cameras: "Garden camera offline" / "كاميرا الحديقة متوقفة"; sub "Offline since 09:12 · the garden is not watched" / "متوقفة منذ 09:12 · الحديقة غير مراقَبة"; action "Camera details" / "تفاصيل الكاميرا" (SLICE 1, real)

### 1.6 User menu (DC 3482-3495)
250 px popover. Head: name bold, role (nursery), email (LTR, end-aligned). Items: "System health" / "حالة النظام" (design shows it for both roles via `showHealthMenu: true`; hide for Teacher), "Settings" / "الإعدادات", "Accounts" / "الحسابات" (Manager), language toggle (shows the other language), theme toggle ("Dark theme" / "المظهر الداكن"), divider, "Sign out" / "تسجيل الخروج" in red.

### 1.7 Sign-in (DC 111-155)
Centered 400 px card: logo tile + "VisionGuard" + nursery name. Title "Sign in" / "تسجيل الدخول". Fields "Email" / "البريد الإلكتروني", "Password" / "كلمة المرور". Button EN "Sign in" / AR "دخول". The design also has "Create one" and a create-account form with "New accounts start as Teacher. A manager can change this." / "الحسابات الجديدة تبدأ بدور معلمة، ويمكن للمديرة تغيير ذلك." That contradicts N1-FR-003: DO NOT SHIP the create-account tab or that sentence. The device line "This computer: guardroom-01 · Ubuntu 24.04 LTS" is sample text, no source: omit. Real and kept though not in the design: "Remember me", the engine's own error message.

### 1.8 Roles (Main.dc.html 82-83)
Manager = everything incl. staff attendance, staff and authorised adults, System health, accounts. Teacher = Home, Rooms, Danger areas, Pickup log (today), Cameras; acknowledges alerts; no staff records, health or accounts. (Accounts matrix, "Little Stars needs at least one manager." is the accounts area, DC 5215-5228.)

## 2. CURRENT CODE

Line endings observed: CRLF = `web/src/app/navigation.ts`, `web/src/types.ts`, `web/src/i18n/en.ts`. LF = Sidebar.tsx, TopBar.tsx, AlertBell.tsx, routes.tsx, AppShell.tsx, Login.tsx, useAlertFeed.ts, useNavBadges.ts, useAttention.ts, AuthContext.tsx, devicePrefs.ts, services/api.ts, wire.ts, i18n/keys.ts, ar.draft.ts, i18n/v2/*.ts, cameras/board.ts. (AGENTS.md says api.ts is CRLF; it is not here.) Check `b"\r\n" in read_bytes()` per file and `git diff --stat` after.

- `app/navigation.ts`: `NAV: NavEntry[]` (id, path, section 'main'|'system', icon, `role?: 'admin'`, `feature?: 'vehicles'|'stations'`), `navFor`, `navSectionsFor(role, hidden)`, `pathFor`, `iconFor`, `homeTools()` (attendance, counting, vehicles), `UNLISTED` (weapons, lost-items, track), `PAGE_OF` (developer-console page ids: cameras, intrusion->zones, stations, vehicles->plates, system->health). Today: main = attendance(admin), people(admin), counting, vehicles, intrusion, stations, cameras; system = system, users(admin), settings. Facts: labels live in i18n `nav.<id>.label`; `ToolId` (`types.ts` 665) drives `i18n/keys.ts`, which requires `nav.<id>.label` and `.blurb` for every id.
- `components/Sidebar.tsx` `Sidebar`: brand + Free/Pro `plan-chip` (admin button to `/plan`), Home `NavLink`, groups from `navSectionsFor(account.role, account.hiddenPages)`, "Paused" / "Pro features" groups from `useLicence().status(item.feature)`, badges from `useNavBadges()` plus a System health issue count (`getSystemHealth` every 30 s, `getCameraSources` for admin, `healthBoard`), bottom `sidebar__status` card (kinds paused / attention / calm / other from `useAlertFeed(false)`, cameras offline, licence ending, cameras over the Free limit). Keys: `nav.home`, `nav.section.system`, `sidebar.calm` ("Site is calm"), `sidebar.calmSub`, `v2.licence.sts*`, `v2.shell.healthNav`.
- `components/TopBar.tsx` `TopBar`, `UserMenu`: date = `useSite().todayLabel` (already "Sunday, 13 December 2026 · 3:20pm" shape), cameras-up `Link` to `/system` (states down / checking / none / ok / some; keys `topbar.engineUnreachable`, `topbar.checkingCameras`, `v2.shell.noCameras`, `v2.shell.camsUp`), engine host note, `<AlertBell/>`, `UserMenu` (Settings Ctrl+, , Language submenu, Help centre, plan item for admin, Learn more submenu, Log out; role text `v2.shell.roleAdmin` "Admin" or `role.it` "IT"). No search box, no evacuation button today.
- `components/AlertBell.tsx` + `app/useAlertFeed.ts` (shared with mobile): button, marker, popover "Alerts" (`bell.title`), "Mark all read" (`v2.shell.markRead`), rows (dot via `toneColors`, title, time, sub); a row click navigates to `item.link` with `state.autoRun`. Feed states `down|failed|checking|off|ready` with `bell.*` words; unread = new since last look (localStorage `vg.alerts.seen.<account>`); chime on increase. Acknowledge is NOT in the bell; it is `useAttention().acknowledge` -> `acknowledgeAttention(id)`, used on Home and pages (matches the design).
- `app/useAttention.ts`: `TARGET` kind->ToolId (weapon, intrusion, station, vehicles, camera, attendance, system), `ACTION` (`attention.action.*`), `attentionLink`. Wire kinds in `services/wire.ts` ~821 and ~904.
- `app/useNavBadges.ts` + `services/navBadges.ts` (parity files): every 15 s `getAttendanceBadge` (admin), `getOpenGateAlertCount` ('vehicles'), `getZonesInNowCount` ('intrusion', hidden at 0), `getAbsentStationCount` ('stations'). Absent = unknown, never 0.
- `app/routes.tsx` `AppRoutes`, `RequireRole`, `RequireSignIn`, `PersonHistoryRedirect`, `GroupRedirect`: /pair, /open, /login, then shell: index Home; attendance(admin), counting, intrusion, stations (FeatureGate), weapons, vehicles (FeatureGate), lost-items, track, people(admin), people/enrol(admin), people/groups/:name, people/history/:name, cameras, cameras/wall, settings, plan(admin), settings/sent, system, users(admin); catch-all `*` -> `/`. `RequireRole` is a hint; the engine decides by path in `engine/vg/auth/deps.py`.
- `app/AppShell.tsx`: Sidebar, DevSignInBanner, TopBar, SiteLinkBanner, LicenceBanner, Outlet. No change needed.
- `pages/Login.tsx` `Login`: sign-in / sign-up modes, remember-me, `login.*` keys; sign-up calls `register(name, email, password)` -> `POST /auth/register`. Engine: `auth/store.py` `SELF_SIGNUP_ROLE = "it"`; `auth/deps.py` `PUBLIC_PATHS` holds `/auth/register` (the comment says closing it is one line); handler `api/app.py` ~2835-2890.
- Role: `types.ts` line 7 `Role = 'admin' | 'it'`; labels `role.admin` "Administrator", `role.it` "IT" (en.ts 128-129; AR "مسؤول", "الدعم الفني"), `v2.shell.roleAdmin` "Admin"/"مدير". `AuthContext` also holds `hiddenPages` (developer console).
- `devicePrefs.ts` `START_PAGES = ['/', '/cameras', '/attendance', '/system']`; `Settings.tsx` ~296 offers `/attendance`.

## 3. GAP (smallest mechanism)

Decision first: keep the wire role values `'admin'`/`'it'` and change only the displayed words (Manager / Teacher). The engine, signed developer commands, DB rows, tests and the phone all use them; a rename of the wire value has no visible gain. Recommended.

1. `navigation.ts` (CRLF): replace `NAV` with the nursery list. New ids: `rooms`, `incidents`, `pickup`, `insights`; reuse `attendance` (path `/attendance`, label "Staff attendance"), `people`, `intrusion` (keep `/intrusion`, label "Danger areas"), `cameras`, `system`, `settings`. `role: 'admin'` on attendance, people, insights, system (and incidents if Teacher loses it). Remove counting, vehicles, stations (icons, `feature`, `PAGE_OF`, `homeTools`). Take `users` out of NAV (user-menu item; keep the `/users` route).
2. `types.ts` `ToolId` (CRLF): add the new ids, remove counting / stations / vehicles LAST (see trap 5). Add `nav.<id>.label` + `.blurb` for each new id in `en.ts` (CRLF) and `ar.draft.ts`.
3. `Sidebar.tsx`: labels from `nav.<id>.label`; badges through the existing `useNavBadges` with real sources only: Danger areas = `getZonesInNowCount`, Staff attendance = existing `getAttendanceBadge` (tooltip key `nav.badge.attendance`); Rooms / Incidents / Pickup badges absent until their slices. Status card: keep the calm / attention / other logic and its rule ("calm" only when the feed answered, is running and is empty), swap wording to the nursery strings (new keys). No `feature` on any entry, so the Paused / Pro groups never render: delete them. Licence chip: not in the design; owner decision (default: remove from the nursery sidebar, keep the Plan page reachable from the user menu if the licence is kept). System health badge: not in the design; drop it unless the owner wants it, and then also drop the two polling calls.
4. `TopBar.tsx`: keep date, cameras-up, bell, user block. Role text via new keys `role.manager` / `role.teacher` (AR "مديرة" / "معلمة"). Cameras-up link for Teacher must not go to `/system`. NO search box and NO evacuation button in slice 1. `UserMenu`: add "System health" (Manager) and "Accounts" (Manager), keep language and Log out; Help / Learn more are real website links, keep unless the owner says otherwise.
5. `routes.tsx`: delete `counting`, `stations`, `vehicles`, `people/groups/:name`, `people/history/:name` and the two redirect components; `FeatureGate` import if unused. Add `rooms`, `incidents`, `pickup`, `insights` routes rendering one small "not running yet" page in the design frame (`PageHeader` + `Empty`/`DataNotice`). Old links fall to the catch-all `*` -> `/`: fine.
6. `Login.tsx`: remove sign-up mode (`mode`, `name`, `confirm`, `register` call, keys `login.createAccount*`, `login.haveAccount`, `login.noAccount`, `login.createOne`, `login.limitedAccess`). Engine: remove `"/auth/register"` from `PUBLIC_PATHS` (N1-FR-003) and check `test_authorisation.py` / `test_api.py` for sign-up tests; keep `/auth/website` (open-from-site tickets).
7. `useNavBadges.ts` / `navBadges.ts`: stop polling `getOpenGateAlertCount` and `getAbsentStationCount`.
8. `useAttention.ts`: `TARGET` `vehicles` -> 'vehicles' and `station` -> 'stations' point at deleted ids; `pathFor` would return '/' silently. Either stop the engine emitting them for the nursery (engine area) or map them to a defined page.
9. i18n: add nursery strings (card, roles) in `en.ts` + `ar.draft.ts`; `nav.section.system` stays.
10. Engine Teacher limits (N1-FR-002) are enforced in `auth/deps.py` (`ADMIN_PREFIXES`, `ADMIN_WRITE_PREFIXES`): engine/accounts area; the shell only mirrors it in `navFor`.

## 4. HONESTY

- Rooms, Incidents, Pickup log, Insights, People (children/adults) sidebar rows are shown in the design's order but with NO badge (never 0); the page says plainly it is not running yet (N1-FR-010).
- Bell rows 1, 3, 4, 5, 6, 7 (rooms, pickup, ratio) have no source in slice 1: do not draw them. The bell lists only what the engine's attention feed returns today: danger area (`intrusion`), camera offline (`camera`), staff attendance (`attendance`) where it applies. No placeholder rows.
- Bell footer "See all in Incidents →": absent until slice 4.
- Search box and Ctrl K: absent (slice 5). Do not draw a box that does nothing. The existing Ctrl+, Settings shortcut stays.
- Evacuation button: absent (slice 4). If the owner wants it visible earlier it must open a plain "not running yet" page, never a timer or counts.
- Status card: "calm" only under the existing three-part rule. The design's "Last update 15:20" needs a real last-good time; show it only if known, else only the title.
- Cameras-up colour is the real rule (green all up, amber some down, red unreachable, grey unknown), not the sample's fixed amber.
- Sign-in device line and all sample names (Dina Fahmy, Sara Adel, Little Stars, Hany Fahmy): no source, never ship.
- User-menu System health for Teacher: hidden.

## 5. TRAPS

1. PARITY GATE. `tools/check_parity.py` `PARITY_FILES` must be byte-identical in `web/src` and `mobile/src`: `types.ts`, `services/*`, `app/navigation.ts`, `useNavBadges.ts`, `services/navBadges.ts`, `useAlertFeed.ts`, `useAttention.ts`, `AuthContext.tsx`, every `i18n/*.ts` and `i18n/v2/*.ts` (population, plates, stations, attendance, people, zones too), `populationView.ts`, `peopleView.ts`, `attendanceView.ts`, `stationsView.ts`, `zonesView.ts`, `components/Plate.tsx`, `PlateGlow.tsx`, `plates/kit.ts`, `styles/tokens.css`. The phone is out of scope (spec.md line 270, "its own spec after the console") but the gate runs in `dev.ps1 test` and CI, and mobile imports `navigation.ts` (`app/tabs.ts`, `pages/Tools.tsx`, `pages/Home.tsx`, `components/Icon.tsx`, `askWords.ts`, `useAttention.ts`); its pages Counting, VehicleGate, Stations, Attendance, People, Enrol, Intrusion, Users still use the old ids and keys. DECISION NEEDED before slice 1: (A) remove only the files the console must change alone (at least `app/navigation.ts`) from `PARITY_FILES` with a comment "phone nursery spec pending", leave mobile on its copy; or (B) change both apps in one commit (large). Recommended (A). Never delete an export, `ToolId` value or i18n key from a parity file unless mobile is fixed in the same commit; adding is safe if copied byte-for-byte (keep CRLF). Leave unused shared i18n keys in place.
2. `engine/tests/test_ask.py::test_every_deep_link_is_read_by_the_page_it_points_at` reads `web/src/pages/Counting.tsx`, `Attendance.tsx`, `People.tsx`, `VehicleGate.tsx`, `components/VehicleMovements.tsx` by file name. Deleting one raises FileNotFoundError. Edit the `reads` dict (and the Ask `QUERIES` that route to `/counting`, `/vehicles`) in the same change (Ask area).
3. `engine/tests/test_api.py` (~277) demands one engine endpoint per function in `services/api.ts`; `web/scripts/check-api.ts` is the TS side. Do NOT delete `api.ts` functions or engine endpoints in slice 1 (models and capabilities are shared); delete only console pages and components. Unused exports do not break `tsc`.
4. `services/homeSummary.ts` and `pages/Home.tsx` (`PlatesCard`, `pathFor('attendance'|'counting'|'vehicles')`, `runs('vehicles')`) use the old ids: rewrite Home before removing ids.
5. Office feature names are typed in: `components/cameras/board.ts` (lines 25, 232-234), `components/v2/LiveStrip.tsx`, `CameraSources.tsx` (155-159, `has('vehicles')`), `AreaEditor.tsx` (209), `AlertSettings.tsx` (rule kinds), `app/healthView.ts` `PERSON_PASS`, `devconsole/sections/PlanFeatures.tsx`, `v2/AskPanel.tsx` (`runs('vehicles')`). Change those pages first (their areas); remove the `ToolId` values last or `tsc -b --force` fails.
6. `PAGE_OF` in `navigation.ts` mirrors the developer console's page names (`engine/vg/developer/`, `web/src/devconsole/`); remove vehicles / stations there together, or the developer console lists switches for pages that no longer exist.
7. Role checks live in several places that must agree: engine `auth/deps.py` (truth), `navigation.ts` `role`, `routes.tsx` `RequireRole`, `TopBar` user menu, `Sidebar` (`isAdmin`: plan chip, `getCameraSources`), `useNavBadges` (admin-only attendance call). Display-only rename touches none of them.
8. `Sidebar` calls `getSystemHealth()` for everyone and `getCameraSources()` for admin every 30 s only to compute a badge the design does not show; if dropped, delete both calls and the `healthBoard` import (a Teacher then stops hitting admin-only endpoints).
9. `LicenceBanner` is in `AppShell` but not in the design; `SiteLinkBanner` and `DevSignInBanner` (temporary, fenced DEV-SIGNIN) must stay.
10. `keys.ts` is strict: a missing English key fails the type check; `ar.draft.ts` is `Partial`. `en.ts` is CRLF, so new lines must be CRLF.
11. `Open.tsx` and `Login.tsx` call `navigate(startPage())`; if the start-page list changes keep `/` valid.
12. Closing sign-up: confirm a first Manager can still be created on a fresh install (bootstrap in `auth/store.py`) before removing `/auth/register`.

## 6. DELETE LIST (web/src) when the console is nursery-only (confirm no importer remains)

- Pages: `pages/Counting.tsx`, `pages/VehicleGate.tsx`, `pages/Stations.tsx`. `pages/Attendance.tsx` is the office register but is reused/rewritten as Staff attendance (replace, do not just delete). `pages/People.tsx` and `pages/Enrol.tsx` are replaced by the People area (staff enrolment exists today; children/adults slice 3). `pages/Plan.tsx` follows the licence decision. `Weapons.tsx`, `LostItems.tsx`, `TrackPerson.tsx` are deferred, NOT removed (unlisted routes stay).
- Plates/vehicles components: `components/VehicleAlerts.tsx`, `VehicleLive.tsx` and `VehicleMovements.tsx` and `PlateEditor.tsx` (no importer even today), `VehiclePasses.tsx`, `VehiclePlateFix.tsx`, `VehicleRegister.tsx`, `components/plates/{CarProfile,GateCams,NeedsAction,PlateList,RegisterPanel,Summary}.tsx`. KEEP `plates/kit.ts`, `Plate.tsx`, `PlateGlow.tsx` (parity; CameraFrame, AskPanel, Home use them).
- View logic (web-only copies; mobile still imports its own): `app/populationView.ts` (only Counting), `app/stationsView.ts` (only Stations), `app/peopleView.ts` (People), `app/attendanceView.ts` (Attendance), `app/enrolGuide.ts` (Enrol). Keep `zonesView.ts`, `areaRules.ts`. Deleting a parity file means also dropping it from `PARITY_FILES` (trap 1).
- Styles: `styles/v2/population.css`, `plates.css`, `plates-page.css`, `stations.css` (check `@import` in `main.tsx` / `app.css`); later `attendance.css`, `people.css` when replaced. Keep `plate-glow.css`.
- i18n: `i18n/v2/population.ts`, `plates.ts`, `stations.ts` (later `attendance.ts`, `people.ts`) are spread from `i18n/v2/index.ts` and are parity files: recommended to leave until the phone spec.
- `routes.tsx`: `PersonHistoryRedirect`, `GroupRedirect`.
- Not office, do not delete: `Intrusion.tsx` (becomes Danger areas), `Cameras.tsx`, `CameraWall.tsx`, `SystemHealth.tsx`, `Settings.tsx`, `SentLog.tsx`, `Users.tsx`, `Home.tsx` (rewritten), `Login.tsx`, `Pair.tsx`, `Open.tsx`.
- Tests/scripts naming removed pages: `engine/tests/test_ask.py` (trap 2), `engine/tests/test_api.py` + `web/scripts/check-api.ts` (trap 3), `tools/check_parity.py` (trap 1), `tools/phone_audit.js` (phone only; check it does not open `/counting`), docs `docs/PLAN.md`, `docs/phone-v2-design-diff.md` (prose). The web has no unit tests beyond `web/scripts/check-{format,api,relay}.ts`; none cover navigation.

## 7. What mobile/ takes from web/

Nothing is imported across folders (no alias; separate `src`). The coupling is the byte-copy parity list. "Must not break" means: `python tools/check_parity.py` stays green (or the list is edited with a stated reason), and `cd mobile; npx tsc -b --force` stays clean. Mobile files that depend on shared exports you might change: `app/tabs.ts`, `pages/Tools.tsx`, `pages/Home.tsx`, `components/Icon.tsx` (all `navigation.ts`: `NAV`, `iconFor`, `pathFor`, `homeTools`, `navFor`), `askWords.ts`, `useAttention.ts` (`pathFor`, `ToolId`), and the pages Counting, VehicleGate, Stations, Attendance, People, Enrol, Intrusion, Users, Settings, SystemHealth (use `ToolId` values, i18n keys and the `*View.ts` files).
