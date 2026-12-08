# Research: Free cloud trial (8 Dec 2026, firecrawl)

Full source table: `docs/research/2026-12-08-free-cloud-trial.md`.

| Decision | Why | Rejected |
|---|---|---|
| Jetson calls Gemini directly | Fewer parts; works if Supabase is down; key already on the box for Ask | Cloud function in the middle (one more hop, more code) |
| Gemini 3.5 Flash-Lite for sweeps and alerts | Free, Egypt supported, pricing page says free of charge (V) | Hydrogen for sweeps (save it for summary) |
| Sweep image at `media_resolution` medium (560 tokens); alert frames high (1120) | Gemini 3+ bills images by resolution, not size: low 280 / medium 560 / high 1120 / ultra 2240 (docs.cloud.google.com image-understanding). 3×3 tiles need detail; alerts need more | Low (tiles too coarse) |
| Real limits read on our own project before switch-on (gate G1) | Google publishes none; our project once got 20/day (spec 010 evidence) | Trusting the 500/day figure |
| Count by Pacific day | RPD resets midnight Pacific = 10:00 Cairo (ai.google.dev rate-limits, V) | Cairo day (would double-spend at 10:00) |
| Gemini Embedding, 768 numbers | Free tier, separate per-model limit (unpublished); 768 keeps the table small | 3072 (4× storage, no need) |
| Supabase second free project | No card, pgvector, Storage, functions, pg_cron; the box keeps it awake | Neon (fallback), Render, Workers |
| HNSW cosine index + `match_notes` rpc | Supabase's documented pattern (supabase.com/docs/guides/ai/semantic-search) | Plain word search (owner chose meaning search) |
| 7-day clean-up: pg_cron calls a function that deletes through the Storage API | pg_cron + pg_net can call functions on a schedule (supabase.com/docs/guides/functions/schedule-functions); deleting `storage.objects` rows by SQL leaves the files (E, Supabase guidance) | SQL-only delete |
| No blur | Owner decision 8 Dec 2026; accepts the free tier's terms | Faces or faces+heads blur (dropped) |

**Daily token estimate (E):** 288 × ~600 + 160 × ~3,400 ≈ 0.7 M tokens; far below any per-minute token limit if spread evenly.

## Real free limits on our own project (read by the owner in AI Studio, 8 Dec 2026)

| Model | Per minute | Tokens/min | Per day | Use in the trial |
|---|---|---|---|---|
| Gemini 3.5 Flash-Lite | 15 | 250K | **500** | sweeps (288) + alerts (≤160) = 448 |
| Gemini 3.1 Flash-Lite | 15 | 250K | **500** | second pool: overflow for sweeps **and** alerts (a Gemini model, not Gemma) |
| Gemma 4 26B / 31B | 30 | **16K** | 14,400 each | last overflow, sweeps only |
| Gemini 4 Hydrogen | 5 | 250K | **20** | daily summary (1) + up to 19 questions; then Gemma 4 31B answers, labelled |
| Gemini Embedding 1 / 2 | 100 | 30K | **1,000** each | **one vector per sweep picture or alert (≤448/day)**, not per room (30 cameras × 72 sweeps = 2,160 would not fit). Never mix the two models' vectors |

So the owner's 500/day was right for Flash-Lite. The tight ones are Hydrogen (20/day) and embeddings (1,000/day).
