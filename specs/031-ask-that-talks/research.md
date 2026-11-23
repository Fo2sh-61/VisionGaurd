# Research: Ask that talks

## R1 — Two model calls: one to choose the lookup, one to write the reply

- **Decision**: Keep today's choosing call as it is (temperature 0, grammar, same prompt). Add a second **writing** call after the lookup has run: free text, temperature 0.8, given the question, the conversation, and the result as masked facts.
- **Rationale**: Choosing the right lookup needs to be exact and repeatable (SC-001, measured at 95%/98%). Writing needs to vary (P31-FR-001a). One call can't be both. The writer also sees the result, which the chooser never can, because the chooser runs before the lookup.
- **Alternatives**: one call writing both (changes the measured router, needs the result before it exists); templates with random synonyms (that's still "ready-made replies", which Mohamed rejected).

## R2 — Keeping both prompts warm on one llama-server

- **Decision**: Run the server with two slots (`-np 2`, context doubled to keep 6,144 tokens each) and pin each call to its slot (`id_slot` 0 = choose, 1 = write).
- **Rationale**: With one slot, the writer's prompt would push the chooser's ~3,800-token menu out of the cache, and every question would re-read it (~+2 s). Two slots cost only the extra KV cache (tens of MB on E2B), which is the "spare power" Mohamed allowed. Cameras keep their memory.
- **Alternatives**: a second llama-server process (loads the weights twice, ~3 GB); one slot plus putting the writer prompt into the menu (a cache change = a new measurement of the router).

## R3 — The truth check

- **Decision**: A pure function `check(reply, facts, question)` → pass or the first fact it can't find. It pulls out of the reply: numbers (Western and Arabic-Indic digits, plus number words 0–20 in English/Arabic/Franco), clock times, dates, `PERSON_n`/`PLATE_n` placeholders, and any camera/area/group name the site has. Every one must appear in the facts, the question, or the conversation. Then placeholders are unmasked; any left over fails.
- **Rationale**: These are exactly the things that make an answer untrue (rule 4/5). Wording isn't checked, so the model is free in everything else.
- **On failure**: the reply is dropped and the console shows its own sentence plus the rows, as it does today. The audit entry records "reply dropped: <what>". Nothing untrue reaches the screen.
- **Alternatives**: asking the model to check itself (a 4B model grading itself isn't a check); a list of allowed words (too narrow, back to canned).

## R4 — What the writer sees

- **Decision**: A short text block built by code from `Answer` (headline + rows, with names and plates masked as placeholders, at most 30 rows, with "and N more"), plus the honest note (feature off, unavailable reason, unknown person, needs detail) when there is one. For chat and off-topic messages, the facts block is empty.
- **Rationale**: The writer may only state what the result says. Names stay on site, as today (P31-FR-003).

## R5 — When there's no model

- **Decision**: If the writer fails (model down, timeout, empty reply), `reply` is None and the console shows today's sentences. The greeting fallback (`greeting.py`) stays for when the model is down.
- **Rationale**: Honest degradation (rule 7). Spec FR-001 says "while the model is running".

## R6 — New lookups (P31-FR-004)

- **Decision**: Add three menu entries: `station_status` (who is at or away from each work station today, via `stations()`/`station()`), `camera_status` (cameras online/offline and why, via `camera_wall()`), `licence_state` (plan, days left, cameras allowed, via `licence()`). Weapons, tracking and lost bags stay as the existing "not in this version" / `stores_nothing` replies, now worded by the writer.
- **Rationale**: These are the v2 features with data that Ask can't reach today (see the console-v2 scope).
- Each new entry needs router examples in `EXAMPLES` and new rows in the **wide** corpus only.

## R7 — Fewer refusals (P31-FR-011)

- **Decision**: The writer handles every refusal kind (`off_topic`, `why`, `future`, `opinion`, `action`) with the note "outside what I can see" and the nearest lookup it can offer. The router's refusal kinds don't change; only who words the reply does.
- **Measured by**: a new 40-question `ask_refusals.yaml` set (SC-004).

## R8 — Speed on the Jetson

- **Decision**: Writer `max_tokens` 220; whole answer target ≤ 6 s (SC-006). Measured on the dev PC now and on the new Jetson when it arrives. Still one answer per request, as today (no streaming), so the API stays one round trip.
- **Risk**: on the Jetson, E2B may write at ~15–20 tokens/s, so 220 tokens ≈ 11–15 s. Mitigation: the prompt asks for 1–3 sentences (~60 tokens ≈ 3–4 s), so the cap only stops rambling.
