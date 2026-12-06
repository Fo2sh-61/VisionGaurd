# Owner checklist: remote access through the relay

Plain steps for Mohamed. Times are rough, for a first go. Nothing here needs a
card, and nothing opens a port on the site's router.

## A. Once per site — on the Jetson (about 30 minutes)

1. **VisionGuard runs as a service.** On the Jetson, in `~/visionguard`:
   `tools/install-service.sh` (asks for sudo). It now starts at boot with
   nobody signed in. The desktop icon only opens the window. (5 min)
2. **A Cloudflare Tunnel for the site.** Since 6 Dec 2026 the relay is a
   Cloudflare Tunnel on our own domain (vision-guard.org's DNS is on Cloudflare,
   free plan). In the Cloudflare dashboard: Networking → Tunnels → Create
   Tunnel, name it `<site>-jetson`, pick Debian / arm64. Install `cloudflared`
   on the Jetson from Cloudflare's package source, then run the
   `sudo cloudflared service install <token>` line the page shows — the token
   is a secret: paste it on the Jetson, never into a chat. The service starts
   at boot and restarts itself. (10 min)
3. **Its address.** In the tunnel: Routes → Add route → Published application,
   subdomain `<site>` (lower-case letters and digits), domain
   `vision-guard.org`, service URL `http://127.0.0.1:8002`. (2 min)
4. **Tell VisionGuard.** In `engine/engine.yaml` under `remote:` set
   `enabled: true` and `public_url: https://<site>.vision-guard.org`, then
   `sudo systemctl restart visionguard`. (5 min)

   *Why not zrok any more:* after a power cut the dead zrok share kept holding
   the site's name, the new one was refused, and ten-second retries got the
   whole zrok account answered "busy" for hours (IBCC, 5–6 Dec 2026). If zrok
   is ever needed again as a fallback, use `deploy/linux/vg-relay.service`,
   which releases a leftover share before starting and retries once a minute.
5. **Check.** Console → System Health → Remote access says **Connected**, with
   the time it was checked. If it says not connected, it gives the reason. (2 min)
5a. **Notification keys, once.** `.venv/bin/python engine/tools/make_vapid_keys.py`
   adds the site's three `VG_VAPID_*` lines to `.env`, then
   `sudo systemctl restart visionguard`. Keep `.env` in the backup: losing it
   means every phone has to turn notifications on again. Until this is done the
   phone's notification switch says notifications are not set up, and why. (3 min)

## B. Once per site — the outside watcher (about 10 minutes)

6. At uptimerobot.com, sign up free (no card). Add a monitor on
   `https://<name>.shares.zrok.io/hello` with the header
   `skip_zrok_interstitial: 1`, expecting the site's fingerprint (from
   Settings → Remote access). Alert by email to the site's administrators.
   If the free plan will not take the header, use healthchecks.io instead
   (free, the Jetson pings it each minute) — quickstart Q6. (10 min)

## C. For each person (about 5 minutes each)

7. **Send the link.** Console → Settings → Remote access → copy the phone link
   (or the PC link) and send it to the person, e.g. on WhatsApp. It is not
   secret: without an account it opens only the sign-in page.
8. **Install.** The person opens the link in Chrome on Android (or Chrome/Edge
   on a PC), taps **Install**, then opens VisionGuard from its icon. If it says
   "This site's identity could not be confirmed", the link is wrong or old —
   send a fresh one; never ignore it.
9. **Sign in** with their own VisionGuard account. They stay signed in; after
   12 hours without use they are asked again.
10. **Notifications.** In the app, the person turns on notifications for this
    phone. Then an administrator switches that phone on, per alert kind, in
    Settings → Alerts. Until then it receives nothing.

## D. When something changes

11. **A lost phone:** disable that person's account (Users). The phone loses
    access at its next request. Remove the phone under their notifications.
12. **A new person:** steps 7–10.
13. **A second site:** sections A–B on that site's Jetson with its own name;
    the same zrok account covers it (25 devices, 50 shares free).
14. **The free limit:** System Health shows today's relay traffic against the
    budget (3.5 GB a day of zrok's 5 GB). When it is used up, live views from
    outside stop until the time shown; alerts, pictures and clips keep working.
    If it happens often, move the relay to our own small server (about 246 EGP
    a month) — the sites change only their address.

## What each outside service can see

| Service | Sees | Cannot see |
|---|---|---|
| **zrok.io (the relay)** | The site's address name, when and how much is sent | Pictures, records, alerts, passwords, sign-ins: all are locked between the Jetson and the app (spec P10-FR-134). zrok ends its own HTTPS, so without our locking it could read everything — that is why it exists |
| **Push services** (Google for Chrome, Microsoft for Edge) | That a notification was sent to a phone | Its text: notifications are encrypted for the phone (Web Push standard) |
| **Our website (vision-guard.org)** | Who downloads the app | Anything from a site — but whoever controls the website controls the app, so keep the GitHub account behind it safe |
| **UptimeRobot** | Whether the site answers, and its fingerprint | Anything else |
