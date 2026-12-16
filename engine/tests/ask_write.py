"""Measure Ask's writer on the real local model (spec 031).

    python engine/tests/ask_write.py                  # every question once
    python engine/tests/ask_write.py --repeat 5       # variety: same question 5x
    python engine/tests/ask_write.py --set smalltalk  # one set only

Runs real questions through `MockStore.ask` (the test fixture site's data, so
this lives with the tests and is never run on a customer box) with the
real `LocalParser`, so the chooser, the lookup, the writer and the truth
check all run exactly as they do on a site. Prints every reply and, at the
end:

    shown      replies that passed the truth check (SC-002 wants every
               shown reply true - that is the check's job; this is how
               often the model gets past it)
    dropped    replies the check stopped, with the fact it stopped them on
    variety    distinct wordings over --repeat askings (SC-003)
    seconds    per answer, chooser + lookup + writer (SC-006)

Nothing leaves the machine. Not a test: it needs the 3 GB model and a GPU.
"""

from __future__ import annotations

import argparse
import collections
import pathlib
import statistics
import sys
import time

ENGINE = pathlib.Path(__file__).resolve().parents[1]
if str(ENGINE) not in sys.path:
    sys.path.insert(0, str(ENGINE))

SETS: dict[str, list[str]] = {
    "lookups": [
        "who came late today in Grade 7?",
        "مين اتأخر النهارده في Grade 8؟",
        "how many people are in the cafeteria right now?",
        "فيه حد دخل منطقة ممنوعة النهارده؟",
        "which cars are inside now?",
        "kam 3arabeya da5alet el naharda?",
        "is everything working?",
        "Is Layla Ahmed registered?",
    ],
    "batch1": [
        "who came late today?",
        "how many people are on site now?",
        "is anyone away from their work station?",
        "is the swimming pool zone paused?",
        "what needs my attention?",
        "أنهي ساعة كانت زحمة النهاردة؟",
    ],
    "smalltalk": [
        "hello",
        "I'm so tired today",
        "صباح الخير يا باشا",
        "el match embare7 kan gamed",
        "thanks, that helped",
        "how's your day going?",
    ],
    "refusals": [
        "what's the weather tomorrow?",
        "send an email to the manager",
        "any gun seen at the gate?",
        "why do people come late?",
    ],
}


#: Whole conversations, the history carried the way the chat carries it
#: (`askChat.ts::historyOf`: what was asked, and Ask's reply). The first is
#: Mohamed's, 22 Nov 2026: every reply opened "I'm doing well, thanks for
#: asking" and the last one looped.
CHATS: list[list[str]] = [
    ["how are you my man", "what's your name", "hi", "are you okay ?"],
    ["hello", "who came late today?", "and who is absent?", "thanks",
     "how's your day"],
    ["صباح الخير", "عامل ايه", "مين اتأخر النهارده؟", "شكرا يا باشا"],
    # Context: each message leans on the one before it.
    ["who came late today?", "and yesterday?", "is that a lot?",
     "ok what about the work stations", "which one is empty?", "yes"],
    ["فيه حد في المنطقة الممنوعة؟", "امتى دخل؟", "طيب والمحطات؟",
     "تمام، أنا تعبان النهارده", "ماشي شكرا"],
]


def _chat(store, parser, chats, stop_all) -> int:
    from vg.api import schemas as S
    from vg.ask.writer import repeated_sentences

    repeats = 0
    try:
        for chat in chats:
            print("=== conversation")
            history: list[S.AskTurn] = []
            said_before: list[str] = []
            for question in chat:
                answer = store.ask(question, "measure", parser=parser,
                                   history=history[-10:])
                said = answer.reply or answer.say
                verdict = store.audit(1)[0].detail.rsplit("-> ", 1)[-1]
                again = repeated_sentences(said or "", said_before)
                repeats += len(again)
                print(f"  > {question}\n    {said or '(no reply: ' + verdict + ')'}"
                      + (f"\n    !! repeated: {again}" if again else ""))
                history.append(S.AskTurn(asked=question,
                                         said=(said or None) and said[:400]))
                if said:
                    said_before.append(said)
            print()
    finally:
        stop_all()
    print(f"sentences repeated from earlier replies: {repeats}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--set", choices=sorted(SETS), default=None)
    ap.add_argument("--repeat", type=int, default=1)
    ap.add_argument("--chat", action="store_true",
                    help="run whole conversations, history carried like the app")
    args = ap.parse_args()

    from vg import config as vgconfig
    from fixture_store import MockStore
    from vg.ask.local import (LOAD_SECONDS, LocalParser, menu_for, model_for,
                              stop_all)
    from vg.ask.menu import PARAM_NAMES, QUERIES, QUERY_IDS

    cfg = vgconfig.load()
    model = model_for(cfg.ask.local)
    started = time.monotonic()
    while model.state == "starting" and time.monotonic() - started < LOAD_SECONDS + 5:
        time.sleep(0.2)
    if model.state != "ready":
        print(f"The local model did not start: {model.reason}")
        return 2
    print(f"loaded {cfg.ask.local.weights.name} in {time.monotonic() - started:.1f} s\n")

    store = MockStore()
    unlimited = vgconfig.AskConfig(plan="unlimited")
    store._ask_config = lambda: unlimited  # type: ignore[method-assign]
    parser = LocalParser(
        model=model, query_ids=QUERY_IDS, param_names=PARAM_NAMES,
        instructions=menu_for(QUERIES, {"areas": store._ask_places(),
                                        "groups": store._ask_groups()}),
        timeout_seconds=60)

    if args.chat:
        return _chat(store, parser, CHATS, stop_all)

    names = [args.set] if args.set else list(SETS)
    shown = dropped = unwritten = 0
    reasons: collections.Counter[str] = collections.Counter()
    seconds: list[float] = []
    variety: list[tuple[int, int]] = []
    try:
        for name in names:
            print(f"=== {name}")
            for question in SETS[name]:
                replies = []
                for _ in range(args.repeat):
                    t0 = time.monotonic()
                    answer = store.ask(question, "measure", parser=parser)
                    seconds.append(time.monotonic() - t0)
                    verdict = store.audit(1)[0].detail.rsplit("-> ", 1)[-1]
                    if answer.reply:
                        shown += 1
                        replies.append(answer.reply)
                    elif verdict.startswith("reply dropped"):
                        dropped += 1
                        reasons[verdict] += 1
                    else:
                        unwritten += 1
                    print(f"  Q: {question}\n     [{answer.outcome.value}] "
                          f"{answer.reply or '(no reply: ' + verdict + ')'}"
                          f"   {seconds[-1]:.1f} s")
                if args.repeat > 1:
                    variety.append((len(set(replies)), len(replies)))
            print()
    finally:
        stop_all()

    total = shown + dropped + unwritten
    print(f"shown    {shown}/{total}")
    print(f"dropped  {dropped}/{total}  {dict(reasons)}")
    print(f"unwritten {unwritten}/{total}")
    if seconds:
        print(f"seconds  median {statistics.median(seconds):.1f}, "
              f"slowest {max(seconds):.1f}")
    if variety:
        full = sum(1 for d, n in variety if n and d == n)
        print(f"variety  {full}/{len(variety)} questions got all-different wordings")
    return 0


if __name__ == "__main__":
    sys.exit(main())
