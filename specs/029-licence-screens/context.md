# Implementation context: plan, licence and account screens

**Written by `/speckit-plan` on 16 Nov 2026, on top of the uncommitted spec 028 work (base commit `073a81e`).**

Read before any source file; open anchors only. The code wins over this note. Design values (sizes,
colours, EN/AR wording) are in [design-values.md](design-values.md).

## 1. Anchors

| File | Anchor | Shape today | The edit |
|---|---|---|---|
| `web/src/main.tsx` | `Root()` | Theme > Auth > Language > Site > Camera > Capability > AppRoutes; providers run on /login too | wrap AppRoutes in `LicenceProvider`; skip fetch while `useAuth().account` is null |
| `web/src/app/SiteContext.tsx` | `SiteProvider` | context, data/loading/error/tick, cancelled flag, 30 s tick, `useSite()` throws outside | copy into `LicenceContext.tsx` + `set()`, `status()` |
| `web/src/app/AppShell.tsx` (LF) | `shell__main` | `<DevSignInBanner/>`, `<TopBar/>`, `.shell__row` | `<LicenceBanner/>` after TopBar; Ctrl+, listener |
| `web/src/components/DevSignInBanner.tsx` | whole | role=status, returns null when not applicable | copy shape for `LicenceBanner` (class, not inline) |
| `web/src/components/Sidebar.tsx` | brand (42-50), nav loop (52-77), `.sidebar__status` (79-89) | brand inline-styled; heading only for 'system'; status card is a `<div>` from `useAlertFeed(false)` (calm only when feed ready and empty) | chip; `.sidebar--pro`; split main items by `status()`: admin-only folded "Pro features", everyone "Paused · licence ended"; status → `<button>` paused > attention > calm |
| `web/src/app/navigation.ts` (LF, **parity**) | `NAV`, `NavEntry` | main: attendance, people, counting, vehicles, intrusion, stations, cameras; system: system, settings; no `users` | add `feature?` on vehicles/stations; add `users` (system, admin) — check mobile consumers first, mirror byte-for-byte |
| `web/src/components/TopBar.tsx` | `UserMenu()` (15-116) | head name+email; Health, Settings, Accounts, language flip, theme toggle, Sign out; closes on route/Escape/outside pointerdown | rebuild per design (submenus inside root ref); avatar ring when Pro |
| `web/src/app/routes.tsx` (CRLF) | `RequireRole`, routes 88-124 | vehicles (100), stations (96), settings (109), users admin | `FeatureGate` on vehicles/stations; `plan` (admin); `settings/sent` |
| `web/src/pages/Home.tsx` (CRLF) | `hm__cards` (58-66) | Attendance (admin), Population, Plates always | hide `PlatesCard` unless vehicles included/unknown |
| `web/src/components/v2/AskPanel.tsx` (CRLF) | head (~226-241), `starters` (~210-218), `panel` (~224-405, portal ~410) | `.ask` width 392 fixed; plan chip from `usage.plan` | rail state (localStorage try/catch); fold button; drop plates starters when not included |
| `web/src/i18n/v2/home.ts` (LF) | askPremium/askLimited/askNote*/askUpsell | Premium/Limited wording, en + ar | values → Pro/Free; keys unchanged |
| `web/src/components/AlertSettings.tsx` (CRLF) | `log = useAsync(() => getDeliveries(20), …, 10_000)` (~137), card 437-489 | 20 rows, Refresh, rows show courier words (`settings.alerts.courierSaid`) | latest 5 of N + link; admin row trash; extract `DeliveryRowView` |
| `web/src/app/ToastContext.tsx` / `ui.tsx` `Toast` | `show(text, tone)`, 2400 ms, one slot | text only | optional `{action, onAction, ms}` |
| `web/src/components/CameraSources.tsx` (CRLF) | `FEATURES` (141-157), `FeaturePicker` (1184-1240) | checkboxes counting, attendance, vehicles, intrusion, stations | Pro tag + disabled when not_in_plan; Paused tag; source row over-limit note (thread `overLimit` through `toSource`) |
| `web/src/services/api.ts` (CRLF, **parity**) | `getAskUsage` block (~1685), `getDeliveries` (1615) | one-liners over `get/post` | `getLicence`, `activateLicence(key)` (body `{key}`), log calls with filters, delete/clear/restore |
| `engine/vg/alerts/store.py` (CRLF) | SCHEMA (64-81), `recent` (~490), `counts_since` (497), `delete_older_than`, `_drop_removed_channels` (222) | no deleted_at; recent = LIMIT only | `deleted_at` + ALTER; `page`, `totals`, `hide`, `restore`; purge hidden rows |
| `engine/vg/api/live.py` | `deliveries` (~4242), `remove_recipient` (audit model ~4212), `_wire_delivery` | clamps 1..200, `available=False` on failure | filters/offset/totals; audited delete/clear/restore |
| `engine/vg/api/app.py` | `alert_deliveries` (~4552), `_alerts_call` | GET only | params + 3 POST routes |
| `engine/vg/api/schemas.py` | `DeliveryRow`, `DeliveryLog` (~1762) | no recipient_id, no totals | add fields (optional, defaults) + request/answer types |

## 2. Copy, don't invent
- Provider + poll → `SiteContext.tsx`; banner → `DevSignInBanner.tsx`; route gate → `RequireRole`.
- Menu open/close → `UserMenu` effects; starters filter → AskPanel `isAdmin` line.
- Audit-first write → `live.py::remove_recipient`; GROUP BY counts → `alerts/store.py::counts_since`; ALTER → `_drop_removed_channels`.
- New wording module → `i18n/v2/health.ts`, registered in `v2/index.ts`.

## 3. Traps
- **Parity**: `api.ts`, `wire.ts`, `navigation.ts`, `tokens.css`, `i18n/*` (incl. new v2 module) must be byte-identical in `mobile/src`; run `python tools/check_parity.py`.
- **Line endings**: CRLF = routes.tsx, Home.tsx, AskPanel.tsx, AlertSettings.tsx, CameraSources.tsx, api.ts, wire.ts, en.ts, keys.ts, ask.css, alerts/store.py, api/*.py; LF = Sidebar, TopBar, AppShell, navigation.ts, Stations, Cameras, SystemHealth, askChat.ts, board.ts, v2/home.ts, v2/cameras.ts. Check bytes before scripted edits.
- **Ledger**: never hard-delete delivery rows from the API; `has_rows` prevents re-sends.
- `test_alerts_api.py:358` pins LiveStore overriding every listed method — add the new ones. `test_api.py:314` lists required routes. `test_authorisation.py:410` pins GET open — add the POSTs as admin-only.
- Audit detail and responses carry no courier words or addresses (`test_alerts_api.py:340` secret scan).
- `licence === null` must never draw "Free"; unknown status acts as included.
- `v2.stations.overLimit` is the absent-tile note, unrelated to the licence's `v2.cameras.overLimit`.
- `http.ts` `del()` takes no body → use POST `/delete`, `/clear`, `/restore`.
- Toast lasts 2.4 s, one slot; Undo needs the action variant.
- Sidebar is sticky 100vh: two new groups can push the status card off a short window — check at 768 px.
- Uncommitted spec 028 edits sit in api/*.py, wire.ts, en.ts, keys.ts, ar.draft.ts, v2/cameras.ts, board.ts — build on them.

## 4. Baseline
- `python -m pytest engine` after spec 028: **2,684 passed** (2,682 in the last full run plus the two fixed since), 2 failed and 37 errors that predate it (`test_ask_usage` broken-db, `test_zones_areas` standing-down, `test_stations_endpoints` Windows teardown).
- New tests: `engine/tests/test_delivery_history.py`.

## 5. Still unknown
- Whether `mobile/` would start listing Accounts if `users` joins shared `NAV` (check mobile consumers of `navSectionsFor`).
- Which vision-guard.org Learn-more pages exist (check each URL before linking).
- `.shell__main` flex direction (app.css) for the banner stacking.
