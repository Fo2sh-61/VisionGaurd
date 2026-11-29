# Contract: opening a site from the website

## Steps

1. Signed in at the directory, the customer taps **Open** on an online site.
2. `POST <directory>/sites/{id}/open` (session cookie). The directory checks an `access` row,
   writes an audit line, and answers `{ "ticket": "<t>", "link": "<site link>" }`.
   `link` is built from the site's last report (relay address + fingerprint), the same link
   an administrator would send in spec 020.
3. The browser goes to the app: `https://vision-guard.org/console/#/open?link=…&ticket=…`.
   The **fragment** (after `#`) is never sent to any server. The app removes it from the
   address bar as soon as it has read it.
4. The app pairs with the site as in spec 020 (checks the fingerprint), then sends through
   the sealed relay: `POST /auth/website` with body `{ "ticket": "<t>" }`.
5. The box answers like `POST /auth/login`: a session token and the account, or a refusal.

## The ticket

`base64url(payload) . base64url(Ed25519 signature)`, payload:

```json
{ "id": "random 16 bytes hex", "email": "ali@example.com", "site": "<site id>", "exp": 1790000000 }
```

Signed with the directory's ticket key; the box has the public half from its link code.

## The box accepts it only if

- the signature verifies against the stored ticket key;
- `site` equals this box's `site_id`;
- `exp` is in the future by the box's clock **and no more than 90 seconds ahead** (tickets live
  60 seconds; a wrong clock cannot make one last for days);
- `id` has not been used in the last 120 seconds (replay);
- an enabled box account has this email (matched exactly the way sign-in matches it, `email_key`).

Then it starts a normal session for **that account with that account's own role**.

## Refusals (all `200` with a plain reason in the body, never 5xx; the page shows the words)

| Reason | Words the person sees |
|---|---|
| no account with this email | "This site has no account for your email. Ask its administrator to add you." |
| account disabled | "Your account on this site is switched off." |
| expired / used / bad signature / other site | "That link has expired. Open the site again from the website." |
| website link not set on the box | "This site is not linked to the website." |

The same lockout rules as `POST /auth/login` count refusals per address. `/auth/website` is a
public path; it never accepts a password and the dev sign-in never applies to it.
