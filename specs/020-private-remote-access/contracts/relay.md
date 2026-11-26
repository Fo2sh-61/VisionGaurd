# Contract: the relay listener

Served on `127.0.0.1:<remote.port>` only; zrok forwards `https://<name>.shares.zrok.io` to it.
Nothing else of the engine is reachable through it. CORS: only `remote.app_origin`; allowed
request headers `content-type`, `skip_zrok_interstitial`; methods `GET, POST, OPTIONS`.

## `GET /hello` (plain)

```json
{ "v": 1, "key": "<base64url SPKI>", "fp": "<fingerprint>" }
```

The app refuses to go on unless `fp` equals the link's fingerprint **and**
fingerprint(`key`) equals it too.

## Keys

```
shared  = ECDH-P256(app private, site public)
okm     = HKDF-SHA256(ikm=shared, salt=SHA-256(app_pub ‖ site_pub), info="vg-relay-1", L=64)
k_up    = okm[0:32]    app → site
k_down  = okm[32:64]   site → app
```

`app_pub`, `site_pub`: uncompressed points (65 bytes). AES-256-GCM, 12-byte random nonces,
16-byte tag.

## `POST /call` — one request, one response

Request body (`application/octet-stream`):

```
0x01 ‖ app_pub (65) ‖ nonce (12) ‖ AES-GCM(k_up, nonce, plaintext, aad = 0x01 ‖ app_pub)
plaintext = JSON head ‖ "\n" ‖ body bytes
head      = { "t": <unix ms>, "m": "GET", "p": "/path?query", "h": { "authorization": "...",
              "content-type": "...", "accept-language": "..." } }
```

Refused with a plain `400` (no detail) if it cannot be opened, if `t` is more than 60 s from
the site clock, or if `(app_pub, nonce)` was seen in the last 120 s. Only the three listed
header names are passed on.

The inner request goes to the engine in-process with `vg_remote = True`. Response (`200`,
`application/octet-stream`):

```
nonce (12) ‖ AES-GCM(k_down, nonce, JSON head ‖ "\n" ‖ body, aad = 0x02 ‖ app_pub)
head = { "s": <inner status>, "h": { "content-type": "...", "x-frame-stale": "..." } }
```

## `POST /stream` — one request, a sealed stream back

Same request envelope. Allowed paths: `/cameras/{id}/stream` only. Response is chunked;
each frame:

```
length (4, big-endian) ‖ nonce (12) ‖ AES-GCM(k_down, nonce, kind (1) ‖ payload, aad = 0x03 ‖ app_pub)
kind 0x01  head JSON (as /call)
kind 0x02  inner body bytes (MJPEG, as the LAN gets it)
kind 0x03  end JSON: { "end": "paused" | "budget" | "slots" | "closed", "until": <Instant|null> }
```

The listener ends the stream after `remote.live_view_seconds` (`paused`); refuses at once with
`budget` (and the reset time) when today's traffic is over `remote.daily_budget_mb`; with
`slots` when the account already holds `remote.live_views` streams.

## Test vector

`engine/tests/data/relay_vector.json`: fixed keys, nonce and plaintext with the expected
bytes. `test_remote_channel.py` checks Python against it; `npm run check:relay` in `web/`
(an esbuild + node script like `check:api`, using Node's WebCrypto) checks `relay.ts` against
the same file, and `tools/check_parity.py` keeps mobile's `services/relay.ts` identical. The
two sides can never drift apart.
