# Feature Specification: Sign up from the sign-in page

**Feature Branch**: built on `043-forgot-password`
**Created**: 22 Dec 2026
**Status**: Draft
**Input**: Owner: "no option in signing in to sign up", then "sign up should be without approval but needs the developer assigning to the site."

## Why this feature *(mandatory)*

The sign-in page has no way in for somebody new. The accounts of vision-guard.org already work the way the
owner wants (spec 035): anybody signs up with no approval, and it opens a site only once the owner assigns
that site and a role in the developer app. So "Sign up" on the box leads there. The box makes no account itself.

## User Scenarios & Testing *(mandatory)*

1. **Given** the sign-in page, **When** a person presses "Sign up", **Then** a short page says the three steps: make the account on vision-guard.org, VisionGuard links it to your site, open your site from vision-guard.org.
2. **Given** that page, **When** they press the button, **Then** the website's account page opens in the browser, in their language.
3. **Given** a person who already has a website account, **Then** the same page has a button that opens their site from vision-guard.org.
4. **Given** the phone app opened from the website, **Then** nothing changes: its own sign-in already offers sign-up.

### Edge cases

- No internet: the page says it is needed. An account made on the box still signs in without it.

## Requirements *(mandatory)*

- **P44-FR-001**: The sign-in page of the console and of the phone app MUST offer "Sign up", in English and Arabic.
- **P44-FR-002**: The page MUST say that the account opens nothing until VisionGuard assigns it to a site.
- **P44-FR-003**: The box MUST NOT gain a way to make an account without signing in.

## Success Criteria *(mandatory)*

- **SC-001**: A new person knows from the page alone what happens after signing up, and who does it.

## Out of scope

- Typing a website email and password on the box's own sign-in page, so that any box opens the assigned site.
- Forgot password on vision-guard.org.

## Constitution check *(mandatory)*

- **Truthful data**: the page never says the account already works here. **Security**: no new public path on the box.
