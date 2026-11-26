# Feature Specification: Developer access

**Feature Branch**: `032-developer-access`
**Created**: 26 Nov 2026
**Status**: Draft
**Input**: Build the "Developer access: unlock, panel, roles" board of the design canvas
*VisionGuard · Console & Phone* (`project/Developer-Panel.dc.html`), all of it.
Mohamed's choices (26 Nov 2026): everything in the design; a developer console that
runs **only on his own PC** and is never installed on a Jetson; a list of boxes he adds
one at a time; nothing to paste: the PC signs every command with a key file kept on it,
separate from the licence key; usable through the relay and on the site network; a new
branch from `console-v2-jetson`.

## Why this feature *(mandatory)*

Once a box is installed at a customer's site, the only way to look after it today is SSH
on the same network, which means a trip to the site for every update, log or setting.
The developer console is an app on the owner's PC that looks after every installed box
from anywhere: through the relay, or directly on a site's network. The boxes carry no
developer page and no developer account. They only accept commands signed by the
owner's PC.

## User Scenarios & Testing *(mandatory)*

### Primary story

Mohamed opens the developer console on his PC. It lists his boxes; he adds a new one by
giving it a name and its relay address (or its address on the local network), and the
console reads and keeps the box's serial. He picks a box and the panel opens at once,
with nothing to paste. From it he reads the box's memory, log and version, downloads a
support bundle, changes the plan and features, tunes detection, installs a signed update,
backs up or restores data, resets a password, sets the email sender, and restarts the
engine or the box. Every action is written to the box's developer log before it happens.
The site's staff never see a developer page, a menu entry, or a developer account.

**Acceptance scenarios**

1. **Given** the console on Mohamed's PC, **When** he adds a box by its relay address, **Then** the box appears in the list with its serial, and opening it shows the panel on "Plan & features".
2. **Given** a command not signed by the developer key file, signed for another box, too old, or a copy of one already used, **When** it reaches a box, **Then** the box refuses it and does nothing.
3. **Given** a box that cannot be reached, **When** it is opened, **Then** the console says it cannot reach it and since when, and offers the other address if one is saved.
4. **Given** a box reached through the relay, **When** any section is used, **Then** it works as it does on the site network.
5. **Given** changes on "Plan & features", **When** the support person leaves without pressing "Apply to this box", **Then** nothing on the box has changed.
6. **Given** a signed update file, **When** it is installed and the new version fails to start, **Then** the box returns to the version before by itself and the panel says so.
7. **Given** "Restart engine" or "Reboot box", **When** pressed, **Then** a confirm step states how long cameras stop, and the log entry exists before the restart begins.
8. **Given** an Admin or IT account, **When** they use every page of the console and phone app, **Then** nothing names the developer panel, a developer account, or the developer log.

### Edge cases

- The box has no hardware serial it can read: it refuses developer commands and the console says why.
- The box's clock is far from the PC's: signed commands are judged by the box's clock, so the console shows both clocks and the difference when a command is refused as too old.
- The relay address of a box changes: the box is edited in the list; its serial must match, or the console warns that this is a different box.
- The developer key file is missing on the PC: the console says so and how to make it; no box can be opened.
- A reading is unavailable (temperature, graphics-chip use, a model file): the tile says "Not available" and why, never a made-up number.
- The camera limit has never been measured on this box: the panel says "not measured yet", never a guess.
- A model rebuild, a restore, an update or a camera-limit measurement is already running: a second one is refused with what is running and since when.
- A restore file is from another box, damaged, or from a newer version: refused before anything is replaced.
- Clear test data is asked for while weapon alerts exist: weapon alerts stay; the result says how many of each kind were removed.
- The email sender is not set: the panel says "Not set: email alerts are skipped"; a test email with no sender is refused with that reason.
- The relay drops during an update or restore: the box finishes or rolls back on its own; reconnecting shows the outcome.

## Requirements *(mandatory)*

Numbered `P32-FR-xxx`.

**The console and its boxes**

- **P32-FR-001**: The developer console MUST run only on the owner's PC. It MUST NOT be part of what is installed on a box, and a box MUST NOT serve a developer page.
- **P32-FR-002**: The console MUST keep a list of boxes on the PC: name, serial, relay address and/or local address. A box MUST be added by its address alone (the console reads its serial), edited, and removed from the list. There is no limit on how many.
- **P32-FR-003**: Opening a box MUST need nothing typed or pasted. The console MUST sign every command with the developer key file kept on the PC, which is separate from the licence key.
- **P32-FR-004**: A box MUST carry out a developer command only if it is signed by the developer key, names this box's serial, is less than 5 minutes old by the box's clock, and has not been used before. Anything else MUST be refused and do nothing. A licence key MUST NOT sign developer commands, and the developer key MUST NOT make licences.
- **P32-FR-005**: Every section MUST work the same through the relay and on the site network.
- **P32-FR-006**: No menu, page, search, Ask answer, account list or phone screen used by Admin or IT MUST lead to or mention developer access. A developer MUST NOT be an account on the box.
- **P32-FR-007**: Every developer command MUST be written to the box's developer log, with the time, before it takes effect. The developer log MUST NOT be shown to the site.
- **P32-FR-008**: The console MUST show, for the open box: its name, serial, how it is reached (relay or local), and whether it answered.

**Plan & features** (nothing changes until "Apply to this box")

- **P32-FR-010**: The support person MUST be able to set the plan (Free or Pro), the Pro end date and the camera limit without a Pro key. The site sees the plan it is on, not how it was set.
- **P32-FR-011**: Each of the seven features (Attendance, Counting, Car plates, Restricted zones, Work stations, Alerts, Ask) MUST be settable for this box to "As plan", "On" or "Off", with what the plan says and the result shown on each row.
- **P32-FR-012**: Any feature MUST be settable on any camera. A camera feature that is off for the box MUST be marked "box off" and MUST NOT run there.
- **P32-FR-013**: The support person MUST be able to add pages IT can see (Cameras, Restricted zones, Work stations, Car plates, System Health) on top of the fixed role table. The server MUST enforce it; Admin always sees everything.
- **P32-FR-014**: All of the above MUST take effect only on "Apply to this box", together, without restarting the engine.

**Machine**

- **P32-FR-020**: The panel MUST show live memory, graphics-chip use, temperature, disk use and uptime, and a memory breakdown (Ask model, engine and cameras, system and desktop, free) measured on the box.
- **P32-FR-021**: The panel MUST show the engine log, with an "Errors only" filter.
- **P32-FR-022**: "Download support bundle" MUST give one file with logs, versions and settings, and MUST NOT contain passwords, keys, faces or pictures.
- **P32-FR-023**: "Restart engine" and "Reboot box" MUST ask to confirm, saying how long cameras stop (about 20 seconds; about 2 minutes), and the box MUST come back on its own.

**Version**

- **P32-FR-030**: The panel MUST show the installed version and date, its line (branch), the version kept for rollback, and the system (JetPack, L4T, TensorRT).
- **P32-FR-031**: The support person MUST be able to install an update file made on the owner's PC and signed with the developer signing key. An unsigned or wrongly signed file MUST be refused before anything changes.
- **P32-FR-032**: The box MUST keep the version before. If the new version does not start healthy, the box MUST return to the version before by itself and say so. "Roll back to the version before" MUST do the same by hand.

**Models & speed**

- **P32-FR-040**: The panel MUST list each model with how it runs on this box (form and precision) and its size. Models with an engine form MUST offer "Rebuild" (4 to 11 minutes, pausing only that feature); the others MUST say why not.
- **P32-FR-041**: The panel MUST let the support person set the face-match, person and plate thresholds, showing the shipped value of each.
- **P32-FR-042**: The panel MUST let the support person set pictures checked each second (1 to 15) per camera.
- **P32-FR-043**: "Measure this box's camera limit" MUST run for about 10 minutes and store a measured limit. Until one exists the panel MUST say "not measured yet".
- **P32-FR-044**: The panel MUST let the support person choose whether Ask runs on the graphics chip or the processor, set the Free daily allowance in tokens (with the rough number of questions it buys), and restart the Ask model.

**Data & accounts**

- **P32-FR-050**: "Make one-time password" MUST reset the chosen account's password to a one-time password shown once. The person MUST choose a new one at sign-in. The site's history MUST record that the password was reset, without naming who.
- **P32-FR-051**: "Download backup" MUST give one file with settings, accounts, enrolled faces and history, without clips. "Restore from a backup" MUST replace everything on this box, only after a check that the file is whole and for this box.
- **P32-FR-052**: The panel MUST show disk use and let the support person set how many days clips and history are kept; older items MUST be removed each night.
- **P32-FR-053**: "Clear test data" MUST need the word CLEAR typed, MUST remove events, clips and attendance, MUST keep accounts, cameras, settings and every weapon alert, and cannot be undone.

**Site setup**

- **P32-FR-060**: The support person MUST be able to set the site name, time zone, working hours and default language (Arabic or English).
- **P32-FR-061**: The support person MUST be able to set the Gmail address and app password alerts are sent from. The password MUST never be shown again. The panel MUST show whether the sender is set and MUST be able to send a test email.

**Roles and log**

- **P32-FR-070**: The "Roles" section MUST show what Admin, IT and Developer can each do, matching what the server enforces.
- **P32-FR-071**: The "Developer log" section MUST list every developer action, newest first.

## Success Criteria *(mandatory)*

- **SC-001**: From outside the site, through the relay, the owner can add a box, open it and download a support bundle in under 3 minutes.
- **SC-002**: 100% of unsigned, wrongly signed, other-box, too-old and replayed commands are refused and change nothing (tested on each kind).
- **SC-003**: An update that fails to start is rolled back with no human step, and cameras are back within 5 minutes.
- **SC-004**: An Admin and an IT user walking every console and phone page find no sign of developer access, and the files installed on a box contain no developer page.
- **SC-005**: Every developer action in a test run has a log entry dated before its effect.
- **SC-006**: A backup taken on the box and restored onto it brings back the same accounts, faces and settings, checked by signing in and recognising an enrolled face.

## Out of scope

- A dashboard of all boxes at once (the list opens one box at a time).
- A phone version of the console, or the console on any PC but the owner's.
- More than one developer, or revoking a developer key (one owner key; replacing it needs a new public key on every box).
- A shell or file browser on the box.
- Making keys or update files from a screen: on the owner's PC a command is enough.
- Changing what Admin and IT can do beyond the "Pages IT can see" switches.

## Constitution check *(mandatory)*

- **Never show anything untrue (rule 4)**: every tile is a reading from the box or says "Not available" with a reason; the camera limit says "not measured yet" until measured.
- **Weapon detections wait for a human (rule 10)**: Clear test data never removes a weapon alert.
- **Audit before the act (rule 11 idiom)**: the developer log entry is written before each action.
- **Permissions by server**: the box checks the signature on every developer command itself; IT's page switches and the role table are decided on the server, by path, as every other permission.
- **Degradation is payload (rule 7)**: a failed reading or action comes back as a plain reason, never an error page.
- **A feature never requires another (rule 9)**: per-camera features still run on their own; "box off" only reflects the developer's own switch.
- **Care point**: the developer can switch on Pro features without a Pro key. That is VisionGuard's own decision on its own boxes, recorded in the developer log.

## Assumptions

- The developer key file lives only on the owner's PC, like the licence key's, outside the repository. It signs both commands and update files. Whoever has that file controls every box, so it is kept like a password and backed up by the owner.
- Only the owner's PC can reach the console; it listens on the PC itself, not on the network.
- The box list stays on the PC; losing it loses only names and addresses, which are re-added.
- "Site's history" means the site's own audit list; it says the password was reset and when.
- Retention defaults stay as today until changed here (clips 30 days, history 365 days).
- The roles table is the one in the design: Admin and IT as today, Developer can do everything listed.
