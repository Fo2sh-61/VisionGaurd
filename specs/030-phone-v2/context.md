# Implementation context: phone v2 (slice 1)

**Written by `/speckit-plan` on 16 Nov 2026, base commit `6fd60dd` on `console-v2-jetson`.**

Read before any source file; open anchors only. The code wins over this note. Design: serve with
launch config `phone-design` (port 8094); markup for slice 1 is lines ~267–656 of
`VisionGuard-Phone.dc.html`, copy tables T/T3/T2 from ~2815, `renderVals()` from ~3462.

## 1. Anchors

| File | Anchor | Shape today | The edit |
|---|---|---|---|
| `mobile/src/main.tsx` | `createRoot(...)` | Theme > Auth > Language > Site > Camera > Capability > BrowserRouter > AppRoutes | add `LicenceProvider` (inside Auth/Site) and `ToastProvider` as web does |
| `mobile/src/app/AppShell.tsx` (LF) | `Frame()` | `root ? <TopBar/> : <ScreenHeader title parent action/>`, `main.app__content > .screen > Outlet`, `nav.tabbar` grid of TABS (People admin-only) | banner after header; no tabbar when `/ask`; Ask header variant |
| `mobile/src/app/tabs.ts` | `SCREENS`, `PHONE_TOOL_PATHS`, `toolEntries` | SCREENS prefix/tab/title/parent; tool paths attendance, counting, vehicles, intrusion | `/ask` (tab home, parent `/`), `/plan` (more), `/stations` in tool paths |
| `mobile/src/app/routes.tsx` (CRLF?) | `AppRoutes` | RequireRole/RequireSignIn copied from web; stations is a placeholder page; weapons/lost/track still routed (as on the console) | `ask`, `plan` (admin), `FeatureGate` on vehicles + stations |
| `mobile/src/components/TopBar.tsx` | `TopBar()` | Logo 34, name, status line (plain div, colour by site/error), bell (`useAlertFeed(false)` marker/rings), initials → /more | chip after name; status line → button to `/system`; orb button before bell (`runs('ask')`? see trap) |
| `mobile/src/components/ScreenHeader.tsx` | 41 lines | back arrow, title, action slot; Back falls back to `parent` | props for orb + plan badge + New chat |
| `mobile/src/pages/Home.tsx` (229) | `Home()` | greeting + todayLabel, Ask form (services/ask), attention (useAttention + useAlertFeed line), `useTodayFigures` statgrid, one live `CameraFrame` | rewrite: greeting/lead keys from web Home, strip, Ask card, tiles (homeSummary), attention (web `Attention` logic) |
| `mobile/src/pages/Tools.tsx` (94) | `Tools()` | `toolEntries(role)`, `CAPABILITY_KEY` → `li` rows with amber not-live line | design rows + badge (`useNavBadges`), Pro/Paused (`useLicence().status(entry.feature)`) |
| `mobile/src/pages/More.tsx` (128) | `More()` | avatar card (role · site), system/settings/users rows, Toggle dark, `seg` language, ghost sign out | design layout; email; chip; Plan row; help + learn (web `TopBar` `SITE`/`LEARN`); serial line |
| `mobile/src/pages/Alerts.tsx` (144) | — | status card, New/Seen groups, `getDeliveries` log | cards in design look; drop the delivery log |
| `mobile/src/pages/Login.tsx` | language chips (~117-140) | pre-account picker | remove |
| `web/src/components/LicenceBanner.tsx` | `notes: Note[]` build (~52-110) | pure if-chain over `licence`, `justActivated` | move to `app/licenceWords.ts::licenceNotes(...)` |
| `web/src/components/v2/LockedFeature.tsx` | `SALES_*`, `FEATURES`, `RequestKey` link building | constants + mailto/wa strings | move to `licenceWords.ts::requestKeyLinks`, `LOCKED_FEATURES`, `SALES` |
| `web/src/components/v2/ActivationDialog.tsx` | `refusal()`, ok title | switch on outcome | move to `licenceWords.ts::activationRefusal/activationOk` |
| `web/src/pages/Plan.tsx` | `statusText`, `statusTone`, `featureName/featureStatus` | IIFE over licence.state/daysLeft | move to `licenceWords.ts::planStatus` |
| `web/src/components/v2/AskPanel.tsx` (CRLF) | `wordAnswer`, `Worded`, `TONE`, `ROWS_SHOWN`, `BRIEF_QUESTION`, `briefKey`, `pageName`, `PLATE_STARTERS`, `LOW_SHARE`, `useClip`, CLIP_* | lines 47-205, 596-640 | move to `app/askWords.ts`; add `upsellWorded`, `unreachableWorded`, `starters()` |
| `web/src/components/TopBar.tsx` | `SITE`, `LEARN` (12-30), `site + '/ar'` | menu links | move list to `licenceWords.ts`? no — to `app/siteLinks.ts` (shared) |
| `tools/check_parity.py` | `PARITY_FILES` | 41 entries, plates.ts known diff | add every new shared file |

## 2. Copy, don't invent
- Home cards and attention → web `pages/Home.tsx` (`AttendanceCard`, `PopulationCard`, `PlatesCard`, `Attention`, `greetingKey`, `leadKey`, `stripOrder`, `Sparkline`).
- Strip tile reading → `board.ts::readOf`, `pictureKind`, `ageText`, `tileFeature`, `featureLabelKey`; data from `useCameraBoard()`.
- Ask chat → web `AskPanel` (hero, brief, starters, `Message`, `RowClip`, `FullVideo`, `Pieces`, meter, out card); orb classes `vg-orb vg-orb-live/-lg/-busy` + `vg-grad`, `vg-shimmer` from `web/src/styles/v2/ask.css`.
- Plan → web `Plan.tsx`; banner → web `LicenceBanner`; gate → web `FeatureGate`; key → web `ActivationDialog` state (closeRef pattern).
- Sheet → `mobile/src/components/Sheet.tsx`.

## 3. Traps
- **Parity**: every shared file byte-identical in both apps; CRLF/LF must match too. `i18n/v2/index.ts` is shared — a new `phone.ts` module goes in both apps in one change.
- **Line endings**: check bytes before scripted edits (`b"\r\n" in path.read_bytes()`); AskPanel, api.ts, wire.ts, en.ts, keys.ts, routes.tsx(web) are CRLF.
- **Unknown is not Free**: `licence === null` draws no chip, banner or tag; `status()` unknown counts as included.
- **Ask in plan**: Ask is not a camera feature; `licence.features` has none for it (engine `FREE_FEATURES` = attendance, counting, intrusion; the rest Pro). Ask is always on; the orb and Home card always show; plan badge and meter come from `/ask/usage` (`plan: limited|unlimited`). An ended Pro is Free for Ask. No paused-Ask card.
- **Small talk**: never charged and never mentioned — no wording about it anywhere.
- **IT**: no Plan route, no plan row, chip not tappable, no Pro rows, no "Get unlimited"/request buttons.
- `useAlertFeed` is shared; the console's `Attention` filters acknowledged ids locally (`gone`) and toasts `home.acknowledged`.
- The phone scrolls `.app__content`, not the window: the strip's horizontal scroll must not trap vertical swipes.
- `-DevSignIn` banner (DEV-SIGNIN marker) stays first in the shell.
- Dev deep links hit the proxy: load `/` and click through (memory note).
- Hidden browser pane gives stale frames: keep the pane visible for screenshots.

## 4. Baseline
- `python -m pytest engine` on `6fd60dd`: **2,731 passed, 6 skipped, 2 failed, 37 errors** (389 s).
- Known: `test_ask_usage` broken-db, `test_zones_areas` standing-down, 37 Windows teardown errors in `test_stations_endpoints`.
- Parity: 1 known difference (`i18n/v2/plates.ts`).

## 5. Still unknown
- Nothing blocking for slice 1. Slices 2–4 add their own unknowns when planned.

## 6. Learned in slice 1 (for slices 2-4)
- The phone's dev proxy (`mobile/vite.config.ts`) must list every engine path the console's does; `/licence` and `/stations` were missing, so the licence came back as the HTML page and no chip drew. Keep the two `API_PATHS` lists identical.
- `font: 600 13px/1.2 inherit` is invalid CSS (a family keyword cannot follow in the shorthand) and the browser drops the whole line. Use `font-family: inherit` plus separate size/weight.
- Python `read_text` turns CRLF into LF: `web/src/components/v2/AskPanel.tsx` is CRLF in git. Check `git ls-files --eol` (`i/crlf w/lf` = broken) after scripted edits.
- `.screen` now has 12 px top padding and `.topbar` logical padding (v2.css) - every phone page, rebuilt or not.
- Shared helpers to reuse: `licenceWords.ts` (notes, plan status, key outcomes, request links, LOCKED_FEATURES), `askWords.ts`, `siteLinks.ts`, `board.ts` (`readOf`, `pictureKind`, `ageText`, `cameraOf`, `tileFeature`), `useCameraBoard`, `homeSummary.ts`, `useNavBadges`, `ToastContext` (phone `Toast` in `ui.tsx`).
- Phone classes in `styles/v2.css`: `.ph1 .plead .pcard .prow(*) .pgroup .ptag .palert .lic-btn .plan__* .lk* .keysheet* .pask__*`. Landscape block at the end: `@media (orientation: landscape) and (max-height: 540px)`.
- Tool order on the phone is `PHONE_TOOL_PATHS` (design order), not `NAV`'s (console order puts Car plates before Restricted zones).
