# Eye-test guide: VisionGuard as a client, on this PC and on your phone

Written 29 Nov 2026 for Mohamed. Plain steps, in the order to do them. Each step says **what you
should see**. If you see something else, stop and tell me which step and what you saw.

**What is real today and what is not** (so you know what you are testing)

| Part | State |
|---|---|
| Console and phone app on this PC | Built. Part 1 and 2. |
| Reaching your site from outside through the relay (spec 020) | Built and tested by a script on this PC. **Never yet seen by eye in a browser, never yet on a phone.** Parts 3 and 4. |
| Apps installed from vision-guard.org | **Not published yet.** Needs your go-ahead (Part 3, step 3.2). |
| Website sign-in, box list, offline alerts (spec 033) | **Planned, not built.** Part 5 is the checklist to run once it is built. |

---

## Part 1 — The console on this PC (the site's own network)

Needs nothing outside. Do this first.

1. Close anything old: `.\dev.ps1 down`
   ```powershell
   cd E:\VisionGuard
   .\dev.ps1 down
   ```
2. Start with the recorded clip (always the same, so you can compare):
   ```powershell
   .\launch.ps1 -Clip
   ```
   Or double-click the **VisionGuard** desktop icon. A window opens when the engine answers.
   **You should see**: the console, signed out, asking for an account.
3. If this is the first time on this PC, you need an account before anyone can sign in:
   create the first one as the owner of this test (see `STATUS.md`, "Create the first account
   before starting the engine"). Sign in.
4. Walk through, looking for **honest words** on every page:
   - **Home**: real numbers, or "No cameras" with a reason. Never a made-up figure.
   - **Cameras**: the clip plays and says LIVE; stop the engine's feed and it must say it is
     stale, not LIVE.
   - **System Health** (top bar, camera line): every subsystem has a state and a reason.
     **Remote access** says *Not set up* for now.
   - **Plan** (the Free/Pro chip): serial, end date, camera places.
5. Now the same with your own webcam for the final look: stop (`.\dev.ps1 down`), run
   `.\launch.ps1` with no flag. **You should see** your face boxed and, if enrolled, named in
   green; a person unknown in amber.

## Part 2 — The phone app on this PC (to see how it will look)

```powershell
.\dev.ps1 down
.\launch.ps1 -Mobile
```
**You should see**: a tab with the phone app on `localhost:5174`. In the browser press `F12`,
then the phone icon (device toolbar) and pick a phone size. Check: Home, an alert, a camera,
Plan. This is only the picture of the app. The real phone test is Part 4.

---

## Part 3 — Outside the site: the relay, on this PC

This is what your customer will do from home. Cost: nothing, no card.

### 3.1 Turn the relay on (about 15 minutes)

You already have zrok signed in on this PC (`~/.zrok2` exists). If `zrok2` is not found, install
it from the zrok download page for Windows first.

1. Pick a name: lower-case letters and digits, e.g. `vgtest1`. Reserve it:
   ```powershell
   zrok2 create name vgtest1
   ```
2. In `engine\engine.yaml`, under `remote:` set:
   - `enabled: true`
   - `public_url: https://vgtest1.shares.zrok.io`
3. Start VisionGuard (`.\launch.ps1`), then in a **second** window share the relay port:
   ```powershell
   zrok2 share public http://127.0.0.1:8002 -n public:vgtest1 --headless
   ```
4. **You should see**: console → System Health → **Remote access: Connected**, with a time.
   If it says not connected it gives the reason. Check also, in a browser:
   `https://vgtest1.shares.zrok.io/hello` shows a small JSON with `fp`, and
   `https://vgtest1.shares.zrok.io/system/health` shows **404** (nothing else is reachable).

### 3.2 Where the apps come from

The apps must be installed from a secure web address. Two ways:

- **Done (29 Nov 2026): the apps are live on the website**, built from commit `a0e4526`:
  `https://www.vision-guard.org/app/` (phone) and `https://www.vision-guard.org/console/` (PC).
  The bare `vision-guard.org` redirects to `www`, so the engine's `remote.app_origin` must be
  **`https://www.vision-guard.org`** (changed in `engine.yaml` and the default; with the bare
  name the browser would block the relay calls). Nothing to set up here.

### 3.3 Open the site as a customer would (PC)

1. In the console: **Settings → Remote access**. Copy the **PC link**.
2. Open that link in **Edge or Chrome** (use a private window so it is a clean "stranger").
   **You should see**: the app asks to connect, then shows **sign-in**. Nothing of the site
   before you sign in.
3. Sign in with a normal account. Click **Install** in the address bar. Open VisionGuard from
   its icon.
4. **Wrong link test**: edit one character of the `fp` in the link and open it.
   **You should see**: "This site's identity could not be confirmed". It must refuse. Never
   click past it.
5. **Camera test**: open Cameras. **You should see** small pictures that say their pace and
   **never LIVE**. Open one: a reduced live view that **pauses after 2 minutes** with
   "Tap to keep watching".
6. **Sign-in rules**: five wrong passwords lock the account; "Sign up" from outside is refused
   ("Sign up on the site network").
7. **Offline**: stop the engine. **You should see** "Site offline since HH:MM" within about
   5 seconds. Start it again: it comes back by itself.

---

## Part 4 — Your phone (Android)

### 4.1 First, the same Wi-Fi (sanity)

Skip if short of time. With the phone on the site's Wi-Fi, the console opens at the PC's
address on port 8000 once you allow it through the firewall. This only proves the phone can
reach the PC. It cannot install the app (no secure address).

### 4.2 The real test: mobile data, Wi-Fi off

1. Switch **Wi-Fi off**. You are now "outside the site".
2. In the console copy the **phone link** (Settings → Remote access) and send it to yourself on
   WhatsApp. Open it in **Chrome** on the phone.
3. **You should see**: connects, then the sign-in page. Sign in.
4. Tap **Install / Add to Home screen**. Open VisionGuard from the icon (it opens full screen,
   no browser bar).
5. Walk through, by eye: Home, an alert, a camera tile, **Plan**, Ask. Switch to Arabic if you
   want it: Arabic is **not yet checked by eye** (your notes say so).
6. **Notifications** (needs keys made once): on the PC run
   ```powershell
   python engine\tools\make_vapid_keys.py
   ```
   restart VisionGuard, turn notifications on in the phone app, then in console →
   Settings → Alerts switch this phone on for the kinds you want. Cause an alert (walk into a
   zone, or use the clip). **You should see** a notification within about 30 seconds; tapping
   it opens that entry.
7. **Lost phone**: in console → Users, disable your own test account. **You should see** the
   phone refused at its next action, with a plain reason.
8. **Free limit**: live views from outside stop when about 3.5 GB (that is the daily budget)
   is used. System Health shows today's use. Alerts and clips keep working.

---

## Part 5 — After spec 033 is built: website, box list, alerts

Do this part only once the directory is built. It is the quickstart in `quickstart.md`, in
eye-test form.

1. **Owner list**: sign in to the directory as owner. **You should see** every box with
   Online or Offline, version, licence end date, cameras down. Switch off a box's network:
   after 5 minutes it says **Offline since HH:MM** and the numbers say "as of HH:MM".
2. **Alert**: one email to you and one to each person marked "gets alerts". One "back online"
   when it returns. Never two "down" for one outage.
3. **Customer**: sign in on vision-guard.org as a customer. **You should see** only that
   customer's sites. Tap **Open** on an online site: the console opens, signed in, no second
   password. A customer with no account on that box is refused with a plain reason.
4. **No internet at the site**: cameras, recording, alerts and on-site sign-in keep working.
5. **Look at what the box sends**: it contains no picture, name, plate or event.

---

## What is still missing (so "ready to sell" is judged honestly)

- Spec 033 is only planned.
- Relay never seen by eye on a real phone; apps not yet on vision-guard.org; no iPhone app.
- Where the directory runs is undecided (needs a public address).
- Arabic on the phone, zone/station save and plate import were never checked by eye.
- The Jetson reached over SSH is a test bench only; the production Jetson was last at
  `b322f8e`, so it does not yet carry spec 032 or 033.
- Known failures from before: 2 engine tests and 37 stations teardown errors; 7 format checks.
