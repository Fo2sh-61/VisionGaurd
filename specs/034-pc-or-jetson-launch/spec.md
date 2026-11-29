# Feature Specification: Run on this PC, or on the Jetson

**Feature Branch**: `034-pc-or-jetson-launch` (no git branch created)
**Created**: 29 Nov 2026
**Status**: Draft
**Input**: User description: "Run VisionGuard either on this PC or on the Jetson. Keep the two existing icons as they are (engine on this PC). Add two new icons that start no engine and only open the console and phone app pointed at the production Jetson: network address first, then the relay link; plain words if neither works. On the Jetson the engine runs from boot, with a small control app for status, Start, Restart and Stop. A small note next to the engine status says Jetson or This PC. Starts clean. Other icons untouched."

> Builds on spec 020 (relay) and the Jetson service from the production install. Independent of spec 033.

## Why this feature *(mandatory)*

Today every VisionGuard icon on this PC starts an engine on this PC, so it is easy to think the
Jetson is being tested when it is not. The product is meant to run on the Jetson, with the PC only
as a window onto it. After this feature there are two clearly separate ways to use it: run
everything here, or use the engine that runs on the Jetson.

## User Scenarios & Testing *(mandatory)*

### Primary story

Mohamed double-clicks **VisionGuard Jetson**. No engine starts on the PC. A window opens on the
console of the Jetson, reached over the site network, or through the relay link if the network
address does not answer. A small note next to the engine status says "Jetson". Double-clicking
the old **VisionGuard** still runs everything on this PC, and its note says "This PC". On the
Jetson itself nobody needs to sign in: the engine is already running from boot, and a small
control app on its desktop shows whether it is running and can start, restart or stop it.

**Acceptance scenarios**

*On this PC*

1. **Given** the old icons **VisionGuard** and **VisionGuard Mobile**, **When** they are used, **Then** they behave exactly as before and run the engine on this PC.
2. **Given** **VisionGuard Jetson**, **When** it is opened, **Then** no engine, camera or model starts on this PC and the console of the Jetson appears.
3. **Given** **VisionGuard Jetson Mobile**, **When** it is opened, **Then** the phone app appears, talking to the Jetson, and no engine starts on this PC.
4. **Given** the Jetson answers on the site network, **When** a Jetson icon is opened, **Then** it uses that address; **Given** it does not answer but the relay link is set up, **Then** it uses the relay link and the window says so.
5. **Given** neither way works, **When** a Jetson icon is opened, **Then** the window says plainly that the Jetson cannot be reached, which two ways were tried, why each failed, and since when; it never shows an empty or fake page.
6. **Given** the console is open against any engine, **When** the top-right engine status is read, **Then** a small note beside it says "Jetson" or "This PC", taken from the engine the console is talking to.

*On the Jetson*

0. **Given** the Jetson's desktop, **When** it is looked at, **Then** it has the icon **VisionGuard** (opens the console) and the icon **VisionGuard Control** (engine status, Start, Restart, Stop).

7. **Given** the Jetson is powered on and nobody has signed in, **When** it has finished starting, **Then** the engine is running.
8. **Given** the control app on the Jetson desktop, **When** it is opened, **Then** it shows whether the engine is running, and since when.
9. **Given** the engine is running, **When** Stop or Restart is chosen, **Then** the app first states how long the cameras will stop and asks to confirm; nothing happens until confirmed.
10. **Given** the engine is stopped, **When** Start is chosen, **Then** the engine starts and the app shows it running only once it answers.
11. **Given** a freshly started Jetson, **When** the console is opened, **Then** it holds no people, accounts or settings from this PC, and it watches the NVR camera that was set up on the Jetson.

### Edge cases

- The Jetson is switched off: both ways fail; the window says so, and that this is not a VisionGuard fault.
- The Jetson's network address has changed: the icon says it cannot find it at the saved address and where to change it; it never opens a different device.
- The relay link is not set up: the window says "relay link not set up" and does not pretend it was tried.
- The engine on the Jetson is stopped from the control app while the PC window is open: the console shows "Site offline since HH:MM" as in spec 020, not stale pages.
- An older engine that cannot say where it runs: the note says it is not stated, never a guess.
- The PC engine and the Jetson engine run at the same time: nothing is said or blocked (the owner's choice).
- Both a PC icon and a Jetson icon are open at once: each window's note says which engine it talks to.
- Stop pressed by mistake: the confirm step is the only guard; the engine returns by itself at the next boot.

## Requirements *(mandatory)*

- **P0-FR-001**: The icons **VisionGuard** and **VisionGuard Mobile** MUST NOT change in name, look, or behaviour.
- **P0-FR-002**: The system MUST provide two new PC icons, **VisionGuard Jetson** and **VisionGuard Jetson Mobile**, which start no engine, camera or model on this PC.
- **P0-FR-003**: A Jetson icon MUST try the Jetson's site network address first and the relay link (spec 020) second, and MUST tell the user which one it is using.
- **P0-FR-004**: When neither works, the window MUST say that the Jetson cannot be reached, name both tries with each reason, and MUST NOT show an empty, blank or fake console.
- **P0-FR-005**: The console and the phone app MUST show a small note beside the engine status saying "Jetson" or "This PC", read from the engine being talked to, and MUST say "not stated" when the engine does not say.
- **P0-FR-006**: The engine on the Jetson MUST start at boot with nobody signed in, and MUST restart by itself if it stops unexpectedly.
- **P0-FR-007**: The Jetson MUST have a small control app on its desktop showing whether the engine is running and since when, with Start, Restart and Stop.
- **P0-FR-008**: Stop and Restart MUST state how long the cameras stop and need a confirmation; the control app MUST write the action to its own control log (and the system journal) before it takes effect; the engine's own log belongs to the system and cannot be written by it.
- **P0-FR-009**: The Jetson desktop MUST have two icons: **VisionGuard**, which opens the console on the Jetson's screen as it does today, and **VisionGuard Control**, which only starts, stops and shows the engine (owner's words, 29 Nov 2026). The control app does not open the console.
- **P0-FR-010**: Other desktop icons on this PC MUST be left as they are.
- **P0-FR-011**: A Jetson started for this test MUST hold no data copied from this PC.
- **P0-FR-012**: Nothing in this feature may require the PC engine to be running, or the Jetson icon to be used, in order for the other to work.
- **P0-FR-013**: The existing VisionGuard icon MUST keep working exactly as today; the control app is a new second icon beside it, not a replacement (corrected 29 Nov 2026: the first build wrongly turned the one icon into the control app).

## Success Criteria *(mandatory)*

- **SC-001**: With the Jetson on, double-clicking a Jetson icon shows its console within 15 seconds, and no VisionGuard process starts on this PC.
- **SC-002**: With the Jetson switched off, the window says it cannot be reached, and why, within 15 seconds.
- **SC-003**: Looking at any open window, the owner can say which engine it talks to without opening a menu.
- **SC-004**: After a power cut on the Jetson with nobody present, the engine is running again, with no one signing in, within 5 minutes.
- **SC-005**: Stop and Restart each do nothing until confirmed, and the confirm text states the time the cameras stop.
- **SC-006**: The two old icons start the PC engine exactly as before (the same checks that pass today still pass).

## Out of scope

- Setting up the relay (spec 020) and a fixed address for the Jetson on the router.
- Copying people, accounts or settings from the PC to the Jetson.
- Updating or installing VisionGuard on the Jetson, and anything done to the Jetson from a task.
- Showing a warning, or blocking, when the PC engine runs while the Jetson is on.
- The website sign-in and box list (spec 033).
- iPhone.

## Constitution check *(mandatory)*

- **Truthful data**: the "Jetson" / "This PC" note is read from the engine, never from which icon was clicked; "not stated" instead of a guess; no empty or fake page when the Jetson is unreachable (AGENTS rules 4, 8).
- **Reliability**: the engine starts at boot and restarts on failure; Stop and Restart need a confirmation that states the cost (cameras stop) and are logged first.
- **Feature isolation** (rule 9): the PC engine and the Jetson icons do not depend on each other.

## Assumptions

- **Which Jetson**: the production Jetson, not the test bench.
- The Jetson keeps one network address (set in the router). If it changes, the icon cannot find it and says so; the owner changes the saved address.
- The Jetson already watches its NVR camera; its address is entered in its own console.
- The relay link used by the icon is the one from spec 020, already paired on this PC.
- The "control app" on the Jetson desktop is the VisionGuard icon (`tools/install-shortcut.sh` → `launch.sh`), which is in the repository. Read-only look at the production Jetson (192.168.1.10, 29 Nov 2026) confirmed: it only opens the console window when the service is already running, and the engine service is active at commit `a0e4526`. It shows no status and has no Start, Restart or Stop, so scenarios 8 to 10 are new. The Jetson itself was not changed.
- The new icons are made the same way as the two existing ones (the shortcut installer), and generated icons follow the same look.
