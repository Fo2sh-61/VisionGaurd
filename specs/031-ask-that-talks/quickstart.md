# Quickstart: checking Ask that talks

## Fast checks (no model)

```powershell
python -m pytest engine/tests/test_ask_truth.py engine/tests/test_ask_writer.py engine/tests/test_ask.py engine/tests/test_ask_history.py
python -m pytest engine
cd web; npx tsc -b --force; cd ..\mobile; npx tsc -b --force
python -m pyflakes engine/vg engine/tools engine/tests
```

Baseline before this feature: **2 failed, 2781 passed, 6 skipped, 37 errors** (all known, from stations teardown; see context.md). The count of passes must not drop.

## Real model (dev PC)

```powershell
python engine/tools/ask_corpus.py --provider local                     # wide: router >= 95%
python engine/tools/ask_corpus.py --provider local --holdout           # hold-out: >= 95%, never tuned on
python engine/tools/ask_corpus.py --provider local --write             # check pass rate, 5x variety, seconds per answer
python engine/tools/ask_corpus.py --provider local --write --set refusals   # SC-004: >= 30 of 40 answered
python engine/tools/ask_corpus.py --provider local --write --set smalltalk  # SC-005: prints replies for Mohamed to judge
```

Expected: zero shown replies with an unmatched fact (SC-002); 5 askings, 5 different wordings (SC-003); typical answer ≤ 6 s.

## By eye (Mohamed)

`.\launch.ps1 -Clip` (real data, not -Mock), then open Ask on the console and the phone:
1. "who came late today?" → a natural sentence, the rows under it, names correct.
2. Ask it again → different wording, same names.
3. "and yesterday?" → yesterday's late arrivals.
4. "I'm so tired today" → a human reply that ends with a VisionGuard question linked to it.
5. "any gun seen?" → plainly "not in this version", plus an offer.
6. While chatting, the camera wall keeps its picture rate (watch the Health page).
