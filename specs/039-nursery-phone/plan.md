# Plan: Nursery phone app (039)

Smallest path: reuse the console's nursery logic already mirrored into `mobile/src/app/*View.ts`
and `mobile/src/i18n/v2`; build phone layouts only. No engine changes planned.

| Slice | What | Files (mobile/src unless said) | Needs console merge? |
|---|---|---|---|
| 1 | Shell: scrolling tab bar, top bar (bell, evacuation, search bar), back header, routes; office pages out of nav | `app/AppShell.tsx`, `app/tabs.ts`, `app/routes.tsx`, `components/TopBar.tsx`, `components/ScreenHeader.tsx`, styles | No |
| 2 | Home (+Ask card), Rooms + room detail, Pickups, Cameras | `pages/Home.tsx`, new `pages/Rooms.tsx`, `pages/Pickup.tsx` | No |
| 3 | Danger areas, Incidents, Alerts screen, full-screen Search | `pages/Intrusion.tsx` → Danger areas, new `pages/Incidents.tsx`, `pages/Alerts.tsx`, new `pages/Search.tsx` | Search maybe |
| 4 | Manager: Staff attendance, People, Insights, System health, Settings (Phone + Email channels) | existing pages reshaped, new `pages/Insights.tsx` | Settings: yes |
| 5 | Account page + phone Evacuation on `/rollcalls` | new `pages/Account.tsx`, `pages/Evacuation.tsx` | Account: yes |
| 6 | Check by eye on a throwaway box: Manager/Teacher × EN/AR × light/dark; all gates; one commit per slice | — | — |

Rules kept: line endings preserved (`--numstat` check), parity green, nothing beyond the design,
only `039-nursery-phone` gets commits, no push.
