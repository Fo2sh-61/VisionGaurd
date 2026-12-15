# Engine API changes: Slice 1

Everything else stays byte-for-byte the same. `engine/tests/test_api.py` requires one engine endpoint for each function in `services/api.ts`, so every row marked new also needs its `api.ts` function, a `web/scripts/check-api.ts` entry and a mobile copy.

| Method | Path | Who | Change | Answers |
|---|---|---|---|---|
| POST | `/auth/register` | — | **Removed.** Taken out of `PUBLIC_PATHS` and the handler deleted. | 401 when anonymous (the middleware refuses it) |
| POST | `/users` | Manager | **New.** Body `UserCreate {email, name, role: admin\|it, password}`. The audit entry `users.create` is written before the account is created. | 201 `User` · 409 email taken · 422 invalid · 503 user store missing |
| GET | `/system/health`, `/audit`, `/settings/alerts*`, `/path/*`, `/count` | Manager | Now Manager only (D2) | 403 for a Teacher |
| GET | `/licence` | anyone signed in | Adds `askOn: boolean` (false only when the developer app set Ask `off`) | 200 |
| POST | `/ask` | anyone signed in | Unchanged: already answers `unavailable` when the developer app set Ask `off` | 200 payload |
| GET | `/attendance` | Manager | New optional `type=Staff\|Student\|Visitor`. The counts are worked out again from the filtered rows. | 200 |
| GET | `/attendance/export` | Manager | New optional `type`. The CSV columns are unchanged. | 200 CSV |
| GET | `/attendance/timesheet?from=&to=&type=&group=` | Manager | **New.** Returns `Timesheet` (see data-model). The range must be 31 days or fewer. | 200 · 422 bad range · 503 recognition store missing |
| POST | `/attendance/excused` | Manager | `reason?` (≤ 200 characters) goes into the audit detail | unchanged codes |
| GET | `/cameras/wall` | anyone signed in | `WallFeature` adds `pickup`. Its reading is `unavailable` with the reason "Pickup door recognition is not running yet." | 200 |
| POST/PATCH | `/cameras`, `/sources` | Manager | `pickup` is accepted as a feature name | unchanged codes |
| GET | `/system/health` | Manager | Pipeline rows: adds Danger areas, Staff attendance, Rooms and Pickup log; drops Plate reading and Work stations | 200 always (rule 7) |

Not changed on purpose:
- `/count`, `/vehicles/*`, `/stations/*`, `/groups*` and `/people*` stay, because the phone app uses them.
- `/attention*` stays open to Teachers, so they can acknowledge.
