# Feature Specification: Remote access through a relay

**Feature Branch**: `remote-access` (spec directory `020-private-remote-access`)
**Created**: 17 Oct 2026 · **Revised**: 25 Nov 2026
**Status**: Draft, revised; planned 25 Nov 2026 on branch `020-remote-relay` (from
`console-v2-jetson`). The 17 Oct version (a private VPN, NetBird) was built on branch
`claude/remote-access-020-eb54ac`, which stays as history; the pieces that still fit are
ported (see [plan.md](plan.md)).
**Input**: Owner, 25 Nov 2026: the phone app is the console's full version, usable from
anywhere; one site now, more later; free with no card; the site's internet used as little as
possible — video only while someone watches.

**Settled with Mohamed on 25 Nov 2026** (replaces the 17 Oct decisions 1, 5 and 8)

1. The site computer keeps one small **outgoing** link to a free relay service. Phones and PCs
   reach the site through the relay's fixed web address. No VPN app on any phone, no device
   enrolment, no open port on the site's router.
2. No bank or credit card at sign-up, ever (unchanged).
3. One site now. Each later site gets its own address on the same relay account.
4. Away from the site the phone does everything the console does, plus alerts with ~10-second
   clips. Clips stay on the site computer and leave it only when someone taps them.
5. Accounts are the site's own accounts. A shared cloud list of accounts across sites waits for
   the second site.
6. Live video from outside stops after 2 minutes unless the viewer taps to continue, and each
   site has a traffic budget. When it is used up the phone says so plainly; alerts and clips
   keep working.
7. When the site cannot be reached, the phone says since when, and the site's administrators
   are told even though the site itself is down.
8. The owner opens the site with an ordinary administrator account. His visits are recorded
   like anyone's sign-in, nothing more.
9. The apps are published on **our own website** and installed from there (an Install
   button, Android and PC). The relay carries **data only** between the site and the apps;
   it never delivers the app itself.
10. Everything that crosses the relay is **locked by our own encryption** between the site
    computer and the app, so the relay company cannot read pictures, records or passwords
    even though it handles the connection.
11. Android and PC only for now; iPhone later.

Chosen service (see [research.md](research.md), 25 Nov section): zrok.io free plan, with a
free outside watcher for "site offline". This is a plan decision, not a requirement.

## Why this feature *(mandatory)*

Today VisionGuard opens only on the site's own network. The owner and operators also need it
away from the site — to see what an alert was about, watch a camera, enrol a person or read a
report. Customers will not install a VPN app or open router ports, and a rented server costs
money every month. After this feature anyone with a VisionGuard account opens the site's
address on their phone from anywhere, and the site sends almost nothing when nobody is looking.

## User Scenarios & Testing *(mandatory)*

### Primary story

The owner sets the site up once: the site computer joins the relay and gets a fixed web
address. Operators install VisionGuard from our website, open the site link their
administrator sends them once, and sign in with their own VisionGuard account. A notification says "Possible knife — Gate 2 — 14:05"; tapping it opens
that entry and its clip. They can open a camera live for 2 minutes at a time, enrol a person,
or ask a question, exactly as on the console. When a phone is lost, an administrator disables
that account and the phone loses access at once.

**Acceptance scenarios**

*Reaching the site*

1. **Given** a phone on mobile data with Wi-Fi off and VisionGuard installed from our
   website and paired with the site's link, **When** the operator opens it, **Then** it
   connects to the site and asks them to sign in.
2. **Given** a person without an account, **When** they open the address, **Then** they get
   only the sign-in page; self sign-up is refused from outside with "Sign up on the site
   network".
3. **Given** an office PC on the site network, **When** it opens the site computer's LAN
   address, **Then** everything works as today, with no internet and no relay in the path.

*When something breaks*

4. **Given** the site internet is unplugged, **When** someone on site uses the console,
   **Then** detection, recording and the LAN console carry on; only remote access stops.
5. **Given** the site internet or power comes back, **When** nobody touches the site computer,
   **Then** remote access works again within 5 minutes, at the same address.
6. **Given** the site cannot be reached, **When** an operator opens the app, **Then** it says
   "Site offline since 14:32" — never yesterday's pages shown as current — and within 15
   minutes of the site going offline the site's administrators have been told by email.
7. **Given** the relay service itself is down, **When** anyone on site uses the console,
   **Then** nothing on site changes; System Health says remote access is not connected, with
   the reason.

*Video from outside*

8. **Given** an operator outside, **When** they open the cameras page, **Then** tiles show
   pictures refreshed at a labelled pace, never "LIVE", and a slowed refresh is never shown as
   a broken camera.
9. **Given** an operator outside opens a live view, **When** 2 minutes pass, **Then** it pauses
   with "Tap to keep watching"; nothing is sent while it is paused.
10. **Given** the site's traffic budget is used up, **When** an operator opens a live view,
    **Then** it says plainly that live video from outside is used up until a stated time;
    alerts, snapshots and clips still work.
11. **Given** an alert with a clip, **When** the operator taps it, **Then** the clip is fetched
    from the site and plays in full.
12. **Given** nobody has the app open, **When** an hour passes, **Then** the site has sent only
    its small keep-alive link traffic and alerts — no pictures.

*Security*

13. **Given** any account, **When** someone types a wrong password 5 times within 15 minutes,
    **Then** the account is locked for 15 minutes as in the 17 Oct version (P10-FR-118).
14. **Given** a request for any camera picture, stream, snapshot or clip with no session,
    **When** it reaches the site from the LAN or through the relay, **Then** it is refused.
15. **Given** a sign-in through the relay, **When** an administrator opens the audit, **Then**
    the entry says it came from outside, through the relay.

*Alerts on the phone*

16. **Given** an administrator has switched on phone notifications for knife alerts and for
    this phone, **When** a knife is seen and the phone is locked with the app closed, **Then**
    a notification arrives within 30 seconds saying "Possible knife", the camera and the site
    time, and nothing else. Tapping it opens that entry.
17. **Given** a notification could not be delivered, **When** an administrator opens the alert
    delivery log, **Then** the failure and its reason are listed.

*Truthful status*

18. **Given** System Health, **When** anyone opens it, **Then** it shows remote access as not
    set up, connected, or not connected (with the reason), with the time it was checked, and
    today's remote traffic against the budget.

### Edge cases

- **Relay warning page**: the free relay shows browsers a warning page; the app's own calls
  must pass it without anyone clicking anything.
- **Wrong or changed site key**: an app whose link's fingerprint does not match what answers
  at the relay address refuses to connect and says the site's identity could not be
  confirmed — never "offline".
- **Relay limits**: the free relay refuses bursts of requests (25 a second per site on
  average, 6.66 a second per visitor's address). Many tiles must never mean many requests a
  second.
- **Relay switches the address off** when its daily traffic limit is passed. The site's own
  budget must stop live video well before that, so alerts and clips keep working.
- **Phone on the site Wi-Fi** using the relay address: it counts as outside. The LAN address
  gives full video.
- **The relay changes or ends its free plan**: everything on site keeps working; remote access
  stops until a fallback in [research.md](research.md) is set up (the same relay software on
  a rented server).
- **Two sites, one person**: one account per site for now; the app opens one site at a time.

## Requirements *(mandatory)*

Numbering continues the 17 Oct version. Requirements not listed here are **removed** with the
VPN: P10-FR-101, -104, -105, -106, -107, -108, -109, -110 (replaced by -126…-130 below) and
P10-FR-121's "private network" wording.

### Reaching the site

- **P10-FR-126**: From outside the site network, the console and the phone app MUST reach the
  site at one fixed HTTPS address through a relay, using only an outgoing link from the site
  computer. No open port on the site's router.
- **P10-FR-134**: Everything the apps and the site exchange through the relay MUST be locked
  between the site computer and the app, so that the relay sees only unreadable data:
  pictures, records, alerts, passwords and session tokens included. Only an app holding the
  site's key fingerprint (from the site's link) can open a connection; an impostor in the
  middle MUST be refused, and a recorded message replayed later MUST be refused. Standard,
  published methods only — nothing invented.
- **P10-FR-135**: The phone app and the console MUST be published on our own website and
  installable from it on Android and PC. The relay MUST NOT serve any part of the apps. An
  app learns a site from a link the site's administrator shares (the relay address and the
  site's key fingerprint), once.
- **P10-FR-127**: The relay link MUST start with the site computer, rejoin by itself after a
  reboot, power cut or internet loss, keep the same address, and need nobody to sign in.
- **P10-FR-102** (kept): on the site network the console MUST work at the LAN address with
  neither the internet nor the relay in the path.
- **P10-FR-103** (kept): losing the internet or the relay MUST NOT affect anything that works
  on site.
- **P10-FR-128**: When nobody is using the app from outside, the site MUST send nothing but the
  relay's keep-alive traffic and notifications.
- **P10-FR-129**: What the relay can see MUST be written in the owner checklist: the relay
  ends its own HTTPS (its maintainer says so), so it sees the site's address, message sizes
  and times — and, because of P10-FR-134, nothing readable inside them.
- **P10-FR-130**: When the site has not answered for 10 minutes, the site's administrators
  MUST be told by email by a watcher outside the site, and told again when it is back.

### Installing as an app

- **P10-FR-111** (kept): the phone app and the console MUST be installable from our website
  on Android and on PC (Chrome, Edge), with a name, an icon and their own window.
- **P10-FR-112** (kept): the installed apps MUST NOT keep pages or data to show when the site
  cannot be reached. They MUST say plainly that the site cannot be reached, with the time it
  was last reached, without guessing the cause.
- **P10-FR-125** (kept): when an open app loses the site, camera tiles MUST stop showing their
  refresh pace and show the time of their last picture, and the page MUST say it cannot reach
  the site.

### Video from outside

- **P10-FR-113** (changed): requests that came through the relay MUST count as remote. The site
  computer decides this from how the request arrived, and a device MUST NOT be able to fake it.
- **P10-FR-114** (kept, defaults as raised on 20 Oct): remote camera tiles are pictures
  refreshed about every 0.5 seconds, labelled with that pace and never as LIVE; a live view is
  reduced in size and rate (default 720 pixels wide, 10 pictures a second) and marked as
  reduced. A refresh the site slows down MUST NOT be shown as a camera fault.
- **P10-FR-115** (kept): a remote account MUST have at most 2 live views open at once
  (default). A third MUST be refused with a plain reason. A live view whose viewer has
  vanished MUST free its place within 15 seconds.
- **P10-FR-116** (kept): the remote limits MUST be read from the site's configuration with the
  defaults above, never fixed in code.
- **P10-FR-117** (kept): event snapshots and clips MUST be delivered in full to remote users.
  Nothing MUST change for requests from site-network addresses.
- **P10-FR-131**: A remote live view MUST pause after 2 minutes (configurable) until the viewer
  asks to continue, and send nothing while paused.
- **P10-FR-132**: The site MUST keep a daily remote traffic budget (configurable, default below
  the relay's own daily limit). When it is used up, new remote live views MUST be refused with
  the time it resets; alerts, snapshots and clips MUST still work.
- **P10-FR-133**: The remote camera pages MUST stay within the relay's request limits however
  many tiles are shown.

### Security

- **P10-FR-118** (kept): sign-in MUST lock an account after 5 failed attempts within 15
  minutes, for 15 minutes. The count is per account, with the email matched exactly as sign-in
  matches it (spaces and capitals ignored), and is not per address. While locked, the right
  password is refused, and more attempts do not extend the lock. The person MUST be told it is
  locked and until when. Locks and unlocks MUST be audited with the address of the attempts.
  An administrator MUST be able to lift a lock, and so must the owner at the site computer
  itself. One address failing on many accounts MUST be slowed down as well.
- **P10-FR-119** (kept): every camera picture, stream, snapshot and clip request MUST require a
  session, from the LAN and from outside. An automated test MUST prove it for every such
  route, so a new route without it fails the test.
- **P10-FR-120** (kept): the session cookie MUST be marked secure (HTTPS only) when served
  through the relay.
- **P10-FR-124** (kept): self sign-up MUST be refused for requests from outside the site
  network, with a plain reason. On the site network it MUST work as today.
- **P10-FR-121** (changed): sign-in audit entries MUST record whether the request came from the
  site network or through the relay, decided by the site computer.

### Status

- **P10-FR-122** (changed): System Health MUST show remote access as *not set up*, *connected*
  or *not connected* with the reason and the time checked, plus today's remote traffic against
  the budget. It MUST stay a normal answer when the relay client is missing or broken.

### Notifications

- **P9-FR-101** (kept): a person MUST be able to turn on notifications in the installed phone
  app on each of their devices, and receive alerts while the phone is locked and the app is
  closed.
- **P9-FR-102** (kept): a notification MUST carry only the kind of event, the camera name and
  the site time. Its title MUST say what is actually known: "Possible knife" until a person
  has confirmed it, "Knife confirmed" or "False alarm" after. No person's name, no face, no
  picture, no plate text and no reviewer's name.
- **P9-FR-103** (changed): tapping a notification MUST open the app on that event, loaded
  through the relay with the person's session.
- **P9-FR-104** (kept): notification content MUST be encrypted end to end to the phone, so the
  push service carrying it cannot read it. No account with Google or any other company may be
  needed to send them.
- **P9-FR-105** (kept): phone notifications MUST be a separate switch per alert kind next to
  email, off on a fresh install. A newly registered phone MUST receive nothing until an
  administrator switches it on, as with a new email recipient (spec 013). A phone's
  notifications MUST stop when its owner's account is disabled or deleted, or when the person
  turns them off.
- **P9-FR-106** (kept): a failed notification MUST be recorded in the alert delivery log with
  its reason, never dropped silently.
- **P9-FR-107** (kept): email MUST stay optional per site.
- **P9-FR-108** (kept): the site computer MUST send notifications only to known push services
  over HTTPS, never to an address a user typed or to anything on the site network.
- **P9-FR-109** (kept): an administrator MUST be able to see every person's registered phones
  and remove any one of them.

### Owner's instructions

- **P10-FR-123** (changed): the owner checklist MUST cover, in numbered plain steps with times:
  join the site computer to the relay, reserve its address, set up the outside watcher, add the
  app to an Android and an iPhone home screen, switch on notifications, and what the relay and
  the push services can see.

### Depends on (built elsewhere, needed first)

| Needed from | What |
|---|---|
| Spec 016 | The site computer starts VisionGuard with nobody signed in, and serves both apps itself |
| Spec 016 P10-FR-009 | The password-free developer sign-in is gone |
| Spec 016 P10-FR-014, -016 | An administrator can disable an account, and its sessions stop at once |
| Spec 018 | The audit is saved and sign-ins are audited |
| Spec 013 | Alert rules, recipients and the delivery log the notification channel joins |

## Success Criteria *(mandatory)*

- **SC-101**: A paired phone on mobile data, Wi-Fi off, shows the sign-in page within 10
  seconds of opening the app.
- **SC-103** (kept): with the site internet unplugged, an office PC uses the console normally
  and new events keep being saved.
- **SC-104** (kept): after the internet or power comes back, remote access works within 5
  minutes at the same address, without anyone touching the site computer.
- **SC-106** (kept): one remote live view uses no more than 3 Mbit/s and a page of twelve
  remote tiles no more than 2 Mbit/s.
- **SC-107** (kept): a knife alert reaches a locked phone within 30 seconds, titled "Possible
  knife", with no name, face, picture or plate.
- **SC-109** (kept): the sixth sign-in attempt after 5 wrong passwords is refused, even with
  the right password, until 15 minutes have passed or an administrator lifts the lock.
- **SC-110** (kept): from outside, 0 of the attempts to self-sign-up succeed; on the site
  network, sign-up works as before.
- **SC-111** (kept): on a phone over mobile data with good signal, the remote live view is no
  more than 1.5 seconds behind the camera, and a remote tile's picture is never more than 1.5
  seconds old while its label says "every 0.5 s". Measured by pointing a camera at a running
  clock.
- **SC-112**: With no app open from outside for one hour, the site's upload is under 5 MB.
- **SC-113**: The administrators get the "site offline" email within 15 minutes of the site's
  internet being unplugged.
- **SC-114**: A remote live view left open stops sending after 2 minutes, measured on the site's
  traffic counter.
- **SC-115**: Remote access costs 0 EGP a month and no card was entered anywhere.
- **SC-116**: A recording of the traffic the site sends to the relay while a person signs in,
  opens a camera and plays a clip contains no readable password, token, picture or record.
- **SC-117**: An app given a link with a wrong fingerprint connects 0 times.

## Out of scope

- iPhone (owner decision 11).
- Downloadable .apk / .exe files; the website's Install button is the way to get the apps.
- A shared cloud list of accounts across sites, and one screen for several sites (waits for
  site 2).
- Paid plans, and running our own relay server (the fallback, see research).
- A 6-digit sign-in code.
- App-store apps.
- A screen for editing the remote limits or the traffic budget.
- Camera sub-streams (unchanged reasoning from the 17 Oct version).

## Constitution check *(mandatory)*

- **I. Real-time camera experience**: remote tiles are labelled with their pace, never LIVE;
  paused and budget-exhausted live views say so; the LAN is untouched.
- **III. Truthful data**: "Site offline since …", the traffic budget and System Health show what
  is real, with times; a failed notification is logged; "Possible knife" until confirmed.
- **IV. Security and privacy**: the sign-in page is now reachable from the internet, so
  protection rests on passwords, lockout, sign-up refused from outside, a session on every
  media route. Everything through the relay is locked between site and app (P10-FR-134), and
  the app itself comes from our website, never from the relay (P10-FR-135). Whoever controls
  our website controls the app — that trust stays with the owner.
- **AGENTS rules**: 4 (nothing untrue), 7 (System Health stays a 200), 8 (a broken relay link
  shows in the UI), 9 (needs no feature switched on), 10 (unconfirmed knife never shown as
  confirmed), 11 (audit written before the result).

## Assumptions

- The site computer has internet. Without it, everything on site still works.
- The relay's free limits (5 GB a day, 25 requests a second per site) are enough for one site
  whose people mostly read alerts and watch short clips; the budget default is set below them.
- Lockout numbers and remote video defaults stay as in the 17 Oct version, changeable by the
  owner.
- The once-a-week relay warning page is acceptable; paying or self-hosting removes it.
- The free outside watcher alerts by email and its own app only; sending the "offline" alert
  into the VisionGuard app itself needs its paid webhook, so it is not required here.
