# Contracts

## Box → Gemini (one call)
Input: prompt + 1 mosaic (medium) or 3 alert frames (high). Output, JSON schema enforced:
`{"rooms":[{"tile":1-9,"text":"<= 25 words, activity and scene only"}]}` or `{"text": "..."}` for alerts.
The prompt forbids names, ages, identities. A note whose text contains an enrolled name is dropped with reason `named_person`.

## Box → Supabase
- `POST /rest/v1/note` (upsert on `id`), service key from `.env` only.
- `PUT /storage/v1/object/alert-frames/<site>/<alert_id>/<n>.jpg`.
Failure → stays in the outbox; the health stage says `cloud_unreachable since HH:MM`.

## Phone/console → function `ask`
`POST /functions/v1/ask {"question": "...", "day": "YYYY-MM-DD"}` → `{"answer": "...", "notes": [{"camera","at","text"}], "model"}`. Answers only from returned notes; "nothing on record" when none.

## Engine API (wire, camelCase)
`GET /health` gains stage `cloud` with `state`, `reason`, `resetsAt`, `usedToday`, `limitToday`.
`GET /cloud/notes?camera=` → latest notes for a camera, each with `model`, `at`, `source`.
