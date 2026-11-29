# Data model: Website sign-in and box list

## In the directory (one SQLite file)

| Table | Fields | Notes |
|---|---|---|
| `account` | `id`, `email` (unique, case-insensitive), `name`, `kind` (`owner` \| `customer`), `password_hash`, `disabled` | Created by the owner. Password hash uses the engine's scheme. |
| `session` | `token_hash`, `account_id`, `last_used` | Opaque token; only its hash is stored. 12 hours unused ends it. |
| `invite` | `token_hash`, `account_id`, `expires_at`, `used` | The first-sign-in link (24 h, one use). Also used to re-issue a forgotten password. |
| `site` | `id`, `name`, `customer`, `secret_hash`, `created_at` | `secret_hash` checks the box's reports. |
| `access` | `account_id`, `site_id`, `alerts` (yes/no) | Who may open a site, and who gets its outage messages. Removing a row ends access at once. |
| `report` | `site_id` (unique), `received_at`, `body` (JSON, the whitelist only) | The latest report. **`received_at` is the directory's clock**, never the box's. |
| `outage` | `id`, `site_id`, `since`, `down_sent_at`, `back_at`, `back_sent_at` | One row per outage; at most one open per site. This is what makes it "one message each". |
| `ticket_used` | `ticket_id`, `expires_at` | Not needed for correctness (the box rejects replays itself); kept so the directory refuses to mint a second ticket for the same request. Rows are deleted after expiry. |
| `audit` | `at`, `actor`, `action`, `subject`, `detail` | Written **before** the change: account created/disabled, access given/removed, site created, ticket issued. |
| `push_sub` | `account_id`, `endpoint`, `keys` | Slice 5 only. |

### Rules

- A customer account can read only `site` rows it has an `access` row for. The owner reads all. Decided in one place on the server (`vgdir/app.py`), by path.
- A site is **Never reported** (no `report` row), **Online** (`received_at` within 5 minutes), or **Offline since T** (an open `outage` row; T is `outage.since`).
- When offline, every field shown comes from the last `report.body` and is labelled "as of `received_at`".

### State changes

```
no report ──first report──▶ online
online ──5 min silence (directory up ≥5 min)──▶ offline  (outage opened, "down" mail)
offline ──any valid report──▶ online                     (outage closed, "back" mail)
```

## On the box

One row in the existing settings store, key `website_link`:

| Field | Meaning |
|---|---|
| `url` | the directory's address |
| `site_id` | this box's site |
| `secret` | sent with each report |
| `ticket_key` | the directory's public key for checking tickets |
| `last_ok_at`, `last_error` | for System Health: when the last report went through, or why not |

Plus, in memory only: the ids of tickets already used in the last 120 s.

**No change** to `app_user`, roles, sessions or the licence.
