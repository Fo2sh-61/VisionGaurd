# Contract: the status report (box → directory)

Once a minute, outbound HTTPS. If the directory cannot be reached the box just tries again
next minute; nothing else on the box changes. Off until a link code is entered.

## `POST <directory>/report`

Header: `Authorization: Bearer <site secret>` (the directory stores only its hash).

Body, **exactly these keys and no others** (a test compares the key set):

```json
{
  "v": 1,
  "site_name": "Gate house",
  "serial": "VG-XXXX-XXXX",
  "version": "0.1.0+a0e4526",
  "licence": { "plan": "pro", "state": "active", "valid_until": "2027-06-30" },
  "cameras": { "configured": 12, "down": 1, "reason": null },
  "relay": { "url": "https://name.shares.zrok.io", "fingerprint": "ab12…" }
}
```

- `licence`: from `Licence.snapshot()`. Free sends `{"plan":"free","state":null,"valid_until":null}`.
- `cameras.down` is `null` and `cameras.reason` is a short plain sentence when the camera
  subsystem is not running. **Never `0` for "unknown".**
- `relay` is `null` when the relay is off; the site then shows "Not reachable from outside" and
  has no Open button.
- `valid_until` is a date; no time of day, no clock from the box is used for "since".

**Never sent**: pictures, video, names, plates, events, addresses of cameras, passwords.

## Answers

| Status | Meaning | Box does |
|---|---|---|
| `204` | accepted | records `last_ok_at` |
| `401` | wrong secret | records "link code no longer valid" and stops retrying every minute (retries every 15 minutes) |
| `400` | body not accepted | records the reason |
| network error / 5xx | directory unreachable | records the reason; retries next minute |

System Health shows one row, "Website link": *Not set* · *Connected, last report HH:MM* ·
*Cannot reach the website since HH:MM (reason)* · *Link code rejected*. Never a 5xx from the
box: this is payload (AGENTS rule 7).
