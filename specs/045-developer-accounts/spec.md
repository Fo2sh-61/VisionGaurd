# Feature Specification: Add, delete and recover accounts from the developer app

**Feature Branch**: `045-developer-accounts`
**Created**: 22 Dec 2026
**Status**: Draft
**Input**: Owner: "I need to have the ability in the developer app to see passwords of signed up accounts for recovery and maintenance issues", then "and to add or delete account also from it".

## Why this feature *(mandatory)*

The owner looks after every website account and must be able to get a locked-out person back in, make an
account for somebody, and remove one, without opening the Supabase dashboard.

**Passwords are not shown.** Supabase keeps only a one-way hash, so a chosen password cannot be read by
anybody. Keeping a readable copy would let one stolen file open every nursery's cameras. The owner makes a
new password instead, which serves the same need: the person is back in at once.

## User Scenarios & Testing *(mandatory)*

1. **Given** a locked-out person, **When** the owner presses "New password" and confirms, **Then** a new password shows once, and the old one stops working.
2. **Given** a name and an email, **When** the owner presses "Add account", **Then** the account is ready to sign in, a password shows once, and the chosen site and role are given if any.
3. **Given** an account, **When** the owner presses "Delete account" and confirms, **Then** it is gone for good, with its site and email ticks.
4. **Given** an owner's account, **Then** it cannot be deleted until "Remove owner" is pressed.

## Requirements *(mandatory)*

- **P45-FR-001**: Each change MUST write its audit row first; if that fails nothing changes.
- **P45-FR-002**: A made password MUST be returned once and never stored, logged, audited or put in an error.
- **P45-FR-003**: If the account is made but the site cannot be given, the page MUST show both the password and the reason.
- **P45-FR-004**: The delete question MUST say that it cannot be undone and that a console already open can stay open.

## Success Criteria *(mandatory)*

- **SC-001**: The owner gets a locked-out person back in from the developer app alone, in under a minute.

## Out of scope

- Accounts made on a box itself: the box's own page and "Make one-time password" already cover them.
- Forgot password on vision-guard.org.

## Constitution check *(mandatory)*

- Audit before the change; nothing untrue on the page; the secret key stays on the owner's PC.

## Changed 22 Dec 2026

The owner types the password, for a new account and for a changed one; nothing is made or shown for him.
This replaces every "made password" sentence above. Site and role save as soon as they are chosen.
Only deleting asks first.
