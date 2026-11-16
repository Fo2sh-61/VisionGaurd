# Contract: delivery log (What was sent)

All under `/settings/alerts/deliveries`. Reads open to every signed-in account; every write is
administrator-only by path (`/settings` in `ADMIN_WRITE_PREFIXES`).

## `GET /settings/alerts/deliveries?limit=20&offset=0&outcome=failed&recipient=<id>` — always 200

```json
{
  "available": true,
  "reason": null,
  "rows": [ { "id": "…", "at": {…}, "kind": "zones", "channel": "email", "recipientId": "r1",
              "recipientName": "Mohamed", "outcome": "failed", "reason": "provider_error",
              "providerReason": "mailbox full", "providerId": null, "attempts": 3 } ],
  "total": 46,                         // rows matching the filter (hidden rows excluded)
  "outcomes": { "sent": 30, "failed": 9, "skipped": 6, "queued": 1 },   // for the recipient filter, all outcomes
  "recipients": [ { "id": "r1", "name": "Mohamed", "count": 20 } ],    // for the outcome filter; id null = no recipient
  "keepDays": 90                       // the engine's retention setting, so the page never states a wrong number
}
```

## `POST /settings/alerts/deliveries/delete` — `{ "ids": ["…"] }` → `{ "deleted": ["…"] }`
## `POST /settings/alerts/deliveries/clear` — `{}` → `{ "deleted": ["…"] }` (all but `queued`)
## `POST /settings/alerts/deliveries/restore` — `{ "ids": ["…"] }` → `{ "restored": ["…"] }`

Audit entry before each write: `alerts.deliveries.delete | clear | restore`, detail = counts only.
503 when the alert store is not running. Unknown ids are ignored, never an error.
