# 047: Continue with Google / GitHub, inside the app

**Status**: Built 22 Dec 2026, not live. Needs `005_box_signin.sql`, the website published, and box engines updated.
**Input**: Owner: "signing in/up should have that google or github options for signing."

The website already had both. They only send people back to vision-guard.org, never to a box, so
the box's page leaves for the website and is sent back signed in.

## Requirements

- **P47-FR-001** Sign in and Sign up on the console and the phone app offer Google and GitHub, only
  where they can work: a box linked to the website, opened at an address people can return to.
- **P47-FR-002** The box says its own address to the database with its secret. Only a person assigned
  to that box is sent back, once, within 10 minutes. The page never trusts an address in a link.
- **P47-FR-003** Only home-network addresses and our own site are accepted, checked in the box, in the
  database and on the page. The developer sees the address and presses Continue.
- **P47-FR-004** Only the tab that started a sign-in can finish it.
- **P47-FR-005** Somebody not assigned yet is told the account is ready and waits for VisionGuard.
- **P47-FR-006** A late "not signed in" answer never undoes a sign-in that has just worked.

## One-time setup

SQL Editor: paste `supabase/migrations/005_box_signin.sql` and run it. The return address
`https://www.vision-guard.org/**` is already allowed (Authentication, URL configuration).
