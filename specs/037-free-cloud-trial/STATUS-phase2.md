# Spec 037 — phase 2 status (gate G1: switch-on, developer only)

**8 Dec 2026.** Branch `037-free-cloud-trial`.

## Owner decisions (8 Dec 2026)

- The site's staff must not know the engine uses an outside AI service. **Only the developer** switches the trial on and sets its limits.
- So the trial is **not** on the site's System Health page. Its state lives in the developer console only. This goes against the constitution's rule 8 ("a subsystem that fails says so in the UI") for the site's own screens; the developer console is where it is said instead.
- The first real run is on the Jetson, with its one RTSP camera (the corridor).

## What works (tested here, no real Gemini call)

- **Starts with the engine** (`api/app.py`). Off unless the developer switched it on. Needs no other feature (it has its own frame tray and reads enrolled names straight from the person table).
- **Developer console → Cloud trial** (new section, `web/src/devconsole/sections/CloudTrial.tsx`):
  - state, use today, when the allowance comes back, the sweep interval, alert frames waiting, whether `GEMINI_API_KEY` is set on the box;
  - Switch on / Switch off, applied at once with no restart;
  - which cameras (none ticked = all), hours, sweep interval, alert reserve, the three models and their limits;
  - the latest 20 descriptions, with the reason when there is no text;
  - a red notice that pictures leave the site unblurred.
- **Signed commands** `GET` and `POST /developer/cloud`. Each save is written to the developer log before it applies. A bad setting is refused and changes nothing. A site admin gets 401/403.
- Saved settings sit in the developer settings, over `engine.yaml`'s `cloud:` block (the seed). The real limits are already in the seed.

16 new tests (`engine/tests/test_cloud_runtime.py`), 118 cloud tests in all.

## Not tried

- **No real Gemini call** and no Jetson run yet. That is the next step, below.
- The new console section has been type-checked, not looked at in a browser.
- No alert producer sends frames yet (phase 3).

## Check results

- `python -m pyflakes engine/vg engine/tools engine/tests`: clean.
- `cd web; npx tsc -b --force`: clean.
- Full suite: 3,656 collected; the same 22 environment failures as in phase 1 (no `ultralytics`/`loiterwatch`/H.264 in this container), nothing new.
- `python tools/check_parity.py` **already failed before this change** (`services/remoteTiles.ts` differs between web and mobile). Not touched here.

## The first real run, on the Jetson (owner)

1. On the Jetson: pull branch `037-free-cloud-trial`.
2. Put the key in `engine/.env`: `GEMINI_API_KEY=...` (never in `engine.yaml`, never in chat).
3. `pip show google-genai`. If it is missing: `pip install google-genai`.
4. Start the engine: `./launch.sh`.
5. On your PC, developer console → the Jetson → **Cloud trial**. It should say *GEMINI_API_KEY: Set*. Tick the corridor camera only → **Save** → **Switch on**.
6. Between 07:00 and 19:00 Cairo, wait up to 10 minutes: a line should appear under *Latest descriptions*, with the model name.
7. Pull the network cable for 15 minutes: the state should say *Cloud unreachable since HH:MM*; the corridor's own alerts keep working. Plug it back: the state goes back to *On*.
8. Send back: a screenshot of the Cloud trial section, or the first description and the state line. If something fails, the state line and `~/.local/state/visionguard/engine.log` lines with `cloud`.

**Consent:** if the corridor is in a real nursery, its written consent comes before step 5 (P37-FR-014).
