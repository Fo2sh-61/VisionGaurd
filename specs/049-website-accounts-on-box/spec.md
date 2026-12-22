# 049: Website accounts work at the box, and plain answers

**Status**: Built 22 Dec 2026. Needs `006_box_try.sql`, the new `box-mail`, a publish and box engines.
**Input**: Owner, after a code never came for an email the box did not know: "it should be honest in
that and refuse to direct me anywhere (keep the minimum presses in your mind)".

- **P49-FR-001** "Forgot password?" moves to the code only when an email really left. Otherwise it
  stays and says why: no account, switched off, could not be sent, cannot send. The owner accepts
  that this shows whether an email has an account; the existing limits slow guessing.
- **P49-FR-002** A website account gets its code at the box, even when the box never saw it. The
  accounts service makes the code, so a stolen box secret cannot reset anybody.
- **P49-FR-003** A website account signs in at the box with its website password. The same checks as
  Google and GitHub follow: signature, assignment, switched off.
- **P49-FR-004** A password typed for an account made on the box is never sent to the website.
- **P49-FR-005** A website that cannot be reached is said, and is not counted as a wrong password.
  Limits: 60 password checks an hour and 300 a day for a site.
- **P49-FR-006** Google and GitHub are one press: a known person is signed in, a new one gets an
  account. A new account opens a site once VisionGuard links it.

A website account needs the internet to sign in with its password; a session already open does not.
