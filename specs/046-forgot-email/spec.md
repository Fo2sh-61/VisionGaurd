# 046 Forgot password that emails itself

22 Dec 2026. Asked by the owner: no "I already have a code", the code is emailed automatically on
every box with nothing to set up there, and the usual three small forms.

## What a person sees (console, phone app, website)

1. Their email. 2. The code from the email. 3. A new password.

- **P46-FR-001** The code is checked before a new password is asked for (`POST /auth/reset/check`).
  A right code is not spent; a wrong one counts as at `/auth/reset`.
- **P46-FR-002** Refreshing at the code step comes back to the code step.
- **P46-FR-003** The website's sign-in has the same three steps for website accounts. Leaving before
  the new password is saved signs out again.

## Who sends the email

- **P46-FR-004** The box's own Gmail when it has one; else the website's sender: the Supabase
  function `box-mail`, which holds the one Gmail account. With neither, the page says so.
- **P46-FR-005** A box sends its site name and secret, one of two fixed emails, the address, the
  language and the six digits. Never its own words. Limits: 10 an hour and 30 a day for a site, 300 a
  day in all (`box_mail_allow`). The address is not kept.
- **P46-FR-006** A website account gets no code from a box, only a link to change it on the website.

## One-time setup (owner, in the Supabase dashboard)

1. SQL Editor: paste `supabase/migrations/004_box_mail.sql`, run.
2. Edge Functions: new function `box-mail`, paste `supabase/functions/box-mail/index.ts`, turn
   **Verify JWT** off, deploy.
3. Edge Function secrets: `GMAIL_USER`, `GMAIL_APP_PASSWORD`.
4. Authentication, SMTP: `smtp.gmail.com`, port 465, the same Gmail address and app password.
5. Authentication, Email templates, Reset password: show the code, `{{ .Token }}`.

Then publish the website and console, and update the engines.

## Found on the way

Refreshing any console page on a box could show `{"detail":"Sign in to use this."}`: always on a
plain `http://` LAN address, and once the page's service worker was active. The engine now tells a
page load by what it asks for (`text/html`).
