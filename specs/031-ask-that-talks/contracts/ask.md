# Contract change: `POST /ask` → `AskAnswer`

One field is added. Everything else is unchanged, so older consoles keep working.

```text
AskAnswer
  + reply: string | null     # the model's own reply, checked and with names put back.
                             # Ends with one question about VisionGuard.
                             # null when the model is down, the writer failed,
                             # or the truth check dropped it.
    say:   string | null     # unchanged meaning. When `reply` is set, `say` is null
                             # (the question already sits at the end of `reply`).
    outcome, understood, headline, rows, note, deep_link, spans, ...  # unchanged
```

## Console and phone (P31-FR-013)

| `reply` | What the bubble shows |
|---|---|
| set | `reply` as the text, then stats/rows/spans/open-button under it, as today. The fixed sentence from `wordAnswer` is not shown. `note` still shows (it's honesty, not wording). |
| null | Exactly today's bubble: `wordAnswer` text + `say`. |

`AskTurn.said` (the chat's memory) carries `reply` when there is one, else `say`, cut to 400 characters.

The "Yes" button under `say` moves to under `reply` when the reply ends with an offer. Same rule as today: `outcome` is `answered` or `chat`, and the text ends with `?` or `؟`.

---

## Part 2: blocks and actions (added 22 Nov 2026)

```text
AskAnswer
  + blocks: AskBlock[]        # under the reply, in order. Empty = today's bubble.

AskBlock (by `kind`)
  table       { columns: {key, label}[], rows: {cells: {key: value}, ref, actions: AskAction[]}[], exportable }
  chart       { style: "bar"|"line", title, unit, points: {label, value}[] }
  clip        { cameraId, start, end, label }                 # plays via /ask/clips
  choices     { options: {label, ask}[] }                      # tap = send `ask`
  suggestions { asks: string[] }                               # next-question chips
  card        { kind: "person"|"car", title, subtitle, fields: {label, value}[], photoUrl, actions: AskAction[] }
  camera      { cameraId, feature }                            # live tile, that feature's overlay
  form        { fields: {name, kind: "date"|"range"|"zone"|"gate"|"station"|"person", label}[], query }
  timeline    { title, events: {at, label, camera}[] }
  photos      { items: {url, at, label}[] }
  live        { query, params, every }                         # re-asked via /ask/refresh
  action      AskAction                                        # a proposed change, waiting for Confirm

AskAction { id, label, summary, target, destructive, undoable, token }

POST /ask/actions   { id, target, token }  ->  { done, message (note code), undo: AskAction|null }
POST /ask/refresh   { query, params }      ->  { headline, rows, blocks }   # no model
```
