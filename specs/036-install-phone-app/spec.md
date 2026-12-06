# Feature Specification: Install the phone app from the website

**Feature Branch**: `036-install-phone-app` (no git branch created)
**Created**: 6 Dec 2026
**Status**: Draft
**Input**: Owner, 6 Dec 2026: "a reliable and stable way to install the mobile app on my phone from our website." A person signs up, the owner assigns them a site, and they open the console on the website or in the installed VisionGuard app. They should be asked to install it, to encourage a better experience, without being annoyed.

> Builds on spec 035, where sign-up, assignment and the website's Console page with **Open** and **Open on phone** already exist. This spec adds only installing the app and opening it again from its icon.

**Settled with Mohamed (6 Dec 2026)**

1. It stays a **web app installed from our website**. There is no app-store version and no file to download.
2. **Android and iPhone.** Android shows a real Install button. iPhone cannot show one, so iPhone users get a short two-step picture (Share, then Add to Home Screen). That works in Safari only, so other iPhone browsers are told to open the page in Safari.
3. **Ask once only.** The offer appears once on a phone, whatever the answer. After that, a quiet **Install app** link stays on the website's Console page and on the app's More page.
4. **Tapping the icon later goes straight in.** If the site sign-in has expired, the app signs in again quietly when it can. It shows a Sign in screen only when it cannot.

## Why this feature *(mandatory)*

Today an assigned person can open their site on a phone, but only as a browser tab. Nothing tells them an app exists. If they add it to the home screen anyway, the icon stops working after the site's 12-hour sign-in ends, and nothing explains what to do. People should get a proper app icon from our website and have it keep working.

## User Scenarios & Testing *(mandatory)*

### Primary story

An assigned person opens their site from the website's Console page on an Android phone. The first time, a small card asks whether to install VisionGuard for a better experience, with **Install** and **Not now**. They tap Install, confirm the phone's own install question, and the VisionGuard icon appears on their home screen. Days later they tap the icon and land straight in their site. They never pass through the website or type a password unless their website sign-in itself is gone.

**Acceptance scenarios**

*The one-time offer*
1. **Given** an assigned person on an Android phone, in the browser, who has never seen the offer on this phone, **When** they open their site, **Then** a small install card appears once, with Install and Not now. It is a card, not a popup over the site, and the site stays usable behind it.
2. **Given** the card, **When** they tap Install, **Then** the phone's own install question appears, and after they accept, the app is on the home screen.
3. **Given** the card, **When** they tap Not now, close it, or ignore it and leave, **Then** it never appears again on that phone.
4. **Given** an iPhone in Safari, **When** the offer appears, **Then** it shows the two steps (Share, then Add to Home Screen) with pictures, instead of an Install button.
5. **Given** an iPhone in a browser other than Safari, **When** the offer appears, **Then** it says that installing works from Safari, and offers to copy the address.
6. **Given** a PC, an already installed app, or a signed-in person with no site, **When** they open any page, **Then** no install offer appears.

*The quiet link*
7. **Given** an assigned person on a phone who has not installed the app, **When** they look at the website's Console page or the app's More page, **Then** an **Install app** link is there, and it opens the same Install button or the same steps.
8. **Given** the app is already installed on this phone, **When** they look there, **Then** the link is not shown.

*Opening from the icon*
9. **Given** the installed app and a site sign-in still valid, **When** they tap the icon, **Then** they are in their site, with no other step.
10. **Given** the site sign-in has expired and the phone still holds their website sign-in, **When** they tap the icon, **Then** the app signs in to the site again without asking, and they are in.
11. **Given** no website sign-in on the phone, **When** they tap the icon, **Then** one Sign in screen appears (email and password, or Google or GitHub as on the website), and after signing in they are in their site, still inside the app. This is always the case the first time on an iPhone, because there the installed app keeps its own sign-ins.
12. **Given** the owner has removed their site, **When** they tap the icon, **Then** the app says plainly that they no longer have access to a site, and does not show an empty console.
13. **Given** their site is offline, **When** they tap the icon, **Then** the app says the site is offline since HH:MM, as the Console page does.

### Edge cases

- The phone browser cannot install apps (some older or in-app browsers): no offer and no link, so nothing that does nothing.
- They uninstall the app: the offer does not return, but the quiet link does.
- They tap Install, then cancel the phone's own question: this counts as their one answer, and the quiet link stays.
- The owner moves them to a different site: the icon opens the new site after the next sign-in, with nothing to reinstall.
- The website is unreachable when the icon is tapped: the app says so plainly and offers to try again.
- Arabic page: the card, the steps, the link and the Sign in screen are in Arabic, right to left.

## Requirements *(mandatory)*

- **P36-FR-001**: An assigned person opening their site on a phone, in a browser, with the app not installed, MUST be offered the app once per phone. The offer MUST NOT be repeated on that phone, whatever the answer.
- **P36-FR-002**: The offer MUST be a small card that leaves the site usable. It MUST NOT be a popup that blocks the page.
- **P36-FR-003**: On Android, the offer MUST use the phone's own install question. On iPhone in Safari, it MUST show the two steps. On iPhone in another browser, it MUST say to open the page in Safari.
- **P36-FR-004**: There MUST be no offer and no link on a PC, in an installed app, for people with no site, or where the browser cannot install.
- **P36-FR-005**: An **Install app** link MUST stay on the website's Console page and on the app's More page, on phones where the app is not installed.
- **P36-FR-006**: The installed app's icon MUST open straight into the person's site while their site sign-in is valid.
- **P36-FR-007**: When the site sign-in has expired, the app MUST sign in again without asking if the phone holds the person's website sign-in. Otherwise it MUST show one Sign in screen and then enter the site, without leaving the app.
- **P36-FR-008**: Re-entering MUST give the role assigned now, never one remembered from before. A removed person MUST get a plain "no access" message.
- **P36-FR-009**: The app MUST keep its own icon, name and colours from the owner's brand pack on both phones.
- **P36-FR-010**: Everything in this spec MUST be in English and Arabic.

## Success Criteria *(mandatory)*

- **SC-001**: On a real Android phone and a real iPhone, a new assigned person goes from the Console page to the app icon on the home screen in under 1 minute, with no help.
- **SC-002**: Tapping the icon 13 hours after the last use enters the site with no password typed (Android with a website sign-in kept).
- **SC-003**: Across 10 visits to the site on one phone, the offer appears exactly once.
- **SC-004**: No install offer or link appears on a PC or in the installed app.

## Out of scope

- App stores (Google Play, App Store) and downloadable app files.
- Push notifications to the installed app. They are their own feature.
- Installing the full console on a PC. Its install stays as it is today.
- Anything about how people get assigned. That is spec 035.

## Constitution check *(mandatory)*

- **Never show anything untrue / no dead buttons**: the offer and the link appear only where installing really works. Where it cannot, they are absent and never left as a button that does nothing.
- **Server-side permissions**: the role always comes from the site's check of the current assignment, never from anything the app remembers (P36-FR-008).
- **Honest degradation**: offline site, removed access and an unreachable website each get their own plain message.
- **Sign-in tokens never in an address that stays**: unchanged from spec 035. A fresh sign-in is taken out of the address bar at once.

## Assumptions

- "Once per phone" is remembered on the phone itself. Clearing the browser's data may bring the offer back once, and that is acceptable.
- The app and the website share one address (www.vision-guard.org), so on Android the installed app can see the person's website sign-in. On iPhone it cannot, which is why the first icon tap there signs in once.
- The site's own 12-hour sign-in length does not change. The quiet re-entry makes it unnoticeable.
- The offer is shown in the phone app's own page when it opens from the website, since that page is the thing being installed.
