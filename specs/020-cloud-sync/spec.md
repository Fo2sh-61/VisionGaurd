# Feature Specification: Cloud link and remote phone access

**Feature Branch**: `020-cloud-sync`
**Created**: 23 Nov 2026
**Status**: Draft — needs the constitution amendment in `amendment-proposal.md` approved first
**Input**: Owner brief "VisionGuard — Cloud Communication Backend & Real-Time Mobile
Synchronization", narrowed by the owner's answers on 23 Nov 2026 (recorded under Assumptions).
This opens a new phase, **P14 — Remote access**, in `docs/PLAN.md`.

## Why this feature *(mandatory)*

Today the phone app works only on the school's own network. A principal at home, or a guard
on mobile data, cannot see a knife alert, decide it, or look at a camera. Alerts reach people
only as email. The owner also needs to run many schools, each with its own staff, from one place.
This feature gives every authorised phone the full product from anywhere. Video and analytics
stay on each site's machine, and each customer sees only their own sites.

## User Scenarios & Testing *(mandatory)*

### Primary story

A site's machine (an NVIDIA Jetson Orin) keeps doing all detection locally and keeps one
outgoing connection to a central service. It needs no open ports and no public address. When something
happens — a knife, a restricted-zone entry, a gate alert, a camera going dark, the noon
report — every authorised phone is told within seconds: live if the app is open, by a
notification if not. The user opens it and sees the event, plays its clip, and can act on it,
for example by pressing Confirm or False alarm on a knife. They can also open a live camera.
On the school Wi-Fi the phone talks to the site directly; elsewhere it goes through the
central service, and the user does the same things either way.

**Acceptance scenarios**

1. **Given** a site behind an ordinary router with no port forwarding, **When** its machine
   starts, **Then** it appears online in the central service within 30 seconds.
2. **Given** two signed-in phones for the same site, one open and one in a pocket, **When** a
   knife entry opens, **Then** the open phone shows it without a refresh and the other gets a
   notification. The notification is in each user's own language and marked "awaiting review —
   not yet confirmed by a person".
3. **Given** a phone on mobile data, **When** the user opens that event and presses Play,
   **Then** the clip plays from the site, and nothing is kept in the central service afterwards.
4. **Given** a phone on mobile data, **When** the user presses False alarm, **Then** the
   verdict is recorded on the site against that user, audited first, and every other phone
   gets the verdict message.
5. **Given** a user of customer A, **When** they ask for any event, clip, camera or account
   of customer B by any means, **Then** they are refused and the attempt is audited.
6. **Given** the site's internet is down for an hour while events happen, **When** it
   returns, **Then** every event from that hour reaches the central service exactly once, in
   order, and phones that were offline catch up when they next open.
7. **Given** the internet is down, **When** a guard on the school Wi-Fi signs in, **Then** they
   can sign in with their usual account and use the app on site.
8. **Given** the platform owner, **When** they open the admin view, **Then** they see every
   customer, site and account; a customer admin sees and manages only their own.

### Edge cases

- Site offline: its events stay listed. Clips and live video say "site offline since HH:MM"
  rather than spinning or failing silently. The site's last-seen time is shown.
- A site machine restarts mid-upload: nothing is lost and nothing is duplicated.
- More remote live viewers than the site's limit: the extra viewer is told the limit is
  reached and who is watching, never handed a frozen picture.
- A clip deleted by the site's retention rule: the event stays and says "clip expired on DATE".
- A user removed or a phone reported lost: access ends within one minute everywhere,
  including the copy on the site machine once it is reachable.
- A user limited to some cameras: events, clips and live video from other cameras are absent,
  not blurred, and the counts say they are partial.
- The phone switches from Wi-Fi to mobile data mid-session: it carries on without a new sign-in.
- Notification permission refused on the phone: the app says notifications are off and how
  to turn them on. It never implies they are working.
- Clock drift between site and central service: times shown are the site's event times.

## Requirements *(mandatory)*

**Site link**

- **P14-FR-001**: Each site MUST connect out to the central service on the standard secure web
  port only, and MUST need no inbound connection, port forwarding or public address.
- **P14-FR-002**: Each site MUST have its own revocable identity. Revoking it MUST cut the
  site off within one minute.
- **P14-FR-003**: The link MUST report health (heartbeat) and reconnect by itself with growing
  waits after any interruption. Online/offline per site MUST be visible to the owner and to
  that customer's admins.
- **P14-FR-004**: The link MUST never slow, pause or stop detection, recording or local alerts.
  With the central service unreachable, the site MUST work on site exactly as it does today.

**Events**

- **P14-FR-010**: Every event VisionGuard produces for any notification channel today, and any
  added later, MUST also go to the central service. This covers knife entries and verdicts,
  restricted-zone entries, gate alerts, cameras going dark and coming back, and the noon
  attendance report.
- **P14-FR-011**: Events MUST be kept on the site until the central service confirms receipt.
  They MUST survive restarts, MUST arrive in order, and MUST never be counted twice.
- **P14-FR-012**: The central service MUST keep event details only — what, where, when, how
  sure, review state. It MUST NOT keep video, photographs, face data, or the names of
  students.
- **P14-FR-013**: Phones MUST be able to fetch the events they missed since they last looked,
  page by page.

**Remote use**

- **P14-FR-020**: Through the central service, an authorised phone MUST be able to do
  everything it can do on the school network. Every request MUST be checked against that user's
  role and camera limits on the central service, and checked again on the site.
- **P14-FR-021**: Clips and photographs MUST stay on the site machine. Remote playback MUST be
  passed through on request and MUST NOT be stored by the central service. Seeking within a
  clip MUST work.
- **P14-FR-022**: Remote live video MUST be reduced, by default to about 640 px wide at 5–10
  frames a second. It MUST be limited per site, by default to 4 remote viewers at once, and
  MUST stop the moment nobody is watching. Each site's limits MUST be adjustable.
- **P14-FR-023**: On the school network the phone MUST use the site directly. Elsewhere it MUST
  use the central service, without the user choosing.
- **P14-FR-024**: Clip retention MUST be set per site, default 30 days. When a clip expires the
  event MUST remain and say so.

**Accounts and access**

- **P14-FR-030**: Accounts MUST live in the central service in four levels: platform owner,
  customer, site, and user. A user MAY hold different roles at different sites of the same
  customer, and MAY be limited to chosen cameras.
- **P14-FR-031**: The platform owner MUST be able to see and manage all customers, sites and
  accounts. A customer admin MUST be able to see and manage only their own. Every change MUST
  be audited before it takes effect.
- **P14-FR-032**: Each site MUST keep an up-to-date copy of its own accounts, so on-site
  sign-in works with the internet down. Removals MUST reach the site as soon as it is
  reachable.
- **P14-FR-033**: No request MUST be trusted for the site, camera or user it names. Access MUST
  be decided from the signed-in identity alone. A refusal MUST be audited.
- **P14-FR-034**: Each user MUST be able to see their signed-in phones and sign any of them
  out. Admins MUST be able to do the same for their users.

**Notifications**

- **P14-FR-040**: The installed phone app MUST receive notifications while closed or in the
  background. On iPhone this requires the app to be added to the Home Screen, and the app MUST
  explain that.
- **P14-FR-041**: A notification MUST carry the same facts an alert email carries today and
  nothing more. Tapping it MUST open the event after the app has checked the user's session.
- **P14-FR-042**: A notification MUST be in the user's chosen language. Each user MUST be able
  to switch notification types off. The same event MUST never show twice on one phone.
- **P14-FR-043**: Every notification attempt MUST appear in the existing delivery log
  alongside email, with honest states: queued, sent, failed with reason.

**Operations**

- **P14-FR-050**: System Health on the site MUST show the link's state, last heartbeat, events
  waiting to send, and the oldest waiting event's age. The central service MUST show the same
  for every site, plus phones connected and failed notifications.
- **P14-FR-051**: One event MUST be traceable by its id from detection on the site to delivery
  on each phone.
- **P14-FR-052**: The central service MUST be installable on any ordinary Linux server from one
  package with a written runbook, an example settings file and no secrets in code.

## Success Criteria *(mandatory)*

- **SC-001**: An open phone shows a new event within 3 seconds of the site recording it, 95% of
  the time, on ordinary mobile data.
- **SC-002**: A closed phone shows a notification within 10 seconds, 95% of the time.
- **SC-003**: After a 1-hour internet cut with 300 events, 300 events arrive centrally, none
  duplicated, within 5 minutes of the link returning.
- **SC-004**: Pulling power from the site machine mid-sync loses no event, checked over 20 runs.
- **SC-005**: A remote clip starts playing within 4 seconds on ordinary mobile data.
- **SC-006**: In an automated test, no user of one customer can reach any event, clip, camera
  or account of another, using every endpoint and every guessed id.
- **SC-007**: With the central service switched off, every on-site acceptance test from earlier
  phases still passes.
- **SC-008**: After a full day's use, the central service holds no video or image file.

## Out of scope

- Store apps (Google Play / App Store). The phone app stays an installed home-screen web app.
- Keeping copies of clips or images in the cloud.
- Running any detection in the cloud.
- Choosing, buying or setting up the hosting server and domain. Those happen at deployment.
- Scaling the central service past one server. The design must not block it.
- Billing, customer self-sign-up, and single sign-on with outside identity providers.

## Constitution check *(mandatory)*

- **Principle IV — needs an amendment.** Live video, clips, photographs and enrolment pictures
  of minors will now *pass through* a machine outside the building, though they are never stored
  there. That reverses the plan's "no child's face leaves the building". It is proposed in
  `amendment-proposal.md` and MUST be approved by the owner before any of this is built.
- **Principle III**: Remote screens MUST show the site's real state, or say "site offline"
  with a reason. There MUST be no cached figure presented as current, and no "sent" for a
  notification the courier refused.
- **Rule 10**: Knife entries still wait for a person. A remote verdict is the same human
  decision, recorded under that user.
- **Rule 7 / 8**: A link that is down or failed to start is payload on System Health, never an
  error page, and is shown in the UI.
- **Server-side permissions**: Access is decided on the central service *and* again on the
  site. The phone holds no role.
- **Latency (Principle I)**: Remote live video is honestly reduced and labelled as remote; it
  MUST still be current frames, never a backlog.

## Assumptions

Owner decisions, 23 Nov 2026:
- The site machine is a Jetson Orin running Ubuntu. The Ubuntu engine exists and is treated as
  ready.
- Clips stay on the Jetson. Remote viewing is relayed, never copied. The owner first chose
  "upload all clips", then "keep them on the Jetson". The later answer is used.
- Remote scope is the whole app, including live video and enrolment.
- The central service is packaged to run anywhere. The host and domain are decided at
  deployment, and a free host is acceptable for testing only.
- Accounts follow the four-level model above, and one customer may own several sites.
- Notifications cover every notification type, in each user's own language.

Chosen without being told — challenge any of these:
- Remote enrolment (taking face photos from a phone outside the building) is included,
  because "everything" was asked for. The photos are relayed and stored only on the site.
- A removed user's access ends within one minute. A site that is offline applies the
  removal the moment it reconnects.
- On-site sign-in during an outage uses the last synced copy. A password changed in the cloud
  during the outage takes effect when the link returns.
- Email alerts continue unchanged alongside notifications.
