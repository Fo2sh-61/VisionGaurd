# Plan: Search everything (Ctrl K)

Branch 038-nursery-console. Design: `N-Search.dc.html` (9 screens, English + Arabic). Source note: the search-everything handover.

## Goal

Today Ctrl K finds rooms, staff, children, adults, incidents and a few pages. Make it find cameras, settings, actions, reports and days as well. Show typed rows (icon, title, small subtitle, value chip) and a preview panel on the right. Enter does the main thing; Ctrl+Enter does the second thing, if there is one. Everything runs in the browser from data the console already loads. No new engine endpoint. Teachers only see what they can open.

## Decisions

**S-D1 Index in the browser.** Extend `app/searchView.ts` (pure functions). `SearchResult` becomes a union with a `kind`: camera, room, staff, child, adult, incident, report, day, setting, action, page. Each result carries what its row and preview need (title, subtitle, optional value chip, primary and optional second target). Scoring and caps follow the design: first word 3, any word 2, contains 1, subtitle/synonym 0.5; ties by kind order; 2 letters minimum; Arabic normalised (diacritics, tatweel, alef forms, leading "ال"). Group order and caps as in the design.

**S-D2 One settings table.** New `app/settingsIndex.ts` is the single source: key, label key, section, anchor id, admin flag, synonyms, `value(profile, theme, language)`. Settings.tsx, AlertSettings, the recording card and the report rows take their anchor `id="setting-<key>"` from it. Sections are results too. Alert-after is per danger area, so it is not a settings row; it opens `/intrusion`. Teacher: only Dark mode, Language and the Appearance section.

**S-D3 Deep link `?focus=<key>`.** Choosing a setting navigates to `/settings?focus=<key>`. Settings waits for the profile to load (as `#reports` does now), scrolls the row about 230 px below the top, and highlights it (accent ring plus soft halo) for about 2 s, then drops it. No motion when the user prefers reduced motion. Reuse the `useLinkedItem` pattern but do NOT change that shared file; the pulse is new CSS in `search.css`. Unknown key: open Settings, highlight nothing.

**S-D4 Cameras.** Read from `useCameras()` (no new call). Row shows a small snapshot, a live or offline dot and the place. The preview shows a **static snapshot only** (`snapshotUrl`, refreshed by cache-buster like CameraFrame, never the live recognition boxes), so no name can appear. Offline shows "No picture. Camera not responding." Facts: location, last picture (offline) or people in view, face recognition on/off, only if the field exists. Other cameras in the same place: up to 3.

**S-D5 Actions.** Add camera (`/settings?tab=cameras`), Add child (`/people/enrol`), Draw a room (`/rooms?new=1`, a small param Rooms reads once), Start roll call (opens the existing confirm dialog through a `requestStart` on the roll-call context; it never starts by itself). Add camera, Add child and Draw a room are Manager only; Start roll call is for both. Each preview shows three steps and one real fact (cameras total/offline, children on file, rooms set up, last roll call or "None today").

**S-D6 Reports and days.** Typing today, yesterday, a weekday, "17 dec" or "weekly report" (English and Arabic) gives: a day result that opens that day's incidents, and for the Manager the daily report (`dailyLink(date)`) or weekly report (`weeklyLink(from)`). Reports are Manager only; a Teacher gets only today's incidents and today's pickups. Dates are built from `useSite().site.today`, working days only. Report list from `getReportList` (a 403 is already handled as "left out"). Incidents page has no day filter today: add `?from=&to=` reading to Incidents.tsx, or the day result opens `/incidents` without a range and says so. Decide at step 4 after reading Incidents.tsx.

**S-D7 Overlay layout.** `SearchOverlay` becomes two panes: list (max 660 px) and a 360 px preview, shown only when there is a result. Preview follows the active row (keyboard or mouse). Empty query shows Recent (kept in local storage, ids only, per role), Suggested and Actions; no Recent means no group. Footer hints: move, open, close. Ctrl or Cmd+Enter runs the second action only when one exists. Search stays off during a roll call (already so). Logical CSS properties only, so Arabic mirrors.

**S-D8 Teacher filtering.** Items are built per role and admin-only items are never created (not greyed). Pages come from `navFor(role)` plus Home, so Teacher gets Danger areas (the design mock hides it; the real nav shows it, so the real nav wins). Unlisted pages (weapons, lost items, track) are never searchable. The server still decides; a 403 only drops a group.

**S-D9 Honesty.** Only fields the console already holds. No "online since", room matches by name only, children as the room's range, staff as a count with no names, a child's room is the assigned one, incident states only Open / Acknowledged / Resolved. A missing fact shows grey, as designed: "No record", "None on file", "Not seen at a door today", "No pickup yet", "No clip available", "Not acknowledged", "Ongoing", "Not counted", "Not measured", "-". A failed list shows "Could not search X." and the rest still works. Adult and report previews that need an extra read fetch it only when the row becomes active, and show "Loading" until then.

**S-D10 Words.** All new strings go in `i18n/v2/search.ts`, English and Arabic. Copy the same bytes to `mobile/src/i18n/v2/search.ts` (mobile has no search UI; strings stay unused there). Placeholder wording updated for both roles. Any other shared file stays untouched where possible.

**S-D11 Tests.** New `web/scripts/check-search.ts` with `npm run check:search` (same style as check-api). It checks: Teacher never gets an admin item; every `id="setting-..."` in the source files has an index entry and every index entry has an anchor; date and day-name parsing in both languages; ranking basics and the 2-letter minimum; Arabic matching ("كام" finds cameras); caps; the "failed list" note.

## Files

| Path | Change |
|---|---|
| `web/src/app/searchView.ts` | typed results, scoring, groups, dates, role filter |
| `web/src/app/settingsIndex.ts` (new) | the settings table |
| `web/src/app/useSearch.tsx` | add cameras, report list, recent items; same cache |
| `web/src/components/search/SearchOverlay.tsx` (+ new `SearchPreview.tsx`, `SearchRow.tsx`) | two panes, rows, Ctrl+Enter |
| `web/src/styles/v2/search.css` | wider dialog, preview, row visuals, pulse |
| `web/src/pages/Settings.tsx`, `components/AlertSettings.tsx`, `AiAnalysis.tsx`, `WebsiteLinkCard.tsx` | row anchors, `?focus` effect |
| `web/src/pages/Rooms.tsx`, `Incidents.tsx` | `?new=1`; day range if needed |
| `web/src/app/useRollCall.tsx`, `components/rollcall/StartButton.tsx` | `requestStart` trigger |
| `web/src/i18n/v2/search.ts` and the `mobile/` copy | strings, identical bytes |
| `web/scripts/check-search.ts`, `web/package.json` | new check |

## Build order

1. Settings table and anchors, `?focus` scroll and highlight (works without the overlay change).
2. Typed results in `searchView.ts` plus `check-search.ts`, written first, role and Arabic cases included.
3. Data loading in `useSearch.tsx` (cameras, reports, recent).
4. Overlay layout, rows, preview, keys; Rooms `?new=1`; roll-call trigger; Incidents day range.
5. Strings in English and Arabic, copied to mobile; parity check.
6. Gates, then by-eye check in both languages and both roles.

## Gates

- `python -m pytest engine` (baseline 4524+ passed, 7 skipped, 3 known failing; count must not drop)
- `npx tsc -b --force` in `web` and in `mobile`
- `python tools/check_parity.py`
- `python -m pyflakes engine/vg engine/tools engine/tests`
- `git diff --numstat` equals `--ignore-space-at-eol` (CRLF files: `services/*.ts`, `types.ts`)
- `npm run check:format` and `npm run check:search`
- By eye on a throwaway empty box on port 8100 (temp config and data dir, never this PC's own data): Manager and Teacher, English and Arabic, light and dark, roll call off state.

## Not doing

No server-side search. No new engine endpoint. No live video or detection boxes in the preview. No searching of weapons, lost items or track. No ranking by popularity. No names of staff on duty. No guessed facts. No change to `useLinkedItem.ts` or other shared files unless a step needs it (then copy to mobile).

## Build notes (17–18 Dec 2026)

- Built by workflow wf_933242d4-907 (16 agents), two design/rules audit rounds (19 + 18 gaps closed), review with 8 confirmed defects fixed.
- Changed from the design: a report preview reads its figures only when "Show figures (recorded as a view)" is clicked, because every report read writes an audit entry. Arrowing through rows reads nothing.
- Left out because the console has no data for them: an adult's "May collect" list, camera "people in view" and face-recognition facts, a room's day bar, a page's "Available here" list.
- Weeks follow the profile's working days; until the profile loads, Sunday to Thursday and no weekly reports.
- Checked by eye on a throwaway box: Manager and Teacher, English and Arabic, light and dark; Ctrl K, setting jump + highlight, reports and days, Teacher sees no admin item.
- Gates: check:search 201/201, tsc web + mobile clean, parity 89, pyflakes clean, numstat equal. pytest: the 3 known failures plus test_rollcall_api "staff seen today", which fails only near midnight UTC (engine untouched; a date bug in the test).
