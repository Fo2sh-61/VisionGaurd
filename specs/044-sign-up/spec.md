# Feature Specification: Sign up on the VG box, with a Manager's approval

**Feature Branch**: built on `043-forgot-password`
**Created**: 22 Dec 2026
**Status**: Draft
**Input**: Owner: "also no option in signing in to sign up; forgot password and sign up are standards at any website's logging in."

## Why this feature *(mandatory)*

Today only a Manager can make an account, by typing the person's password for them. Open sign-up was
removed on purpose (spec 038), because the box shows children. So signing up here is a request: it
gives no access at all until a Manager approves it.

## User Scenarios & Testing *(mandatory)*

1. **Given** the sign-in page, **When** a person presses "Sign up" and gives a name, email and password, **Then** the page says a Manager has to approve it, and nothing opens.
2. **Given** a waiting request, **When** a Manager opens Users, **Then** it is listed at the top with name, email and when it was asked, with a role choice (Manager chosen to start with), Approve, and Refuse.
3. **Given** approval, **Then** the person signs in with the password they chose and the role the Manager gave.
4. **Given** refusal, **Then** the request is gone and sign-in fails as for any unknown email.
5. **Given** a waiting person who signs in with their right password, **Then** the page says it is still waiting for a Manager. With a wrong password it says what it says for anybody.
6. **Given** an email that already has an account or a waiting request, **Then** the page answers exactly as in 1 and nothing changes. The page always adds: already have an account? Sign in, or use Forgot password.

### Edge cases

- A box with no account yet: its first-start setup page is shown, never this one, and the box refuses a request.
- Too many requests: per device limit; at most 50 wait at once, then the page says to ask the Manager.
- A request nobody answers is deleted after 14 days.
- An older engine: the page says this box needs an update first.

## Requirements *(mandatory)*

- **P44-FR-001**: The sign-in page of the console and the phone app MUST offer "Sign up", in English and Arabic.
- **P44-FR-002**: A request MUST NOT be an account: it is kept apart, and no session, role or page can come from it.
- **P44-FR-003**: Only a Manager MUST be able to see, approve or refuse requests, decided on the box. The Manager picks the role; the person never does.
- **P44-FR-004**: Asking MUST answer the same, in words and time, whether or not the email is known.
- **P44-FR-005**: Only the password's hash is stored. No answer or log ever carries it.
- **P44-FR-006**: Name, email and password MUST follow the rules a Manager's own "add account" has.
- **P44-FR-007**: Asking, approving and refusing MUST be in the audit log, before the change.
- **P44-FR-008**: A Manager MUST see that somebody is waiting without opening Users.

## Success Criteria *(mandatory)*

- **SC-001**: From "Sign up" to a request sent takes under 1 minute; approving takes 2 presses.
- **SC-002**: Before approval, no page or picture of the box can be opened with it.

## Note for later

The owner may remove the Teacher role (22 Dec 2026, not decided). So the role list is read from one
place, and no text of this feature depends on there being two roles.

## Out of scope

- Sign-up on vision-guard.org (it exists). Emailing the person when approved. Checking the email is really theirs: the Manager knows the person.

## Constitution check *(mandatory)*

- **Security**: no access before a human decides; admin-only by path. **Truthful**: the page never says "account created". **Audit**: written first.
