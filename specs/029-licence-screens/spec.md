# Feature Specification: Plan, licence and account screens (console v2)

**Feature Branch**: `console-v2-jetson` (spec `029-licence-screens`)
**Created**: 16 Nov 2026
**Status**: Draft — clarified 16 Nov 2026
**Input**: The console design updated on 16 Nov 2026 (`design/Review board Admin and IT, pan and zoom-html/VisionGuard-Console.dc.html`, compared with `design/console-v2/` area by area). Builds the screens on the engine licence of spec 028 (`GET /licence`, `POST /licence/activate`). Owner decisions of 16 Nov 2026 are in Assumptions.

> Every date, serial, price, contact, video and message in the design is mock. None of it is a fixture here.

## Why this feature

Spec 028 made each box know its plan, but nobody can see it: an administrator cannot paste a key,
a paused feature simply goes quiet, and nobody is told the licence ends next month. After this
feature the console says the plan in one place, warns before it ends, explains a paused or
never-bought feature where the operator meets it, and lets an administrator paste a key or ask
for one. Four smaller design changes come with it: the new account menu, a foldable Ask panel,
the full "What was sent" history, and small restyles.

## User Scenarios & Testing

### Primary story

An administrator on a Free box sees **Free** beside the VisionGuard name. Car plates and Work
stations are not in the main menu but in a folded **Pro features** group; opening Car plates shows
what it does and two buttons, **Enter activation code** and **Request a key** (an email to sales
with this box's serial filled in). They paste the key they are sent: the dialog says **Pro is on
until 31 Dec 2027**, the chip turns gold, and Car plates moves into the menu. In December a
banner says the licence ends in 23 days. After it ends a banner says features keep running until
5 Jan; after that Car plates sits under **Paused · licence ended**, still opening its page with
its history readable. IT never sees plans or buying, only "ask your administrator".

**Acceptance scenarios**

1. **Given** a Free box, **When** an administrator opens the console, **Then** the chip says Free,
   Car plates and Work stations sit under "Pro features", and IT sees neither (P14-FR-801, -810).
2. **Given** a key pasted in the activation dialog, **When** the engine answers, **Then** the dialog
   shows that answer — activated, damaged, other box (with its serial), past date, does not fit,
   no serial — in plain words, and nothing else (-820 to -823).
3. **Given** an expiring, grace or expired licence, **Then** one banner shows the most severe
   message, with the dates and days from the engine; others fold under "N more" (-830 to -833).
4. **Given** a paused or never-bought feature, **When** it is opened, **Then** its page says which,
   and for paused, that its settings and history are kept (-811, -812).
5. **Given** the Plan page, **Then** Free and Pro sit side by side, the current one marked, the
   serial, end date and camera places from the engine, and no price (-840 to -842).
6. **Given** Settings › What was sent, **Then** an administrator can filter, show more, select and
   delete, or clear everything after a confirm, with Undo; every delete is audited (-860 to -864).

### Edge cases

- **Licence not running or `problem` set**: the Plan page and the chip say so in plain words; no chip is invented.
- **Engine unreachable**: the chip and banner are absent and the usual "cannot reach the engine" shows; never "Free" by default.
- **Days left = 1 or 0**: "1 day", "the last day" — the engine's number, never the browser's clock.
- **Arabic**: serial, key and dates stay left to right inside right-to-left text.
- **Over the Free limit**: cameras beyond the places show "Over the Free limit" wherever their state shows.

## Requirements

Numbered `P14-FR-8xx`. Product-level `FR-xx` belongs to `docs/PLAN.md`.

### Plan in the shell

- **P14-FR-801**: The sidebar MUST show the plan chip (Free / Pro) from `GET /licence`; for administrators it opens the Plan page.
- **P14-FR-802**: Pro MUST get the design's warmer page tint, the gold wash on the sidebar and the gold ring on the avatar; Free keeps the plain look.
- **P14-FR-803**: The sidebar status card MUST be a button, in priority: features paused, then things needing attention (alerts, cameras offline, licence ending), then calm.

### Paused and never-bought features

- **P14-FR-810**: A feature not in the plan MUST leave the main menu. Administrators see it in a folded "Pro features" group; IT never does, and opening it sends IT home.
- **P14-FR-811**: A paused feature MUST sit under "Paused · licence ended" for everyone and open a page saying since when it stopped and that its setup and history are kept.
- **P14-FR-812**: The never-bought page MUST say what the feature does in text only. No video player, duration or play button unless a real clip exists.
- **P14-FR-813**: Home MUST hide the Car plates and People-counting cards when the feature is not included, and Ask's suggestions MUST follow the plan.

### Activation and requesting a key

- **P14-FR-820**: Administrators MUST be able to paste a key (Plan page, locked page, account menu) into a dialog that accepts the long key with spaces and line breaks.
- **P14-FR-821**: The dialog MUST show exactly the engine's outcome, with the other box's serial or the date when given.
- **P14-FR-822**: "Request a key" MUST open an email to sales with the box serial, plan and site name filled in. Contacts (owner, 16 Nov 2026): email `sales@vision-guard.org`, WhatsApp and phone +20 100 253 5081.
- **P14-FR-823**: There MUST be no price, card form, wallet, InstaPay, Fawry, promo code or receipt.

### Banner

- **P14-FR-830**: One banner slot under the top bar; info, warning, critical; the most severe shows and the rest fold under "N more".
- **P14-FR-831**: Expiring, grace and expired messages MUST use the engine's dates and days. IT gets the same text plus "Ask your administrator to renew it." and no buttons.
- **P14-FR-832**: A one-time success banner after activation, dismissable.
- **P14-FR-833**: Over-limit cameras and paused features MUST be named in the banner or the status card, never hidden.

### Plan page

- **P14-FR-840**: Free and Pro side by side, current marked, with the engine's feature list, camera places bar ("{used} of {allowed} in use"), serial, end date and status.
- **P14-FR-841**: Administrators only; IT never reaches it (server already refuses activation).
- **P14-FR-842**: Ask's Premium/Limited wording becomes Pro/Free; the daily allowance number comes from the engine.

### Account menu and smaller design changes

- **P14-FR-850**: The account menu MUST follow the design: email, Settings (Ctrl+,), Language submenu, Help, plan row (admin), Learn more, Log out. Theme moves to Settings › Appearance. Accounts moves to the sidebar's system section (admin). The "Learn more" footer shows "VisionGuard" and the box serial only; **no version line** (owner, 16 Nov 2026).
- **P14-FR-851**: Ask MUST fold to a 76 px rail and open again; the choice is remembered per browser.
- **P14-FR-852**: Header, size and colour restyles from the design (page width and title tokens, top-bar date and camera text colours, status card size).

### What was sent

- **P14-FR-860**: A full-page history from Settings: day groups, outcome and recipient filters with counts, "Show 20 more · N left" with true totals from the engine.
- **P14-FR-861**: The small Settings card shows the latest 5 with "Latest 5 of N · View full history".
- **P14-FR-862**: Administrators MAY delete selected messages or clear the history after a confirm; IT sees no delete control and the server refuses it.
- **P14-FR-863**: Every delete MUST write an audit entry before deleting; Undo restores what was deleted within the toast's time.
- **P14-FR-864**: The courier's own words on a failed message MUST stay shown ("The courier said …"), although the design drops them (owner, 16 Nov 2026).

## Success Criteria

- **SC-001**: An administrator can paste a key and see Pro in under 30 seconds, without help.
- **SC-002**: On an expiring, grace or expired box, 100% of pages show the banner with the engine's dates; none shows a date computed in the browser.
- **SC-003**: An IT account never sees a price, a plan page, a "Pro features" group or an upgrade button.
- **SC-004**: Every number on the Plan page and in "What was sent" matches the engine's answer.

## Out of scope

- Payment of any kind (owner decision). The engine licence itself (spec 028). The phone app.

## Constitution check

- **Rule 4**: every plan value, date, serial and count comes from `GET /licence` or the delivery log; the design's mock dates, serial, prices, contacts and videos never ship. Unknown contact details stay out until confirmed.
- **Rules 7/8**: a licence `problem` is shown, not hidden; the engine being unreachable is not shown as Free.
- **Server decides**: activation and history delete are admin-only by path; the console only hides.
- **Audit first**: history deletes are audited before they happen.

## Assumptions

- Owner decisions, 16 Nov 2026: checkout = paste a key + request a key, no prices; admins may delete sent-message history, audited; plates and stations are Pro.
- No real tutorial videos exist; the locked page is text only until the owner supplies clips.
- The Help and Learn-more links go to the live site www.vision-guard.org (pages confirmed when planning).
- Tracking, knife detection and lost bag are Pro in spec 028 but are not in console v2's menu, so no locked pages are built for them.
