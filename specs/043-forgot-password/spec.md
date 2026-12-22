# Feature Specification: Forgot password on the VG box

**Feature Branch**: `043-forgot-password`
**Created**: 22 Dec 2026
**Status**: Draft
**Input**: Owner: "when logging in, if the password was forgotten, there is no 'forgot password' recovery. I need to make it."

**Settled with Mohamed (22 Dec 2026)**

1. The VG box first (console and phone app). The website's own reset is a later step.
2. Managers and Teachers recover the same way: a code by email.
3. A website account is one account for every box, and opens the box the owner linked it to.
   So a box never gives such an account a password of its own.

## Why this feature *(mandatory)*

Somebody who forgets their password today has no way back in from the sign-in page. The only
rescue is a one-time password from the owner's developer app, and the page does not say so.

## User Scenarios & Testing *(mandatory)*

### Primary story

A Manager presses "Forgot password?" on the sign-in page and types their email. A 6-digit code
arrives. They type the code and a new password, and sign in with it.

**Acceptance scenarios**

1. **Given** an account made on the box, **When** its email is entered, **Then** a code is emailed and the page asks for the code and a new password.
2. **Given** the right code within 10 minutes, **When** a new password is chosen, **Then** it works, the old one stops, every device signed in to that account is signed out, and a sign-in lock on it is lifted.
3. **Given** a wrong, used or expired code, **Then** one plain message, the same for each.
4. **Given** an email with no account, **Then** the page behaves exactly as in 1, and no email is sent.
5. **Given** a website account, **Then** the page behaves as in 1, and the email says this account signs in through vision-guard.org. No code.

### Edge cases

- The box has no email sender: the page says so plainly and points to VisionGuard support. No code page opens.
- The box runs an older engine than the page: the page says this box needs an update first.
- The email does not arrive (no internet, wrong sender password): the page never claims it was delivered; it says what to do when nothing comes. The failure is in the audit log.
- A switched-off account: as an email with no account.

## Requirements *(mandatory)*

- **P43-FR-001**: The sign-in page of the console and of the phone app MUST offer "Forgot password?", in English and Arabic.
- **P43-FR-002**: A code MUST be 6 digits, last 10 minutes, work once, and stop after 5 wrong tries. Only its hash is stored. A new code replaces the old one.
- **P43-FR-003**: Asking MUST answer the same, in words and in time, whether or not the account exists.
- **P43-FR-004**: One email address MUST NOT be sent more than 1 code a minute, 3 an hour and 6 a day. This survives a restart. One device asks at most 20 times an hour.
- **P43-FR-005**: Wrong codes MUST count towards the per-device limit that sign-in already has.
- **P43-FR-006**: A new password MUST follow the box's existing password rule, checked before the code is spent.
- **P43-FR-007**: Setting it MUST end every session of the account and lift its sign-in lock.
- **P43-FR-008**: Asking, a failed send, a refused code and a changed password MUST each be in the audit log, the change before it is made. The code itself is never logged.
- **P43-FR-009**: A website account MUST NOT be given a box password by this feature.

## Success Criteria *(mandatory)*

- **SC-001**: On a box with an email sender, somebody who forgot their password is signed in again in under 3 minutes, with no call to anyone.
- **SC-002**: Nobody watching the sign-in page can tell which emails have accounts.

## Out of scope

- Forgot password on vision-guard.org, and signing in on any box with a website account so that it opens the linked box.
- Recovery with no internet (the owner's one-time password remains for that).
- Text messages, WhatsApp, recovery codes on paper.

## Constitution check *(mandatory)*

- **Truthful data**: the page says "if this email has an account", never "sent".
- **Honest degradation**: no email sender is an answer with a reason, not an error and not a dead button.
- **Security**: decided on the box; the page decides nothing. Two new public paths, exact match.
- **Audit**: written before the change.
