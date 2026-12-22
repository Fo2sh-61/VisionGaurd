# Contract: forgot password

Both are public (exact paths in `PUBLIC_PATHS`) and work on the site network and through the relay.

## POST /auth/forgot

Request `{ "email": "a@b.c" }`

| Status | Body | When |
|---|---|---|
| 200 | `{ "available": true, "expiresMinutes": 10, "resendSeconds": 60 }` | Always the same, account or not |
| 200 | `{ "available": false, "reason": "no_email" }` | This box has no email sender. Decided BEFORE looking at the email |
| 422 | detail | Not an email address |
| 429 | detail | Asked again within a minute, 3 already this hour or 6 today (counted per typed email, account or not), or this device is blocked |
| 503 | detail | Accounts, or the box's settings, are not running |

The email leaves on a background thread, so the answer takes the same time either way.

## POST /auth/reset

Request `{ "email": "a@b.c", "code": "123456", "password": "new one" }`

| Status | Body | When |
|---|---|---|
| 200 | `{ "ok": true }` | Changed. The person is NOT signed in by this; they sign in with the new password |
| 400 | detail | Wrong, used or expired code, or no such account: one same message |
| 422 | detail | Password too short. The code is not spent |
| 429 | detail | This device is blocked |
| 503 | detail | Accounts are not running |

An older engine answers both with 401 (unknown paths need a session).
