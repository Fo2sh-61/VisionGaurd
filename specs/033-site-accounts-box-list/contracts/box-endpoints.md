# Contract: the box's own endpoints for the website link

Added to the engine. Permissions by **path** in `auth/deps.py` (admin only unless stated).

## Link code

`vgl1.` + base64url(JSON), JSON:

```json
{ "v": 1, "url": "https://directory.example.org", "site": "s1", "secret": "<random>", "key": "<ed25519 public key, hex>" }
```

Made by the directory when the owner creates a site. The box keeps `url`, `site`, `secret`,
`key` in the settings store under `website_link`. The secret is never returned by any endpoint.

## `GET /remote/website` (admin)

```json
{ "state": "not_set" | "connected" | "cannot_reach" | "rejected",
  "directory": "<url|null>", "lastOkAt": "<Instant|null>", "since": "<Instant|null>",
  "reason": "<plain sentence|null>" }
```

`connected` = last report accepted (`204`). `cannot_reach` = network error/5xx, with `since`
and `reason`. `rejected` = `401` from the directory ("link code no longer valid"). Never a 5xx.
This state also appears as one row, "Website link", in System Health.

## `PUT /remote/website` (admin)

Body `{ "code": "vgl1.…" }`. Valid → saves, starts reporting at once, answers like GET.
Invalid or tampered code → `400` with a plain reason ("That is not a link code"). Written to
the audit log before it takes effect.

## `DELETE /remote/website` (admin)

Forgets the link; reporting stops; answers `{ "state": "not_set", … }`. Audited first.

## `POST /auth/website` (public path)

Body `{ "ticket": "<t>" }` (see [ticket.md](ticket.md)). Success: **exactly the body
`POST /auth/login` returns** (session token + user). Refusal: `200` with
`{ "refused": "<the plain words in ticket.md>" }` and no token. Uses the same lockout counter
as login. The dev sign-in never applies.
