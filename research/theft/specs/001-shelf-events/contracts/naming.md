# Contract: asking what the item is

The one place this project touches a network. Everything about it is written
down here because a result that cannot be re-created is not a result.

---

## What goes out

One image and one question. The image is the crop PNG for a `HeldItem`'s
`best_frame` — the item in the hand, nothing else.

Two prompts per crop, both asked, both cached separately (001-FR-007):

**A — with the list**

> This is a close crop of something a person is holding at a shop shelf.
> Which of these products is it?
> `{the shelf's product list, one per line}`
> If it is none of them, or you cannot tell, answer unknown.
> How many of that item is the person holding? If you cannot tell how many,
> answer unknown for the count.
> Answer the count and the kind separately. Being unsure of one does not mean
> being unsure of the other.

**B — without the list**

The same, with the list and the line above it removed.

**Settings**: temperature 0, and a response schema so the reply is structured
rather than parsed out of prose. Temperature 0 is set because a narrower
distribution is better than a wider one — it is **not** offered as determinism.
See research.md §6.

---

## What comes back

```json
{ "count": 2, "kind": "crisps" }
```

- `count`: a whole number, or `null` for unknown.
- `kind`: a string, or `null` for unknown.
- **They are independent.** `{"count": 2, "kind": null}` and
  `{"count": null, "kind": "crisps"}` are both valid and both get recorded.
  The model is told this in the prompt, and the schema allows it.

Anything else — prose, a refusal, malformed JSON, a truncated reply — becomes
`count=null, kind=null`. It is **not** a crash and **not** a retry. The raw
bytes are kept on disk and can be read later.

---

## Caching

```
key = sha256(crop PNG bytes + prompt_version + model_id + which_prompt)
```

`which_prompt` is A (with the list) or B (without). **Corrected 22 Sep 2026**:
this line previously read `sha256(crop + prompt_version + model_id)`, which
contradicted "both cached separately" three paragraphs above. Implemented
literally, it made prompt B read back prompt A's answer, and the report
printed two identical tables -- which reads as "the product list makes no
difference" and would have been an artifact of the cache, not a result.

1. Key exists on disk → return it. **No network call is made.**
2. Key does not exist → call, **write the raw reply to disk first**, then parse.
   A parse bug must never cost a second call.
3. A key is never overwritten. The first answer stands.

`prompt_version` is bumped whenever the wording above changes, which makes old
answers unreachable rather than silently mixed with new ones.

`tests/test_naming.py` asserts that a warm cache makes zero network calls, by
pointing the client at something that raises if it is touched.

---

## When the quota runs out

The free-tier limit is per account and Google no longer publishes it — Mohamed
reads his own off <https://aistudio.google.com/rate-limit> (research.md §9).
So the contract is written to survive any limit:

- A quota error **stops the run cleanly** and prints how many items were done
  and how many are left.
- Everything already answered stays cached. The next run resumes; it does not
  start over.
- In the window, a quota error shows as *"identification unavailable — quota"*
  in the side panel. It must never render as an empty box, as though the hand
  were empty (001-FR-013).

---

## What this contract will not do

- No retry loop on a bad answer. A retry until the model says something usable
  is how a measurement becomes a wish.
- No sending anything but the crop. Not the whole frame, not the person, not the
  video id.
- No free-text kind reaching a score. Kinds are folded to the product list
  before scoring; anything that will not fold counts as unknown, and how often
  that happens is itself reported.


---

## How much is sent, and why it is this little

**Rewritten 22 Sep 2026 at Mohamed's request, prompt version 1 -> 2.** The
prompts are now three lines each. The rule: two pieces of information per
image, and nothing spent on anything else.

    Item in the hand, seen from directly above.
    Answer separately: what kind it is (1-3 words), and how many are held.
    Use null for either one you cannot tell. Do not guess.

Prompt A adds the product list and swaps the first question for "which of
these it is".

Also set: `max_output_tokens = 256`, and `thinking_budget = 0` where the model
accepts it, because on the 3.x models most output tokens go on reasoning and
there is nothing here to reason about.

**What this does not fix.** The free tier stopped this project on a cap on the
*number of requests*, not on their size:

    quotaId:    GenerateRequestsPerDayPerProjectPerModel-FreeTier
    quotaValue: 20

Twenty calls per day, per model, whatever each one contains. A shorter prompt
does not buy a twenty-first call. It makes each call cheaper and faster, and
it is what any metered tier would charge for, which is reason enough -- but
the thing that governs how fast this project can gather a sample is the
request count, and the only levers on it are a paid tier, more days, or fewer
crops.
