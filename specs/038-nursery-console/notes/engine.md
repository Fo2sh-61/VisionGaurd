# Slice 1 — engine side (roles, sign-up, site settings, office endpoints)

> **Superseded 14 Dec (plan.md D4, tasks.md T031):** every `ask_shown` / `askShown` mention below is out. Ask is switched only from the developer app; the console reads `Licence.askOn`.

Scope of this note is the area "engine". Design facts used are quoted with line numbers from
`VisionGuard-Console.dc.html` (scratchpad copy). Nothing in the repo was edited.

## 1. DESIGN (what the engine must make true)

- Role words, design line 4745-4746: `role: Manager / مديرة`, `Teacher / معلمة`; `roleAdmin = Manager`,
  `roleIt = Teacher` (also `roleItShort`). Main.dc.html lines 82-83: Manager = "everything, including staff
  attendance, staff and authorised adults, System health and accounts"; Teacher = "Home, Rooms, Danger areas,
  Pickup log (today), Cameras; acknowledges alerts; no staff records, health or accounts".
- Teacher is read-only on Rooms and Danger areas. Strings (line 5378):
  `roOnlyRooms` "Only a manager can edit rooms." / "المديرة فقط تعدّل الغرف.";
  `roOnlyAreas` "Only a manager can edit danger areas." / "المديرة فقط تعدّل مناطق الخطر.";
  `roPickup` "Teachers see today only." / "ترى المعلمات اليوم فقط." (line 4533 `roTeacher` for Incidents).
- Design bounces a Teacher who navigates to `staffatt, staff, health, accounts, insights` back to Home (line 4729).
  Teacher's Ask refuses staff-attendance questions (`staffDenied`, lines 4031, 4302-4304).
- Teacher global search shows only Incidents and Pickup log (line 4694). Reports and Privacy log in Settings are
  Manager only (`showReports/showPrivacy: !teacher`, line 4707).
- Sign-up copy in the design (line 4750): `limitedAccess` "New accounts start as Teacher. A manager can change
  this." / "الحسابات الجديدة تبدأ بدور معلمة، ويمكن للمديرة تغيير ذلك." — this CONFLICTS with N1-FR-003 (open sign-up
  must not hand out Teacher accounts). Spec wins (owner decision): the sign-up tab goes, so this string is not shown.
  Line 4039/4088 (old `limitedAccess`, "Create account" tab strings) belong to the sign-up form that goes away.
- Ask on/off: design reads `askOn: this.props.ask !== 'off'` (line 6202) and wraps the Ask panel in
  `<sc-if value="{{ askOn }}">` (line 522). So "hidden" = nowhere on the Home page / nav. No string for the
  setting itself in the design; the console must word it (Manager setting).
- Nursery name: design greets/branches by profile; the site name is today's `name` setting (see 3c).

## 2. CURRENT CODE

### (a) Every place the role values `admin` / `it` live

Engine (all `engine/vg/`):
- `auth/store.py` : `ROLES = ("admin","it")` (l.38), `SELF_SIGNUP_ROLE = "it"` (l.49), SQLite table `app_user.role TEXT NOT NULL`
  (NO CHECK constraint, so a stored value can change without a schema migration), `User.is_admin`, `set_role()` (checks `role in ROLES`;
  `LastAdmin` guard keeps one enabled admin). `create_user(email,name,role,password)`.
- `auth/deps.py` : `ADMIN_PREFIXES`, `ADMIN_WRITE_PREFIXES`, `OPERATOR_WRITE_PREFIXES`, `OPERATOR_WRITE_PATTERNS`,
  `requires_admin(method, path)` — the single enforcement point (path based, middleware). Role is compared as the literal `"admin"` only; "it" is
  simply "not admin". PUBLIC_PATHS includes `/auth/register`.
- `auth/hidden.py:45` owner's in-memory session `role="admin"`. `auth/dev_signin.py` (imports ROLES; env `-DevSignIn admin|it`).
- `api/schemas.py` : `class Role(str, Enum): ADMIN="admin"; IT="it"` (l.90); used by `Account.role` (l.1659/1666), `User.role`, `UserRoleUpdate.role`.
- `api/app.py` : l.2842 register docstring; l.3258 camera `/detections`: face overlays (`None`,`attendance`,`track`) return empty to `role != "admin"`;
  l.3304 stations overlay labels blanked for non-admin; l.3550 `_station_view` blanks `assignee_name` for non-admin; l.3634 station detail `names=user.role=="admin"`;
  `_website_account` (l.2557+) maps a website token's role to a local account.
- `api/store.py` : `MockStore` fixture users (`Role.ADMIN`, `Role.IT`, l.1428-1430); `ask(role=…)` (l.2006-2015) and `ask_refresh(role)` (l.2191-2211):
  `role != "admin" and requires_admin("GET", query.reads)` -> "admins only" refusal (so a Teacher's Ask is already path-gated by the same table).
- `ask/menu.py` (reads role only through `requires_admin`).
- `api/developer.py` l.51-70 `ROLES` role table (15 rows, columns "admin"/"it"), `RoleRow{admin,it}`; l.442-452 lists users with role.
- `developer/accounts.py` : `ROLES = ("admin","it")`, `assign()` (cloud role) -> writes Supabase `app_metadata {vg_site, vg_role}`; message "The role must be admin or it."
- `remote/jwt_check.py` : `ROLES = ("admin","it")`; claims `vg_role`; `authorise()` returns "admin" for super token. `remote/report.py` (role in report).

Cloud / website (spec 035):
- `supabase/migrations/001_tables.sql:25` `role text not null check (role in ('admin','it'))` (table of site assignments); `002_functions.sql` returns `role`
  in the console/overview functions (l.207, 234, 251); `supabase/tests.sql`, `verify.sql`.
- `website/account/words.js` l.76-78, 155-157: `roleAdmin: 'Admin' / 'مدير'`, `roleIt: 'IT' / 'تقنية المعلومات'`, `roleOwner`; `website/account/console.js:88-90` maps
  `row.role === 'admin' ? roleAdmin : 'it' ? roleIt`; `account.js:59` reads `app.vg_role`.

Web console (`web/src`): `types.ts:7 Role = 'admin'|'it'`, `services/wire.ts:811`, `app/accountsView.ts` (ROLES, label key `v2.health.roleAdmin/roleIt`),
`app/navigation.ts` (items with `role:'admin'`: attendance, people, users), `components/Sidebar.tsx:73`, `TopBar.tsx:48,116` (`role.it`, `v2.shell.roleAdmin`),
`DevSignInBanner.tsx:27`, `LicenceBanner.tsx:35`, `LockedFeature.tsx:48`, `v2/AskPanel.tsx:82`, `v2/LiveStrip.tsx:49`, `cameras/BoardTile.tsx:58`, `cameras/CameraView.tsx:91`,
`AiAnalysis.tsx:17`, `AlertSettings.tsx:134`, `CameraSources.tsx:211,1306`, `pages/{Home:50,259, Attendance:61, Intrusion:51, SentLog:39, Settings:108, Stations:51, SystemHealth:29, Users:102-103, VehicleGate:85}.tsx`,
`app/useNavBadges.ts:42`, `devconsole/{Accounts.tsx,api.ts:71,types.ts:155,sections/DataAccounts.tsx:40}` (owner PC console; `'admin'|'it'`).
Phone app (`mobile/src`): same copies — `app/accountsView.ts`, `navigation.ts`, `AppShell.tsx:51,142` (People tab admin-only; ActivationSheet), `useNavBadges.ts`, `routes.tsx:197,211`
(`RequireRole role="admin"`), `DevSignInBanner`, `LicenceBanner`, `LockedFeature`, `CameraSources`, `AlertSettings`, `AiAnalysis`, `cameras/CamTile.tsx`. `mobile/src/services/api.ts` is byte-identical to web's.

Tests that name the roles: `tests/test_authorisation.py` (`it_client`/`admin_client` fixtures create users with role "it"/"admin"; `TestAdminOnlyEndpoints`,
`TestPublicListIsTight.test_only_the_four_agreed_paths_are_public` pins PUBLIC_PATHS incl. `/auth/register`), `test_registration.py` (`test_a_new_account_is_always_it`; whole file is about open sign-up),
`test_developer_access.py:105 test_the_role_table_matches_what_the_server_enforces` (holds `developer/ROLES` to `requires_admin`; asserts 15 rows),
`test_developer_accounts.py`, `test_dev_signin.py`, `test_language.py`, `test_licence_gating.py`, `test_remember_me.py`, `test_remote_*`, `test_shell_v2.py`, `test_people_*`, `test_plates_v2.py`,
`test_ask_*` (role param), `test_alerts_*`, `test_push.py`, `test_media_auth.py`, `test_camera_tiles/wall.py`, `test_enrolment.py`, `test_area_endpoints.py`, `test_delivery_history.py`, `test_settings_pacing.py`, `test_website_account_boot.py`.

### Enforcement today (what a Teacher = "it" can already reach)

`requires_admin(method, path)`:
- `ADMIN_PREFIXES` (every method admin-only): `/enrolment /sources /users /attendance /groups /people /track /tracking /remote`.
- `ADMIN_WRITE_PREFIXES` (read open, write admin): `/cameras /zones /stations /vehicles /settings /licence`.
- Narrow writes open to "it": `OPERATOR_WRITE_PREFIXES = ("/vehicles/alerts",)`, patterns: `POST/DELETE /cameras/{id}/recording`, `POST /vehicles/visits/{id}/gone`, `POST /stations/{id}/acknowledge`.
- Not covered by any prefix (so open to a Teacher today): `GET /audit` (privacy log, actor names), `GET /system/health`, `GET /system/capabilities`, `GET /count`, `GET /path/*` and `POST /path/*`
  (tracking sweeps; spec 2 deferred), `POST /ask*`, `GET /weapons/*` and `POST /weapons/{id}/review`, `GET/POST /attention*` (acknowledge: wanted), `GET /breaches*`, `GET /intrusion/cameras`,
  `GET /settings/school`, `GET /settings/alerts` (recipients with emails/phones), `GET /settings/alerts/deliveries` (what was sent), `GET /licence`, `GET /push/*`, `GET /site`, `POST /auth/language`.

### (b) Self sign-up `/auth/register`

- `api/app.py` ~l.2833 `register()`: in `PUBLIC_PATHS` (middleware lets anonymous through). 503 if no user store; on a remote (relay) request -> audits `signup.refused` and 403 "Sign up on the site network.";
  `_SignupThrottle` (module state `_signups`, 429); validates name/email; `store.create_user(..., role=SELF_SIGNUP_ROLE ("it"), password)`; returns `_issue_session` (cookie + token). 409 on `EmailTaken` (reveals which addresses exist).
- Clients: `web/src/pages/Login.tsx:78` and `mobile/src/pages/Login.tsx:91` call `register()` (`services/api.ts:1738`, same copy in both) — a "Create account" tab with the old `limitedAccess` copy.
- Website sign-up is separate (Supabase; spec 035) and only assigns an account to a site by owner action; local accounts it creates come from `_website_account` using the owner's assigned role.
- `GET /users`, `PATCH /users/{id}` (role) are the only account endpoints; I found NO `POST /users` — a Manager has no way to create an account in the engine today (`create_user` is called only by register, `_website_account`, and the developer console's one-time-password path).

### (c) Site-wide settings storage

- `engine/vg/settings_store.py`: SQLite table `site_setting(key PK, value TEXT, updated_at, updated_by)` in the engine's own database file; class `SiteSettingsStore` (`get_all`, `save(values, actor)`, private rows via
  `PRIVATE_KEYS = ("website_link","supabase_jwks","website_accounts")` with `get_private/put_private/delete_private`). Only keys in `KEYS` come back from `get_all()`:
  `name, hours_from, hours_to, late_cutoff, term_from, term_to, working_days, timezone, clip_retention_days, quiet_on, quiet_from, quiet_to, repeat_minutes`.
  `engine.yaml` is the seed; a saved row overlays it; `checked_changes()` validates (name cannot be blank).
- Wire: `S.SiteSettingsUpdate` (PATCH body, `exclude_unset`, all optional), `S.SchoolProfile` (GET), `PATCH /settings/site` (`/settings` write prefix => admin only; audited by `LiveStore.save_site_settings` BEFORE the write via `self._log`).
  `GET /settings/school` is open to every signed-in user. `LiveStore._site_name()` feeds `GET /site` (`S.SiteInfo.name`) and `school_profile()`; `MockStore.save_site_settings` at store.py:1483 mirrors it.
- So the nursery name already exists (`name`). Nothing exists for "Ask shown/hidden".
- Ask runtime: `POST /ask`, `/ask/chats*`, `/ask/refresh`, `/ask/usage`, `/ask/clips*` in app.py; config `AskConfig` in `config.py`. The browser asks `GET /system/capabilities` for what is available.

### (d) Endpoints that serve ONLY the deleted office pages, and phone-app use

Office pages being deleted from the CONSOLE (web): Population (`/counting` -> `GET /count`), Car plates (`/vehicles*` — 24 routes), Work stations (`/stations*` — 7 routes), office Attendance
(`/attendance*` — 3 routes), Zones-under-office-name (`/zones` is KEPT: it is the Danger areas source).
Phone app (`mobile/src/app/routes.tsx`) still has pages and routes for ALL of them: `attendance` (admin), `counting`, `vehicles` (FeatureGate), `stations` (FeatureGate), `people` (admin), `intrusion`, `weapons`,
plus tracking/lost items. Its `services/api.ts` is the same file as web's, so every function below is still exported and used by a mobile page:
- `/count` -> `getCount` -> mobile `pages/Counting.tsx`.
- `/vehicles/*` -> getVehicleSummary/Passes/Visits/Inside/Gates/Traffic/Reader/Cameras/Alerts/Register, dismissVehicleAlert, markVehicleGone, importVehicles, exportVehiclePasses, removeVehicle -> mobile `pages/VehicleGate.tsx`.
- `/stations*` -> getStations/getStation/updateStation/removeStation/openStation, getAbsentStationCount -> mobile `pages/Stations.tsx`.
- `/attendance*`, `/groups*`, `/people*` -> mobile `Attendance.tsx`, `People.tsx` (the staff register in the nursery still uses `/attendance` and `/people`, so these stay regardless).
RESULT: **No engine endpoint becomes unused by every client in slice 1. Delete none.** `/count`, `/vehicles/*`, `/stations/*` are web-orphaned after the console change but live for mobile. Only the web side
(pages, nav, `useNavBadges`, `Home` cards, `i18n/v2`, `FeatureGate`s) drops them. Also still shared with nursery slice 1: `/zones`, `/breaches`, `/intrusion/cameras`, `/attention`, `/attendance*` (staff register), `/people` (staff).

## 3. GAP / proposal (smallest mechanism)

### (a) Teacher = IT with the design's limits

1. **Keep the stored value `"it"`; rename only the label.** Reasons: the value is in the Supabase `check (role in ('admin','it'))`, in every issued JWT claim (`vg_role`), in `developer/accounts.ROLES`, `jwt_check.ROLES`,
   the `Role` enum on the wire, `web/types.ts`, `mobile/types.ts`, the developer console, website words and the 15-row developer role table. Renaming the value needs: a Supabase migration (drop/recreate the check + `update assignments`),
   rewriting every user's `app_metadata.vg_role`, accepting both strings in `jwt_check` for a transition, SQLite `UPDATE app_user SET role='teacher' WHERE role='it'` on every box already installed (the Jetson), and web+mobile+website
   releases in lockstep — apps update themselves, boxes do not (STATUS: engine by SSH), so a mismatch locks people out. No benefit to the user. => Migration: **none**. Wire stays `"admin" | "it"`.
   UI labels: `v2.shell.roleAdmin`/`role.it`/`v2.health.roleAdmin`/`roleIt`, `DevSignInBanner`, devconsole `DataAccounts` ('Admin'/'IT'), website `words.js` roleAdmin/roleIt: Manager/مديرة, Teacher/معلمة.
2. **Teacher limits are enforced by path in `auth/deps.py` (LF file), nothing else changes in how it works.** Today's table already blocks: enrolment, sources, users, attendance, groups, people, track(ing), remote, and all writes under
   cameras/zones/stations/vehicles/settings/licence. To meet "no staff records, health, settings except appearance/language, accounts", ADD to `ADMIN_PREFIXES`:
   - `/system/health` (Health page; NOT `/system/capabilities`, which every page needs),
   - `/audit` (privacy log; actor names),
   - `/settings/alerts` (recipients' emails/phones, rules, what was sent) — reads included. Keep `GET /settings/school` open (name/hours) unless Settings page hides it; it only holds hours/name/term.
   - `/count` (population, a count across rooms without de-dup; no Teacher page uses it) — optional; harmless to include.
   - `/path` and `/weapons`: tracking and weapon review are not in the nursery slice-1 nav. Recommend adding `/path` (it can lead to a named person's trail) to ADMIN_PREFIXES; leave `/weapons` as it is unless the nursery drops that feature (decision for the owner; `rule 10` says weapon detections wait for a human, a Teacher reviewing is fine).
   `/attention` and `/attention/{id}/ack` stay open (acknowledge alerts = wanted). Danger-area writes (`PATCH /zones/{id}` = pause with a reason, draw, delete) stay admin-only via `/zones` in `ADMIN_WRITE_PREFIXES`;
   that matches `roOnlyAreas` "Only a manager can edit danger areas". If the owner wants Teachers to pause an area, add one narrow `OPERATOR_WRITE_PATTERNS` regex (anchored) — not decided by the design, ask.
   Language is `POST /auth/language` (self only, not in any prefix) = the allowed "appearance and language"; appearance is browser-side. No engine change needed for that.
   - Update `engine/vg/api/developer.py ROLES` (the owner-visible table; test pins each row's sample request) so Admin/IT columns still match `requires_admin` after the new prefixes; add rows or reword (e.g. "Settings and alert recipients", "Privacy log", "System health"); the test asserts `len(rows) == 15` — change both together.
   - Tests to add/adjust in `tests/test_authorisation.py`: add parametrised refusals for `GET /system/health`, `/audit`, `/settings/alerts`, `/settings/alerts/deliveries` with `it_client`; the existing `test_it_support_can_still_read` lists `/system/health` — REMOVE it from that list (it will now 403) or the suite fails.
     Check `test_settings_pacing.py`, `test_alerts_api.py`, `test_delivery_history.py`, `test_shell_v2.py`, `test_licence_gating.py` for `it` GETs on the now-admin paths.
3. **Names for a Teacher**: the existing blanking (face overlays empty, station assignee) uses `role != "admin"`; that already gives Teachers the "no staff records" behaviour for camera overlays. Leave it. Nursery attendance reads `/attendance` (admin prefix) => Teacher 403 as the design needs.
4. `GET /users` shows roles; role dropdown values stay `admin|it`; web labels change only.

### (b) Stop self sign-up

Smallest: delete `"/auth/register"` from `PUBLIC_PATHS` in `auth/deps.py` (the comment there says "Closing it again is one line"). Then an anonymous POST gets 401 from middleware. Better for honesty: keep the route but make the handler answer
a plain 403/410 sentence ("Accounts are made by a manager.") — but anonymous requests never reach it once it is not public, and a signed-in caller is not who it is for. Decide: remove from `PUBLIC_PATHS`, delete the `register`
handler, `_SignupThrottle`, `_signups`, `SELF_SIGNUP_ROLE` import and `S.RegisterRequest` (all CRLF files: `api/app.py`, `api/schemas.py`), delete `tests/test_registration.py`, change `test_only_the_four_agreed_paths_are_public` to three paths
(`/healthz /auth/login /auth/website`) and its docstring. Console: remove the sign-up tab and `register()` in web AND mobile `Login.tsx` (mobile shares the engine; leaving the form would show a dead button — rule 4).
**Manager creating accounts has no endpoint today** (only `PATCH /users/{id}` for role, `GET /users`). N1-FR-003 says "Only a Manager creates accounts": needs a new `POST /users` (admin by `/users` prefix, audited with `self._log` first,
role from body in {admin, it}, 12-char password floor via `create_user`, `EmailTaken` -> 409). One endpoint + one small form on Accounts. If that is too large for slice 1, the honest minimum is: accounts are made from the website (spec 035,
`_website_account`) and the Accounts page says so plainly. Confirm with the owner which one.

### (c) Settings for "ask shown/hidden" and nursery name

- Name: already `name` (KEYS) via `PATCH /settings/site`; reuse. Nursery profile card (Settings) writes it.
- Ask: add one key `ask_shown` ("1"/"0", default shown) to `KEYS`, to `S.SiteSettingsUpdate` (`ask_shown: bool | None`), to `checked_changes` (normalise like `quiet_on`) and to `S.SchoolProfile` (`ask_shown: bool = True`) so every signed-in
  user can read it from `GET /settings/school` (Teacher too; the console hides the panel). Admin-only write by existing `/settings` prefix; audit by existing `save_site_settings`. No new table, no migration (table is key/value). Needs `MockStore`
  parity (`store.py:1483`).
- "It appears nowhere" should also hold at the engine: when `ask_shown` is false, `POST /ask*` answers a payload/503-style plain refusal ("Ask is switched off by a manager"), not a 5xx crash; reuse `SubsystemUnavailable` (-> 503 with reason) at the top of the ask endpoints,
  or a single check in the Ask store entry. (Rule 7 is about System Health only.) Also `/system/capabilities` could list Ask as unavailable with that reason so the console's existing capability check hides it without new UI logic.
- Touch list (CRLF!): `engine/vg/settings_store.py` is LF; `api/schemas.py`, `api/live.py` (`school_profile`, `save_site_settings`), `api/store.py` (MockStore), `api/app.py` are CRLF.

### (d) Office endpoints

Do not delete `/count`, `/vehicles/*`, `/stations/*`, `/attendance*`, `/groups*`, `/people*` in slice 1. Only the web console drops the pages. Engine tests (`test_vehicles_*`, `test_stations*`, `test_counts_window.py`, `test_plates_v2.py`) must remain green and unchanged.
Remaining engine/web coupling to the deleted pages: `LiveStore` licence features `vehicles`, `stations` (FeatureGate in mobile still needs them); `useNavBadges.ts` (web+mobile copies) queries stations/vehicles badge counts — web version must stop (it would call endpoints for
a nav item that no longer exists).

## 4. HONESTY

- If `POST /users` is not built in slice 1, the Accounts page must say plainly that accounts are created from the website; never show a dead "Add account" button, and never keep the sign-up tab.
- Teacher's links to Staff attendance / Health / Accounts / Insights must not show (design bounces them to Home); the engine returns 403 and the console must show a plain "only a manager can open this" notice, not a blank page, if someone types the URL.
- `GET /system/health` for a Teacher: 403 now; the Home Quality-of-service strip for a Teacher must not call it (use `/system/capabilities` instead) or it shows an error.
- "Ask hidden" is a Manager setting, saved in the box (database), not in the browser; the Teacher's console reads it from `GET /settings/school`.
- `LoadError` for 403 must read as "not allowed for this account", not as a broken engine (rule 8).
- WhatsApp/parent messages: no engine support exists; do not add endpoint. Settings recipients list the channels in-app/email/push only that the engine really has (`settings/alerts`, `push/*`).

## 5. TRAPS

- Do NOT change the stored role string without the Supabase check constraint, JWT claims, `jwt_check.ROLES`, `developer/accounts.ROLES`, `Role` enum, website `words.js` and the box's existing `app_user` rows (the Jetson at b322f8e). The safe path is label-only.
- `test_the_role_table_matches_what_the_server_enforces` (`test_developer_access.py`) iterates `developer/api.ROLES` and calls `requires_admin(method, path)`; adding prefixes silently breaks a row whose sample path moved under it.
- `test_it_support_can_still_read` lists `/system/health`; `test_only_the_four_agreed_paths_are_public` pins `/auth/register`; `test_registration.py` tests the whole open sign-up; `test_dev_signin.py` / dev banner mention "IT".
- `/zones` is both the old office zone page AND the Danger areas source — never delete or re-gate it. `/attendance` (admin prefix) is the staff register for nursery — keep; the old office "Attendance" page goes but the endpoint is reused by Staff attendance.
- The phone app (`mobile/`) is a separate build with a byte-identical `services/api.ts`; any change to a shared API function name or to `register()` must be applied (or deliberately tolerated) in both. `mobile/src/pages/Login.tsx` also needs the sign-up tab removed.
- Ask for a Teacher: `ask()` uses `requires_admin("GET", query.reads)` so adding `/audit`, `/settings/alerts`, `/system/health` to `ADMIN_PREFIXES` automatically makes those Ask queries refuse for a Teacher ("adminsOnly"). Good, but the Ask menu tests (`test_ask_*`) may assert which queries are available to "it" — run them.
- CRLF: `api/app.py`, `api/live.py`, `api/schemas.py`, `api/store.py` are CRLF; `auth/deps.py`, `auth/store.py`, `settings_store.py`, `developer/*`, `remote/*`, tests are LF. Edit by bytes or check `git diff --stat` (AGENTS.md trap).
- Website-created local accounts (`_website_account`) take their role from the owner's assignment; a locally made `it` account is never overridden. Renaming labels changes nothing there.
- Remote (Cloudflare tunnel) requests: `/auth/register` already refuses through the relay; removing sign-up also removes that special case — keep its test only if the route survives.
- `GET /count` has no de-duplication and is "population"; if the Home cards are rebuilt, do not reuse it as a nursery count (rule 5).
