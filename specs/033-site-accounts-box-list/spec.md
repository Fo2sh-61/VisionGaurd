# Feature Specification: Website sign-in and box list

**Feature Branch**: `033-site-accounts-box-list` (no git branch created yet)
**Created**: 29 Nov 2026
**Status**: Draft. **29-30 Nov 2026: the account, sign-in and Open parts are superseded by spec 035** (one account for the website and every site, on Supabase). The status report, the 5-minute offline rule and the alert email stay and move into 035. The directory program built for this spec is kept in `directory/`, parked.
**Input**: User description: "Customer website account and installer box list. (1) vision-guard.org sign-in: a customer signs in on the website, sees their sites, and one click opens the site's console through the existing relay (spec 020); video and recognition stay on the box and never go to the cloud; the site keeps working with no internet. (2) Publish the phone app and console from vision-guard.org. (3) Box list for the owner and resellers: online/offline, software version, licence status, cameras down. (4) Site-offline alert to owner/reseller and customer when a box stops reporting. Do not change the on-box accounts; the website account must not require the box to be online to sign in."

> Builds on spec 020 (relay) and specs 028/029 (licence). Does not replace either.

## Why this feature *(mandatory)*

Today accounts exist only on each box, so there is no single place to go to. A customer has to
keep a separate site link per site, and the owner cannot see which boxes are up, which are
old, or which licences are about to end — he hears about a dead box from the customer. After
this feature a customer signs in at vision-guard.org and sees their sites; the owner
sees every box on one list and is told when one goes quiet.

## User Scenarios & Testing *(mandatory)*

### Primary story

A customer signs in on vision-guard.org with their own email and password, sees a list of
their sites with "Online" or "Offline since 14:02" beside each, and taps one. The console for
that site opens through the relay, without asking them to sign in again. Separately, the
owner opens a box list that shows every site — online or
offline, software version, licence state, how many cameras are down — and receives a message
within minutes when any box stops reporting. Video, faces and recognition never leave the box.

**Acceptance scenarios**

*Customer sign-in*

1. **Given** a customer with a website account and one or more sites, **When** they sign in
   at vision-guard.org, **Then** they see only their own sites, each marked Online or Offline
   with the time it was last heard from.
2. **Given** an online site, **When** the customer taps it, **Then** the site's console opens
   through the relay and they are signed in as the same person with the role that site gives
   them.
3. **Given** a site whose box is switched off or has no internet, **When** the customer signs
   in on the website, **Then** the sign-in still works, the site shows "Offline since HH:MM",
   and nothing offers to open it as if it were reachable.
4. **Given** a person whose account the site's administrator has disabled or removed, **When**
   they tap that site, **Then** they are refused with a plain reason and nothing of the site
   opens.

*Install*

5. **Given** the customer on an Android phone or a PC, **When** they open the Install page of
   vision-guard.org, **Then** they can install the phone app or the console from there and
   the installed app reaches their sites through the same sign-in.

*Box list*

6. **Given** the owner signed in, **When** he opens the box list, **Then** every box is a row
   with: site name, customer, online or offline (and since when), software version, licence
   state with its end date, and cameras down out of cameras configured.
7. **Given** a customer signed in, **When** they look for the box list, **Then** it is not
   offered and the address is refused; they see only their own sites.
8. **Given** a box that is offline, **When** the list shows it, **Then** its version, licence
   and cameras-down are shown as last known "as of HH:MM", never as current.

*Offline alert*

9. **Given** an online box, **When** it stops reporting for 5 minutes, **Then** the owner
   and the customer's administrators each get one message saying which site and since when.
10. **Given** an offline box that starts reporting again, **When** it is heard from, **Then**
    the same people get one "back online" message and the list shows it online.

### Edge cases

- The website is down or unreachable: every site keeps working on its own network with its
  own accounts, exactly as today.
- A box has never reported (just installed): the list says "Never reported", not "Offline".
- The box's clock is wrong: the "since" time is taken from when the website last heard from
  it, not from the box's own clock.
- A box goes up and down repeatedly: one message when it goes down and one when it returns,
  not one per flap inside the 5 minutes.
- One person with sites at two customers, or two people with the same email: they see only
  the sites they were given.
- A customer is removed from a site: the site disappears from their list at once.
- A box reports nothing about cameras (subsystem not running): cameras-down shows "Unknown"
  with the reason, not zero.

## Requirements *(mandatory)*

- **P0-FR-001**: People MUST be able to sign in on vision-guard.org with an email and
  password, and the sign-in MUST NOT depend on any box being online.
- **P0-FR-002**: A signed-in customer MUST see only the sites they have been given access
  to, each with Online/Offline and the time it was last heard from.
- **P0-FR-003**: Opening a site from the website MUST reach that site's console through the
  existing relay with no second password prompt, and the site MUST still decide what that
  person may do, from its own accounts.
- **P0-FR-004**: Site accounts on the box MUST stay as they are: signing in on the site's own
  network MUST work with no internet and no website account.
- **P0-FR-005**: Only status information MAY be sent to the website by a box: site name,
  software version, licence state and end date, cameras configured and cameras down, and the
  time of the report. Video, pictures, names of people, plates, recognition results and
  events MUST NOT be sent.
- **P0-FR-006**: The website MUST provide an Install page for the phone app and the console
  (Android and PC), as already decided in spec 020. iPhone is not included.
- **P0-FR-007**: The owner MUST be able to see a list of every box with online/offline and
  since when, software version, licence state and end date, and cameras down of configured.
- **P0-FR-008**: Only the owner MUST see the box list; a customer MUST see only their own
  sites and nothing of other customers.
- **P0-FR-009**: Any value of an offline box MUST be shown as last known with its time, never
  as current; a box that never reported MUST say so.
- **P0-FR-010**: When a box stops reporting for 5 minutes, the system MUST send one message
  to the owner and the customer's administrators, and one when it returns.
- **P0-FR-011**: Giving or removing a person's access to a site MUST take effect at once on
  the website and be recorded before the change is made.
- **P0-FR-012**: Who gets the "customer" or "owner" view is decided on the server, never by
  the page.

## Success Criteria *(mandatory)*

- **SC-001**: A customer can go from the website sign-in page to their site's console in
  under 30 seconds on a phone, with one sign-in.
- **SC-002**: With the box switched off, the customer can still sign in on the website and is
  told within 2 seconds that the site is offline and since when.
- **SC-003**: The owner can see, in one screen, which of his boxes are offline or have a
  licence ending within 30 days, without opening any of them.
- **SC-004**: When a box loses internet, the people who look after it hear about it within 10
  minutes (5 minutes of silence plus delivery), and never receive more than one message per
  outage.
- **SC-005**: Checked by looking at everything the box sends: it contains none of video,
  pictures, names, plates or events.
- **SC-006**: Pulling the internet cable from a site does not stop its cameras, recording,
  alerts or on-site sign-in.

## Out of scope

- Licence pricing, per camera or per site, and any payment or billing. The list shows the
  licence state the box already reports (Free/Pro and dates, specs 028/029).
- Sending video or recordings to the website, cloud recording, and cloud recognition.
- Updating boxes from the website. The list shows the version only.
- iPhone app (decided in spec 020).
- Changing how the box's own accounts and roles work.
- A new relay service; this uses the one from spec 020.

## Constitution check *(mandatory)*

- **Truthful data**: offline values are shown as last known with a time; "Never reported" and
  "Unknown" are separate from "Offline" and zero.
- **Reliability and privacy**: the site works with no internet; only status leaves the box;
  no faces, footage or records of minors reach the website. The relay still carries data only
  and the site's own encryption from spec 020 is unchanged.
- **Security**: roles (customer, owner) and site access are decided server-side;
  access changes are recorded first; a removed person loses access at once.
- **Honest degradation**: the website being down does not affect any site.

## Assumptions

- The website account is a separate account from the box's accounts. A person is matched to
  the site's own account by email, and the site decides their role; if the site has no such
  account, they are refused with a plain reason.
- The owner opens every site through his own website account, as in spec 020 decision 8; his
  visits are recorded like anyone's.
- "The customer's administrators" in alerts means the people the owner marks "gets alerts"
  on that site. The website does not know a person's role on the box.
- Messages go by email always, and as a phone notification where the app is installed.
- "Offline" means no report for 5 minutes; a box reports about once a minute.
- Publishing the apps on vision-guard.org waits for the owner's go-ahead, as in spec 020.
- Direct sales only (owner's answer, 29 Nov 2026). No reseller role; it can be added later
  as a third view without changing the rest.
- Customer accounts are created by the owner, not by self sign-up.
