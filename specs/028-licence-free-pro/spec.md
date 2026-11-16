# Feature Specification: Free and Pro licence (engine)

**Feature Branch**: `console-v2-jetson` (spec `028-licence-free-pro`)
**Created**: 16 Nov 2026
**Status**: Draft
**Input**: The new console design (`design/Review board Admin and IT, pan and zoom-html/VisionGuard-Console.dc.html`) adds a Free and a Pro plan, a Pro licence with an end date, and activation keys. The engine has none of this today, so every licence screen would be fake. This spec builds the real licence in the engine. The screens are the next spec (029). Owner decisions, 16 Nov 2026, are in Assumptions.

> Every date, serial, code and price in the design is mock. None of it is a fixture here.

## Why this feature

VisionGuard is about to be sold to sites that pay for different things. Today every feature runs
on every box, forever, with nothing to say what was bought. After this feature each box knows its
own plan: Free runs the basics on up to 10 cameras, and Pro runs everything. A Pro licence ends on
a date, warns before it ends, keeps running for 5 days after, and then pauses only the Pro
features. The owner sells a Pro licence by sending a signed key that works on one box only and
that nobody else can forge.

## User Scenarios & Testing

### Primary story

A new box starts on **Free**: attendance, people counting, restricted zones, alerts and Ask with a
daily allowance, on up to 10 cameras. Car plates and work stations do not run. The site buys Pro.
The owner reads the box serial (for example `VG-3F7A-91C2`), makes a Pro key for that serial
ending 31 Dec 2027 with a small tool on his own PC, and sends it by email. The administrator
pastes it. The box checks it with no internet, records who did it, and switches to **Pro**: car
plates and work stations start, Ask has no daily limit, and there is no licence camera limit.
On 1 Dec 2027 the licence reports **expiring**. After 31 Dec it reports **grace** and everything
still runs. On 5 Jan 2028 it reports **expired**: car plates and work stations stop, their
settings and history stay readable, Ask returns to the daily allowance, all cameras keep
recording, and only 10 cameras keep running detection. A renew key brings everything back.

**Acceptance scenarios**

1. **Given** a box with no key, **When** the licence is read, **Then** it says Free, never
   expires, 10 camera places, and lists car plates and work stations as not in the plan
   (P14-FR-701, -703, -710).
2. **Given** a valid Pro key for this box, **When** an administrator activates it, **Then** an
   audit entry is written first, the plan becomes Pro until the key's date, and car plates and
   work stations start without a restart (-720 to -725, -730).
3. **Given** a key that is damaged, made for another box, or already past its date, **When**
   activated, **Then** nothing changes and the answer says which of the three it was, with the
   other box's serial or the date (-722).
4. **Given** an IT account, **When** it tries to activate, **Then** the server refuses (-726).
5. **Given** a Pro licence, **When** the date passes into grace and then expired, **Then** the
   state follows the calendar on its own, and on expiry car plates and work stations stop and
   System Health says why (-704 to -706, -740, -750).
6. **Given** Free with 10 cameras, **When** someone adds an eleventh, **Then** the server refuses
   with the numbers (10 of 10 in use) (-712).
7. **Given** an expired Pro box with 40 cameras, **Then** all 40 record, 10 run detection, and the
   other 30 say "over the Free limit" (-713, -714).

### Edge cases

- **Box clock set backwards**: the licence must not get longer. The engine remembers the latest
  date it has seen and never counts from an earlier one.
- **Hardware serial cannot be read**: the licence says so with the reason, the box runs as Free,
  and no key can be activated. It never invents a serial.
- **Database reset or restored from another box**: a stored key for another serial is ignored and
  the box runs as Free, and the licence says why.
- **A camera with several features**: only the Pro features on it pause; its Free features keep
  running (if it is within the 10).
- **A recorder with 16 channels**: it uses 16 camera places.
- **Same key pasted twice**: accepted calmly, nothing changes, audit entry still written.
- **A renew key on a Free box**: refused as "this is a renewal, the box has no Pro licence to
  renew". A Pro key on a Pro box: accepted when it ends later than the current one.
- **Ask on Free asked about car plates**: answers "car plates is not in your plan" (IT: "isn't set
  up on this console") and charges no tokens.

## Requirements

Numbered `P14-FR-7xx` (console v2: 022 is 1xx … 027 is 6xx). Product-level `FR-xx` belongs to
`docs/PLAN.md`.

### Plans and what they include

- **P14-FR-701**: The box MUST be on exactly one plan, Free or Pro. A box with no valid key is
  Free.
- **P14-FR-702**: Pro MUST include every feature, Ask with no daily limit, and no licence camera
  limit (only what the box can hold).
- **P14-FR-703**: Free MUST include attendance, people counting, restricted zones, alerts and Ask
  with the existing daily allowance, and MUST NOT include car plates or work stations. Free never
  expires.
- **P14-FR-704**: A Pro licence MUST have an end date and MUST report one of: **active**;
  **expiring** (30 days or fewer before the end); **grace** (up to 5 days after the end;
  everything still runs); **expired** (after grace; the box behaves as Free).
- **P14-FR-705**: State MUST follow the site calendar on its own, with no restart and no user
  action, and MUST be checked at least once an hour.
- **P14-FR-706**: Setting the box clock back MUST NOT extend a licence.

### Camera places

- **P14-FR-710**: Free MUST allow 10 camera places. A camera is one place; each recorder channel
  is one place.
- **P14-FR-711**: The licence MUST report places allowed (none on Pro) and places in use.
- **P14-FR-712**: The server MUST refuse to add or switch on cameras beyond the places allowed,
  with a plain reason that carries the numbers (needs, left, in use, allowed). It is a refusal
  the console can show, never a server error.
- **P14-FR-713**: When an expired Pro box has more cameras than Free allows, every camera MUST keep
  recording, and only the first 10 switched-on cameras, in the order they were added, MUST keep
  running detection.
- **P14-FR-714**: Each camera over the limit MUST say "over the Free limit" wherever its state is
  shown, and its feature readings MUST say not running with that reason, never zero.

### Activation keys

- **P14-FR-720**: A key MUST be a signed text that carries the box serial, the kind (pro or renew)
  and the end date. Only VisionGuard can sign keys; the box can only check them.
- **P14-FR-721**: The box MUST check a key with no internet connection.
- **P14-FR-722**: Activating MUST answer one of: activated (with the new end date); damaged or not
  a VisionGuard key; for another box (with that box's serial); already past its date (with the
  date); or does not fit (a renew key on a Free box, or a Pro key that ends earlier than the
  current licence).
- **P14-FR-723**: A refused key MUST change nothing.
- **P14-FR-724**: Every activation attempt MUST write an audit entry (who, when, outcome, key
  kind and end date, never the whole key) **before** the licence changes.
- **P14-FR-725**: A renew key MUST set the new end date it carries; an accepted key MUST apply at
  once to every running feature, with no restart.
- **P14-FR-726**: Only administrators MAY activate a key. The server decides by path.
- **P14-FR-727**: The owner MUST have a tool, run on his own PC, that makes a key for a serial, a
  kind and an end date. The signing secret MUST NOT be in the repository or on any box.

### Box serial

- **P14-FR-730**: The box serial MUST be read from the hardware (the Jetson board's serial; on a
  Windows machine its machine ID) and shown short, for example `VG-3F7A-91C2`.
- **P14-FR-731**: If the serial cannot be read, the licence MUST say so with the reason; the box
  runs as Free and refuses activation.

### What the rest of the engine does with it

- **P14-FR-740**: A feature not included now MUST run nothing: no detection, no events, no alerts.
  Its settings, drawn areas, register and history MUST stay stored and readable.
- **P14-FR-741**: The server MUST refuse a camera save that switches on a feature not in the plan,
  with a plain reason. A feature already set on a camera stays set and simply does not run.
- **P14-FR-742**: The licence MUST be readable by every signed-in account and MUST always answer
  normally, even when something is wrong (rule 7): plan, state, serial, end date, grace end
  date, places allowed and in use, and for each feature whether it is included, paused (was in a
  Pro licence that expired) or not in the plan.
- **P14-FR-743**: Ask's daily limit MUST follow the licence: no limit on Pro (active, expiring,
  grace), the existing daily allowance on Free or expired.
- **P14-FR-744**: Ask MUST answer a question about a feature not in the plan with "not in your
  plan" (administrator) or "isn't set up on this console" (IT), and MUST NOT charge tokens for it.
- **P14-FR-745**: System Health MUST report each feature not running because of the licence, and
  each camera over the Free limit, with the reason, as normal payload (rules 7 and 8).

## Success Criteria

- **SC-001**: A key pasted on the right box switches it to Pro in under 5 seconds, with no
  internet and no restart.
- **SC-002**: 100% of keys that were changed by even one character, made for another box, or past
  their date are refused, and none changes the licence.
- **SC-003**: On the day a licence passes into grace or expired, the reported state changes within
  one hour, with nobody touching the box.
- **SC-004**: On an expired box, car plates and work stations produce zero new events, and every
  earlier event and setting is still readable.
- **SC-005**: An administrator can read the box serial, plan, end date and places in use from one
  answer of the engine, and every value matches the box.

## Out of scope

- All console screens: plan chip, banner, locked and paused pages, plan page, activation dialog,
  sidebar groups, "What was sent" history. Spec 029.
- Any payment, price, invoice or checkout. "Request a key" is an email to sales (029).
- Online licence checks, licence servers, revoking a key before its date.
- Choosing which 10 cameras keep detection on an over-limit box (fixed rule here; a choice can
  come later).
- The phone app.

## Constitution check

- **Rule 4 / Principle III (nothing untrue)**: the plan, dates, serial and places come from the
  stored key, the hardware and the camera list. No demo key is accepted in production. A box that
  cannot read its serial says so.
- **Rules 7 and 8 (degradation is payload; failures shown in the UI)**: the licence read never
  fails; paused features and over-limit cameras are reported in System Health with a reason.
- **Principle II / rule 9 (feature isolation)**: pausing car plates or work stations must not stop,
  slow or change any other feature on the same camera. Pausing is stated, never silent.
- **Principle IV (security, server-side)**: activation is admin-only by path, audited before it
  applies, and keys are checked against a public key only. The signing secret stays off the box
  and out of the repo.
- **Rule 11 pattern (audit first)**: the activation audit entry is written before the change.
- **Recording**: recording never depends on the licence.

## Assumptions

- Owner decisions, 16 Nov 2026: plates and stations are Pro only; Free has 10 camera places; Pro
  has no licence camera limit; on expiry over the limit, only 10 cameras keep detection; keys are
  long, signed and pasted (not the design's 16-character code); the serial comes from the
  hardware; no payment, only "paste a key" and "request a key"; admins may delete sent-message
  history (that belongs to 029).
- Ask's daily allowance is the engine's existing setting (50,000 tokens since 16 Nov 2026; was 20,000). The design's
  40,000 is mock.
- 30 days for "expiring" and 5 days of grace are fixed rules (grace changed from the design's 30 by the owner, 16 Nov 2026).
- The "first 10" kept on an over-limit box are the switched-on cameras in the order they were
  added, so the same cameras keep detection every day.
- Mohamed's development PC and the Jetson test bench will need their own Pro keys, made with the
  tool, or they will start on Free. Automated tests set the plan directly and need no key.
- A key is pasted, so its length (about 100 characters) is acceptable.
