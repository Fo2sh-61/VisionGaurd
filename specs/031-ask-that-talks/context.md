# Implementation context: Ask that talks

**Written by `/speckit-plan` on 2026-11-22, against commit `65f9b9f`, with uncommitted Ask conversation-history work in the tree.**

> Verify before trusting. Anchors drift: search for the symbol, not the line.

## 1. Anchors

| File | Anchor | Shape today | The edit |
|---|---|---|---|
| `engine/vg/api/store.py` | `MockStore.ask` (~L1703) | One orchestration for both stores (`test_ask.py` asserts `LiveStore.ask is MockStore.ask`). Steps: mask question + history with ONE `Dictionary` (`used` collects all placeholders) → `self._log(...)` audit row `entry` BEFORE parse → `parser.parse(masked, history=turns)` (history only if non-empty) → `say = _closing_question(parsed.say, used)` → branches: chat / unclear / unsupported / not_in_plan / adminsOnly / needs_detail / stores_nothing / unknown_person / run → each returns through inner `answer(outcome, **kw)`, which sets `say`, `note`, `audit_id`, `usage`. | Make every branch go through `answer()` (they already do), and in `answer()` call the writer once with `facts_for(...)`, run `truth.check`, unmask, and set `reply` (and `say=None` when `reply` is set). Append `-> reply ok` / `-> reply dropped: X` to `entry.detail`. Skip the writer when `spent` (quota) or the parser raised `ParserUnavailable`. |
| `engine/vg/api/store.py` | `_closing_question` (~L2146) | Unmasks `say`; drops it if a `PERSON_n`/`PLATE_n` is left over. | Reuse it for the reply's leftover-placeholder rule. |
| `engine/vg/api/store.py` | `_ask_parser`, `_ask_config`, `_ask_names/_plates/_places/_groups` | Parser built per store; places/groups give `site_words`. | Add `_ask_writer()` beside `_ask_parser()`; pass `site_words` to the check. |
| `engine/vg/api/schemas.py` | `class AskAnswer` | `say: str \| None`; docstring says "every fact is built by the console… single exception is say". | Add `reply: str \| None = None`; rewrite the docstring (the model now writes the reply, under the truth check). |
| `engine/vg/ask/local.py` | `LocalModel.start` | argv has `"-c", str(CONTEXT_TOKENS)` (6144) and `"-np", "1"`; comment says two slots would split the cache. | `-np 2`, `-c 2*CONTEXT_TOKENS`; the router body gets `"id_slot": 0`, the writer `"id_slot": 1`. Update that comment. |
| `engine/vg/ask/local.py` | `LocalParser.parse` | body: system + user (`user_text`), `temperature: 0`, `max_tokens: 260`, `cache_prompt: True`, grammar. Waits if `model.state == "starting"`. `last_tokens` set from usage. | Unchanged except `id_slot`. Copy its request/timeout/error handling into `LocalWriter.write`: no grammar, `temperature: 0.8`, `max_tokens: 220`, a random `seed`. |
| `engine/vg/ask/local.py` | `language_of`, `merge_names` | Language detection for "say"; `merge_names` joins split Arabic name tokens. | Writer reuses both. |
| `engine/vg/ask/parser.py` | `history_block`, `HISTORY_RULE`, `Turn`, `build_parser` | History text ≤1800 chars; `build_parser(vocabulary)` picks Unavailable/Cloud/Local from config. | Writer reuses `history_block`; add `build_writer()` (None unless local). |
| `engine/vg/ask/menu.py` | `QUERIES`, `Answer`, `_LICENSED_READS` | `Answer(headline: list[Metric], rows: list[AskRow])`; `AskRow.label` is a value; `reads` decides admin + licence. | + `station_status` (`reads="/stations"`, licensed), `camera_status` (`reads="/cameras"`; check the real path in `auth/deps.py`), `licence_state` (`reads="/licence"`; probably admin-only). |
| `engine/vg/ask/local.py` | `EXAMPLES`, `REFUSALS` | Router examples, one line each; `weapons` is a refusal kind with a canned-looking `say`. | Add 2–3 examples per new lookup. Don't touch the hold-out corpus. |
| `web/src/app/askWords.ts` / `mobile/src/app/askWords.ts` | `wordAnswer`, `wordMessage` | Builds `Worded {text, stats, rows, say, yes, note, open, spans, …}` from the answer. | If `a.reply`, then `text = a.reply`, `say = null`, `yes` computed from `reply`. |
| `web/src/app/askChat.ts` / mobile | `said: bot.answer.say ? …slice(0, SAID_MAX)` (~L93) | Chat memory sends `say`. | Send `reply ?? say`. |
| `web/src/services/wire.ts` / mobile | `AskAnswer` type | Mirrors schemas. | Add `reply: string \| null`. `web/scripts/check-api.ts` compares the wire types. Run it. |

## 2. Things to copy, not invent

- Model call, timeout, error → `ParserUnavailable`: copy `LocalParser.parse`.
- Test store with real data: copy the `store` fixture in `test_groups.py`; close the gallery before the tempdir.
- A fake parser in tests: see how `test_ask_chat.py` / `test_ask_history.py` pass `parser=` into `store.ask`. Do the same with `writer=`.
- Corpus runner: extend `engine/tools/ask_corpus.py` (it already has `--provider local`).
- Notes text for the facts block's `situation`: `vg.api.notes.note(code, **kw)`. Use the note's own words, don't paraphrase.

## 3. Traps

- **CRLF**: `api/*.py`, `services/*.ts`, `types.ts` are CRLF. Edit with Edit/bytes; check `git diff --stat`.
- **Uncommitted history work** in `store.py`, `parser.py`, `local.py`, `askChat.ts` is the base. Don't revert it, and commit it first (its own commit) before this feature.
- `say` today is written by the router BEFORE the result exists. Keep the router's `say` for `unclear` (its clarifying question): the writer only replaces it when it produces a passing reply.
- Masking: `said` coming back in history is re-masked in `store.ask`. A `reply` in `said` goes through the same path, so nothing extra is needed, but test it.
- `tidy()` drops ungrounded placeholders using the question + history as grounding. The truth check needs the **facts** too (a name in the result is grounded even if the question didn't say it).
- Arabic-Indic digits (٣) and number words ("تلاتة", "three", "talata") must count as numbers in the check, or the writer can slip a wrong count past it.
- `conftest` stubs `model_for`; a writer must never start the real 3 GB model in tests.
- The greeting fallback (`greeting.py`) only runs when the model is down. Leave it.
- Flaky: `test_recording` forgotten-recording and `test_lost_bag` interest-lapse under load. Rerun alone first.

## 4. Baseline

- `python -m pytest engine` → **2 failed, 2781 passed, 6 skipped, 37 errors** at `65f9b9f` + uncommitted tree (37 errors are `test_stations_endpoints` teardown; 2 fails known; see memory "known failing checks").
- Ask tests alone: 151 passed.
- New tests: `engine/tests/test_ask_truth.py`, `engine/tests/test_ask_writer.py`.

## 5. Still unknown

- The exact API paths for cameras and licence in `auth/deps.py` (decides who may ask them).
- Writer speed on the dev PC: measure first. If over 6 s, lower `max_tokens` or tighten the prompt before anything else.
- Whether `-np 2` changes the router's wide/hold-out score (it shouldn't: same prompt, own slot). Measure.
