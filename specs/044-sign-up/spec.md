# Feature Specification: Sign up from the sign-in page

**Feature Branch**: built on `043-forgot-password`
**Created**: 22 Dec 2026
**Status**: Draft
**Input**: Owner: "no option in signing in to sign up", then "sign up should be without approval but needs the developer assigning to the site.", then "it should let you sign up inside VG app not only from website depending where you pressed sign up."

## Why this feature *(mandatory)*

The sign-in page has no way in for somebody new. vision-guard.org accounts already work the way the owner
wants (spec 035): anybody signs up with no approval, and the account opens a site only once the owner assigns
that site and a role in the developer app. Sign up must work where the person is: in the app, inside the app.

## User Scenarios & Testing *(mandatory)*

1. **Given** the sign-in page of the console or the phone app, **When** a person presses "Sign up", **Then** the form (name, email, password) shows in the app, in the app's language and colours.
2. **Given** a filled form, **When** they create the account, **Then** they are back on the sign-in page, with one line: the account was made and VisionGuard will link it to their site. No page or form in between (owner, 22 Dec). It is the same account as one made on the website.
3. **Given** an email that already has an account, **Then** the form says so.
4. **Given** no internet, or a website without the form, **Then** within 15 seconds the page says so, with "Try again" and a link to vision-guard.org.
5. **Given** the phone app opened from the website, **Then** its first page offers "Sign up" too, beside "Sign in".

## Requirements *(mandatory)*

- **P44-FR-001**: Console and phone app MUST offer "Sign up" on their sign-in pages and show the form inside the app, in English and Arabic.
- **P44-FR-002**: The form MUST be the website's own page in a frame (`website/account/embed.html`), so there is one kind of account and one bot check. The box MUST NOT see the password.
- **P44-FR-003**: After sign-up the app MUST say that VisionGuard still has to link the account to a site.
- **P44-FR-004**: The form MUST keep no sign-in in the browser and tell the page around it only: ready, height, done. The app MUST believe only messages from the website's address and its own frame.
- **P44-FR-005**: The box MUST NOT gain a way to make an account without signing in.

## Success Criteria *(mandatory)*

- **SC-001**: A new person makes an account without leaving the app, and knows what happens next and who does it.

## Out of scope

- "Continue with Google / GitHub" in the app's form: both refuse to open inside a frame. They stay on the website.
- Typing a website email and password on the box's own sign-in page, so that any box opens the assigned site.
- Forgot password on vision-guard.org.

## Constitution check *(mandatory)*

- **Truthful data**: the page never says the account already works here. **Security**: no new public path on the box.
