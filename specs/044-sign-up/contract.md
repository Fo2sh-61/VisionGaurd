# Contract: sign up with approval

## POST /auth/signup (public, exact path)
Request `{ "name", "email", "password", "language": "en" | "ar" }`

| Status | Body | When |
|---|---|---|
| 200 | `{ "waiting": true }` | Always the same: new, already waiting, or already an account |
| 409 | detail | No account exists yet: use first-start setup |
| 422 | detail | Name, email or password rule |
| 429 | detail | This device is blocked, or asked more than 5 times in an hour |
| 503 | detail | Accounts are not running, or 50 are already waiting |

An older engine answers 401.

## POST /auth/login, one new answer
403 `{ "detail": "...", "waiting": true }` only when the email has a waiting request AND the password matches it. Not counted as a failed sign-in. Same time as any failure.

## Manager only (under `/users`, admin by path)
- `GET /users/requests` -> `[{ "id", "name", "email", "askedAt": Instant }]`, oldest first
- `POST /users/requests/{id}/approve` `{ "role": "admin" | "it" }` -> 201 the User. 404 gone; 409 the email got an account meanwhile (the request is removed)
- `POST /users/requests/{id}/refuse` -> 204. 404 gone
