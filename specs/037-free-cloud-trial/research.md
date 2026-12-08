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
