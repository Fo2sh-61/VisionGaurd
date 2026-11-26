# Data model: Remote access through a relay

## Site key (engine, new)

| Field | Detail |
|---|---|
| file | `<data>/remote/site_key.pem` — P-256 private key, PKCS#8 PEM, created on first start of the relay listener, owner-readable only |
| public key | SPKI DER, sent by `/hello` as base64url |
| fingerprint | first 20 bytes of SHA-256(SPKI DER), base32 lower-case without padding (32 characters) |

Never leaves the Jetson. Replacing it changes the fingerprint: every app must be paired again
with the new link (the console card says so).

## Site link (shared by an administrator)

`https://vision-guard.org/app/#site=<relay host>&fp=<fingerprint>` (phone app) or
`…/console/#site=…&fp=…` (PC). Built by `GET /remote/link` from `remote.public_url` and the
fingerprint. Not a secret: without an account it opens only the sign-in page.

## Pairing (app, new — `localStorage`)

| Key | Value |
|---|---|
| `vg.site` | `{ relay: "https://<host>", fp: "<fingerprint>" }` |
| `vg.token` | the session token for that site, as today's API clients hold it |

Cleared by "Forget this site". A paired app always talks through the relay, also on the site
Wi-Fi (spec edge case).

## Replay window (engine, in memory)

`(app public key, nonce)` pairs seen in the last 120 s, plus the rule that a request's
timestamp must be within 60 s of the site clock. Lost on restart — harmless, since a request
older than 60 s is refused anyway.

## Traffic counter (engine, new)

`<data>/remote/traffic.json`: `{ "<hour start, site time ISO>": bytes }`, the last 24 hours
only. Every byte the relay listener sends counts. Saved when an hour turns over and on
shutdown; read on start. Today's figure = sum of the 24 entries.

## Remote configuration (`engine.yaml` → `remote:`)

| Key | Default | Meaning |
|---|---|---|
| `enabled` | `false` | run the relay listener |
| `port` | `8002` | listener port, always on 127.0.0.1 |
| `public_url` | — | the zrok address, `https://<name>.shares.zrok.io` |
| `app_origin` | `https://vision-guard.org` | the only origin the listener answers CORS for |
| `tile_interval_s` | `0.5` | (ported) fastest a remote tile refreshes |
| `tile_width` | `320` | (ported) widest remote tile picture |
| `live_width` / `live_fps` | `720` / `10` | (ported) remote live view |
| `live_views` | `2` | (ported) live views per account |
| `live_view_seconds` | `120` | a remote live view pauses after this |
| `daily_budget_mb` | `3500` | live views refused above this per 24 h (zrok's limit is 5,000) |

`auth:` lockout and `push:` allowed hosts: ported unchanged from the 020 branch.

## Ported tables (from branch `claude/remote-access-020-eb54ac`)

- `signin_lock` — per normalised email: failures, first failure time, locked until, last
  address/"through the relay".
- Phone subscriptions — per user and device: push endpoint, keys, created, enabled by an
  administrator per alert kind (spec 013's recipient rule).

## RemoteHealth (wire, new, inside `SystemHealth`)

| Field | Type |
|---|---|
| `state` | `"not_set_up" \| "connected" \| "not_connected"` |
| `reason` | `string \| null` — why not connected |
| `checked_at` | `Instant \| null` |
| `bytes_today` | `int` |
| `budget_bytes` | `int` |
