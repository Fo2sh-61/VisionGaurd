# Contract: what the three pages call

All on the directory. JSON. Sessions are an opaque cookie (`vgd_session`, `HttpOnly`, `Secure`,
`SameSite=Lax`). Permissions are decided **by path** in one place; there is no per-endpoint
decorator.

| Path | Who | What |
|---|---|---|
| `POST /auth/login` | anyone | email + password → session. Lockout: 5 wrong in 15 minutes locks that account 15 minutes. |
| `POST /auth/logout` | signed in | ends the session |
| `POST /auth/first` | invite holder | set a password from the first-sign-in link |
| `GET /me` | signed in | `{ name, kind }` |
| `GET /sites` | customer or owner | the sites this account may open, each `{ id, name, state, since, as_of }` |
| `POST /sites/{id}/open` | customer with access, or owner | see [ticket.md](ticket.md) |
| `POST /report` | a box | see [report.md](report.md) (bearer secret, not a session) |
| `GET /boxes` | **owner only** | the box list |
| `POST /boxes` · `POST /accounts` · `POST /access` · `DELETE /access` | **owner only** | create a site (returns the link code once), create a customer account (returns a first-sign-in link once), give or remove access, mark who gets alerts |
| `GET /healthz` | anyone | `200` always; `{ "up_since": … }` |

## `GET /sites` row

```json
{ "id": "s1", "name": "Gate house", "state": "online" | "offline" | "never",
  "since": "<Instant|null>", "as_of": "<Instant|null>", "can_open": true }
```

`can_open` is true only when the site is online **and** its last report carried a relay address.

## `GET /boxes` row (owner)

```json
{ "id": "s1", "name": "Gate house", "customer": "Compound A",
  "state": "online" | "offline" | "never", "since": "<Instant|null>", "as_of": "<Instant|null>",
  "version": "0.1.0+a0e4526" | null,
  "licence": { "plan": "pro", "state": "expiring", "valid_until": "2026-12-20", "days_left": 21 } | null,
  "cameras": { "configured": 12, "down": 1 | null, "reason": null | "…" } | null }
```

Times use the same `Instant` shape as the engine (offset per instant, never per start-up).
A customer calling `/boxes` gets `403`; a signed-out caller gets `401`. `down: null` always
carries a `reason`.
