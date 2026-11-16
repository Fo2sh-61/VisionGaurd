# Implementation Plan: Plan, licence and account screens (console v2)

**Branch**: `console-v2-jetson` | **Date**: 16 Nov 2026 | **Spec**: [spec.md](spec.md) | **Design values**: [design-values.md](design-values.md)

## Summary

One shared licence source in the console (`LicenceContext`, polling `GET /licence` every 30 s, the
`SiteContext` pattern) feeds everything else. Each requirement is a small change in the place
that already draws that thing: the sidebar gets the chip and two groups, the shell gets a banner
slot, routes get one `FeatureGate` wrapper, the account menu is rebuilt, Ask gets a rail. Two new
pages (Plan, What was sent) and one dialog (activation). One engine change: the delivery log
gets totals, paging, filters, and an audited soft delete with restore.

## Technical Context

**Language/Version**: TypeScript/React (console), Python (engine delivery log only)
**Primary Dependencies**: existing — React Router, `useAsync`, `ui.tsx`, i18n v2 modules
**Storage**: `alert_delivery` table gains `deleted_at` (ALTER on open, copy `_drop_removed_channels`)
**Testing**: engine pytest for the log; console `npx tsc -b --force`, `python tools/check_parity.py`, by-eye with `-DevSignIn admin` and `it` on the clip
**Target Platform**: Ubuntu window (Jetson) and the Windows dev PC, 1440×900 baseline
**Constraints**: no fake data (rule 4); unreachable engine ≠ Free; IT sees no buying; dates and days only from the engine
**Scale/Scope**: ~12 console files, 2 new pages, 1 dialog, 1 context; engine: 1 store, 1 schema block, 3 routes

## Constitution Check

| Gate | How |
|---|---|
| III Truthful data | Every plan value from `GET /licence`; delivery counts are engine totals, never `rows.length`. No mock date, serial, price, contact hours, video or version ships (design-values TRAPS). |
| Rules 7/8 | A licence `problem` is shown; `licence === null` (unreachable) shows no chip, no banner, no lock — pages render as before. |
| IV Server decides | Activation and log deletes are admin-only by path (`/licence`, `/settings` write prefixes). The console only hides. |
| Audit first | Log delete and clear write `_log` before the store call; detail holds counts, never courier words or addresses. |
| V Complete UX | Paused pages still open with history; locked pages say what the feature does; every refusal shown in words. |

No violations. Re-checked after design: passes.

## Project Structure

```text
specs/029-licence-screens/  plan.md  research.md  data-model.md  contracts/delivery-log-api.md  quickstart.md  context.md  design-values.md  tasks.md
```

### Source Code

```text
# console — shared licence
web/src/app/LicenceContext.tsx          NEW  provider + useLicence(): {licence, error, refresh, set, status(feature)}
web/src/main.tsx                        wrap AppRoutes in LicenceProvider (fetch only when signed in)
web/src/services/api.ts (CRLF, parity)  getLicence, activateLicence, delivery log calls   (+ mobile mirror)
web/src/i18n/v2/licence.ts              NEW  all spec-029 wording, en + ar; registered in v2/index.ts (+ parity list, mobile mirror)

# console — shell
web/src/components/Sidebar.tsx          chip, Pro wash, "Pro features" (admin, folded) and "Paused" groups, status button, Accounts in SYSTEM
web/src/app/navigation.ts (parity)      NavEntry.feature?: 'vehicles' | 'stations'; Accounts entry (+ mobile mirror)
web/src/components/TopBar.tsx           new account menu (email, Settings Ctrl+,, Language submenu, Help, plan row, Learn more, Log out); avatar gold ring
web/src/components/LicenceBanner.tsx    NEW  one slot, levels, "N more"
web/src/app/AppShell.tsx                banner after TopBar; Ctrl+, listener
web/src/styles/v2/shell.css + licence.css NEW   chip, wash, groups, banner, menu, dialog, plan, locked page
web/src/styles/tokens.css (parity)      --gold, --gold-bg, Pro --bg/--panel under [data-plan='pro'] (+ mobile mirror)

# console — pages
web/src/app/routes.tsx                  FeatureGate on vehicles/stations; /plan (admin); /settings/sent
web/src/components/v2/LockedFeature.tsx NEW  locked (not in plan) / paused notice
web/src/components/v2/ActivationDialog.tsx NEW  paste key → engine outcome
web/src/pages/Plan.tsx                  NEW  Free | Pro cards, places bar, serial, end date, key + request
web/src/pages/SentLog.tsx               NEW  What was sent: day groups, filters, show more, select/delete/clear, Undo
web/src/components/AlertSettings.tsx    log card: latest 5 of N, row trash (admin), link; shared DeliveryRowView
web/src/app/ToastContext.tsx + ui.tsx   toast with one action (Undo), 8 s
web/src/pages/Home.tsx                  hide PlatesCard when vehicles not included
web/src/components/v2/AskPanel.tsx + styles/v2/ask.css + i18n/v2/home.ts   rail; Pro/Free wording; plates starters follow plan
web/src/components/CameraSources.tsx    Pro / Paused tags on features; over-limit row note
web/src/services/api.ts / types.ts / format.ts   carry overLimit to camera and source views

# engine — delivery log
engine/vg/alerts/store.py               deleted_at (+ALTER), page(), totals(), hide(ids|all), restore(ids), purge in delete_older_than
engine/vg/api/schemas.py / live.py / store.py / app.py   DeliveryLog totals; delete/clear/restore, audited; routes
engine/tests/test_delivery_history.py   NEW
```

## Design decisions

1. **One licence source.** `LicenceContext` like `SiteContext`; `licence === null` means unknown and
   nothing licence-related draws. `status(feature)` returns `'unknown'` then, and unknown is treated
   as included.
2. **Gate at the route.** `FeatureGate` wraps the vehicles and stations routes: not in plan → admin
   sees `LockedFeature`, IT is sent home; paused → notice above the page, page still renders (history
   readable), draw/edit actions disabled by a context flag. Avoids early returns inside pages with
   a dozen polls.
3. **Spelling.** The repo says "licence"; console wording keeps it (design says "license").
4. **Contacts.** `sales@vision-guard.org`, WhatsApp/phone +20 100 253 5081 in one constant; request
   email pre-fills serial, plan and site name. No office hours (mock).
5. **No version** in the Learn more footer: "VisionGuard · S/N {serial}".
6. **Delete = soft delete.** `deleted_at` hides rows from the log and counts; the alert ledger
   (`has_rows`, `last_camera_events`, `recipients_of`) still sees them, so nothing is re-sent; Undo =
   restore; the daily retention tick purges hidden rows for good. Clear history hides every row
   except `queued` (a courier still holds those).
7. **Totals from the engine.** `DeliveryLog` gains `total`, per-outcome and per-recipient counts for
   the current filter, and paging by offset (20 per page); rows gain `recipientId`.
8. **Undo toast** = existing toast + one optional action, 8 s for this use.
9. **Theme** leaves the menu (already in Settings › Appearance). **Accounts** joins SYSTEM in the sidebar (admin).
10. **Parity**: `api.ts`, `wire.ts`, `navigation.ts`, `tokens.css`, `i18n/*` are mirrored byte-for-byte in `mobile/src`; the phone gets the code but no screens (out of scope).

## Complexity Tracking

None.
