# Data model: Ask that talks

Nothing is stored. No new tables.

| Thing | Where it lives | Fields | Rules |
|---|---|---|---|
| **Facts** | built per question, in memory | `lines: list[str]` with names/plates as `PERSON_n`/`PLATE_n`; `values: set[str]` (every number, time, date, placeholder and site name in them); `situation: str` (answered / feature off / unavailable + reason / unknown person / needs detail / chat / outside) | ≤ 30 rows, then "and N more". Built only from `Answer` and the store's own note. Never from the model. |
| **Reply** | `AskAnswer.reply` | text | Must pass the check (research R3) before it's unmasked and sent. Never stored by the engine. The chat keeps it in `AskTurn.said`. |
| **Check result** | audit `detail` only | `ok` or `dropped: <first unmatched item>` | Written to the existing audit row before the answer returns. |
| **Lookups** | `vg/ask/menu.py` `QUERIES` | + `station_status`, `camera_status`, `licence_state` | Each has `reads` set to its real API path, so the admin-only and licence rules apply as they do today. |
