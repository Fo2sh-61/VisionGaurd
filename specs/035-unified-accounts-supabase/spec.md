# Feature Specification: One account for the website and every site

**Feature Branch**: `035-unified-accounts-supabase` (no git branch created)
**Created**: 30 Nov 2026
**Status**: Draft
**Input**: Owner, 29-30 Nov 2026: people sign up on vision-guard.org and just browse it; the owner assigns each person to one site with one role in the developer app; only then does a Console section appear for that person, which opens their site's console with that role, with no pairing page and no second sign-in. Nothing redirects anyone. Accounts are unified (no separate Jetson accounts). Free, no card: Supabase for the accounts, zrok stays the relay.

> Replaces the **account and sign-in parts** of spec 033 (the directory program, its tickets and its pages). The box's status report, the offline rule and the alert email of 033 stay, but now run on Supabase. The Python directory built for 033 is kept in the repository, parked, for the day a server with a card exists.

**Settled with Mohamed (30 Nov 2026)**

1. Anyone can sign up on vision-guard.org with an email and a password, with **no email check**, but behind a **free bot check**. A new account has a name and no site and no role. Signing in changes only small things: the person's name and initial show, and a few extras open up (such as the app downloads). **It never redirects them anywhere**, and nobody waits on a special page. They keep browsing the website as before, signed in or not.
2. Only the owner assigns people, in the **developer app on his PC**: one site and one role per person, or none.
3. Only when the owner assigns someone to a site does a new **Console** section appear for them on the website. They open it when they choose, and it takes them into that site's console with the assigned role. There is no "Connect to a site" page and no automatic redirect. People without a site never see the Console section.
4. The owner's own account opens **every** site, and the owner's visits are **not recorded** on the site (his choice; see Constitution check).
5. Offline emails go to the owner **and the people he ticks for that site**.
6. The same email and password sign in **on the Jetson with the internet off** (synced copy), included in this spec.
7. The sign-in pages are in **English and Arabic**.
8. The old local Jetson account is **left alone**.

## Why this feature *(mandatory)*

Today each box has its own accounts and a person must pair with a site link first. The owner wants one place where people sign up, one place where he decides who belongs where, and a sign-in that takes a person to their site by itself.

## User Scenarios & Testing *(mandatory)*

### Primary story

A person signs up on vision-guard.org. From then on the website simply shows their name and initial; they browse as before, and a few small extras open up. Nothing else changes and nothing redirects them. When the owner opens the developer app, sees the new account and assigns it to the Jetson with the role Admin, a **Console** section appears on the website for that person (after their next page load). They choose to open it, and it takes them into the Jetson's console through the relay, signed in as an Admin, with no extra step.

**Acceptance scenarios**

*Sign-up*
1. **Given** a visitor, **When** they pass the bot check and sign up with name, email and a password, **Then** they are signed in on the website, see their name and initial, and stay on the page they were on. Nothing redirects them.
2. **Given** a signed-in person with no site, **When** they browse the website, **Then** it works as for anyone, with a few small extras, and there is no Console section anywhere. Signed out, the website works as it does today.

*Assignment*
3. **Given** the developer app, **When** the owner opens Accounts, **Then** every signed-up account is listed with its site and role, or "Not assigned".
4. **Given** an account, **When** the owner assigns a site and a role, **Then** it takes effect at once for the next sign-in, and the change is saved before it is made.
5. **Given** an assigned account, **When** the owner removes the assignment, **Then** that person's site access ends: within about 5 minutes any open session on the site ends.

*The Console section*
6. **Given** an assigned person, **When** they are signed in on the website, **Then** a Console section is visible to them. **When** they open it and the site is online, **Then** they enter that site's console, signed in, with the assigned role and no pairing page and no second sign-in.
7. **Given** an assigned person and an offline site, **When** they open the Console section, **Then** it says the site is offline since HH:MM and does not open an empty console.
8. **Given** the owner's account, **When** they open the Console section, **Then** they choose any site from a list and enter it as Admin; the site shows no record of this.

*Offline sign-in on site*
9. **Given** the Jetson with no internet, **When** an assigned person signs in on its own network with their website email and password, **Then** it works with their assigned role.
10. **Given** a person who changed their password on the website, **When** the Jetson next reaches the internet, **Then** the new password works on site and the old one stops.

*Status and alerts*
11. **Given** a linked Jetson, **When** it reports each minute, **Then** the owner's developer app shows it Online with version, licence and cameras down.
12. **Given** a site silent for 5 minutes, **When** it passes, **Then** the owner and the people he ticked get one email, and one more when it returns.

### Edge cases

- Supabase is down or paused: sites keep working on their own network with the synced accounts; website sign-in says plainly that sign-in is unavailable.
- A person signs up twice with the same email: the second is refused with a plain message.
- A person is assigned to a site that has never been linked: the Console section says the site is not set up yet.
- Wrong password: a plain message; too many tries slow down (the service's own limit).
- The Jetson has an account with the same email created earlier: the website account takes its role from the assignment; the local-only account stays as it is.
- A token is stolen: it works for 1 hour at most, only for its own site.
- The free project pauses after a week of no use: reports keep it awake; if it still pauses, the owner is told by Supabase's email and resumes it; nothing is lost.

## Requirements *(mandatory)*

- **P35-FR-001**: Anyone MUST be able to sign up on vision-guard.org with a name, email and password, after a free bot check, with no email confirmation. A new account MUST have no site and no role.
- **P35-FR-002**: A signed-in person without a site MUST keep browsing the website as before, see their name and initial and a few small extras, and MUST NOT be redirected anywhere or shown any site or Console section.
- **P35-FR-003**: Only the owner MUST be able to assign, change or remove a person's single site and role, from the developer app on his PC. Nothing on the website or on a site MUST be able to do it.
- **P35-FR-004**: Every assignment change MUST be written to a log before it takes effect.
- **P35-FR-005**: A signed-in person with a site MUST see a Console section on the website, and when they open it MUST enter that site's console with the assigned role, without a pairing page and without signing in again. Signing in alone MUST NOT open it.
- **P35-FR-006**: The site MUST decide the role from the signed assignment, never from anything the browser sends, and MUST accept it only for its own site.
- **P35-FR-007**: A sign-in proof MUST work for 1 hour at most, and the site MUST check it with no internet.
- **P35-FR-008**: The owner's account MUST be able to open any site as Admin, and the site MUST show no record of it.
- **P35-FR-009**: A site MUST keep a synced copy of its assigned accounts so that email and password sign-in works on its own network with no internet, with the assigned role.
- **P35-FR-010**: A password changed on the website MUST work on a site after its next sync and the old one MUST stop; a removed person MUST lose access on the next sync.
- **P35-FR-011**: The box MUST send only the allowed status fields (spec 033 report) and the owner MUST see each site as Online, Offline since HH:MM or Never reported, with last-known values labelled "as of".
- **P35-FR-012**: After 5 minutes of silence one email MUST go to the owner and to the people ticked for that site, and one when it returns.
- **P35-FR-013**: The sign-up, sign-in and Console pages MUST be in English and Arabic.
- **P35-FR-014**: The old local Jetson account MUST keep working and MUST NOT be changed by this feature.
- **P35-FR-015**: A site that fails to reach the account service MUST say so in System Health with the reason (AGENTS rule 8), and MUST keep working.

## Success Criteria *(mandatory)*

- **SC-001**: For an assigned person already signed in, from tapping the Console section to being inside an online site's console takes under 20 seconds on a phone, with no further sign-in.
- **SC-002**: The owner can assign a newly signed-up person to a site in under 1 minute.
- **SC-003**: With the Jetson's internet unplugged, an assigned person signs in on the site's network and sees their role.
- **SC-004**: A removed assignment ends the person's access on the site within 5 minutes.
- **SC-005**: When a Jetson loses internet, the owner and ticked people hear within 10 minutes, once per outage.
- **SC-006**: Everything the box sends to the account service, checked by looking at it, contains no picture, name of a person seen on camera, plate or event.

## Out of scope

- Email confirmation, forgotten-password mail and social sign-in (Google and others).
- Several sites per person; one site and one role only.
- Paying anything; a server of our own (the parked Python directory is for later).
- Replacing zrok as the relay (a later step).
- iPhone.

## Constitution check *(mandatory)*

- **Truthful data**: last-known values are labelled; "Never reported" and "Unknown" differ from offline and zero; an unreachable account service is stated, not hidden.
- **Security**: the role comes from a signed assignment only the owner can change; the site checks signatures itself; tokens last 1 hour; password hashes are copied only to the site the person is assigned to.
- **Audit principle (needs the owner's eyes)**: the constitution asks for audit of access. The owner chose that his own visits are not recorded on the site. This is a documented owner decision with the risk that a customer cannot see when the owner entered. Suggested mitigation, not decided: a record only the owner can read.
- **Honest degradation**: website sign-in failing never stops a site; reads never return a 5xx from the box.

## Assumptions

- The account service is a Supabase project on the free plan, no card. It may pause after a week without activity; the sites' reports keep it awake.
- The owner creates the Supabase project himself and gives us only its public address and public key.
- "Role" means the box's existing roles (Admin, IT).
- "A few small extras" for a signed-in person means, to start with: their name and initial in the header, and the app download section. The owner can add more later; nothing sensitive is behind sign-in except the Console section.
- Password hashes are Supabase's own format; the engine learns to read it. Not yet verified that this works as planned.
- Supabase's signing keys can be set to a public-key type so a site can check tokens offline. Not yet verified on the free plan.
