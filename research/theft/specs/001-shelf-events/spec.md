# Feature Specification: Shelf Events

**Feature Branch**: `001-shelf-events`
**Created**: 2026-09-22
**Status**: Draft
**Input**: Phase 1, step one — what happened at the shelf. A list of events, each
saying take or put-back, when, and what the item was. Ends in a window: load a
video, watch the item in the hand get boxed, and see how many and what kind.

## Why this feature

The previous project asked whether body movement alone can separate concealment
from normal handling. Measured honestly, the answer was no: AUC 0.6373 on the
published test set, and 0% of thefts caught at any false-alert rate a shop could
live with. Pocketing your own phone and concealing an unpaid item are the same
seventeen joint positions.

So stop scoring behaviour and watch the item instead. Take-vs-Pay compares two
moments — what left the shelf, and what was paid for. This spec is the first
half of the first half: **just the shelf, just the events**. No person attached,
no basket, no till, no accusation. It exists to find out whether those events can
be produced at all, and with what error, before anything is built on top.

## User Scenarios & Testing

### Primary story

Mohamed opens a window and loads a video of someone at a shelf. It plays. When
the person is holding something, a box appears around the item in their hand and
follows it, and a panel at the side says how many items it is and what kind —
or says unknown. Behind the window, the same run writes down every take and
put-back it saw, and a separate command scores all of it against what a human
marked by eye. Nobody is named. Nothing is called theft.

**Acceptance scenarios**

1. **Given** a video is loaded, **When** a person is holding an item, **Then** a
   box is drawn around the item and stays on it while it is held, and the side
   panel shows a count and a kind for it.
2. **Given** the item cannot be made out, **When** the panel updates, **Then** it
   says unknown rather than a guess, and says which part is unknown — the count,
   the kind, or both.
3. **Given** footage a human has marked with every item leaving or returning to
   the shelf, **When** the run is scored, **Then** it prints a catch rate and a
   wrong rate for **takes**, for **put-backs**, for **item-in-hand**, for
   **kind**, and for **count** — five pairs, never one figure.
4. **Given** someone is holding two of the same thing, **When** the panel
   updates, **Then** the count says two, and being right about the kind and
   wrong about the count is recorded as a miss on count and a hit on kind.
5. **Given** a question this footage cannot answer — a take that never comes
   back, a false-alert rate with no idle footage — **When** the write-up is
   produced, **Then** it says so plainly and says what footage would settle it.
6. **Given** a completed scoring run, **When** it is repeated with the network
   switched off, **Then** every number comes out identical from the cache.

### Edge cases

- A hand comes out of the shelf empty. **Measured in MERL: 3 in 5 do.** There
  must be no box, no shot, and no charge against the quota.
- A hand holds something that never came off a shelf — a phone, a wallet, keys.
- The item is held behind the body, or the hand leaves frame while holding it.
- Two items are held in two hands, or one hand holds two different things.
- A shelf change with no hand near it: a restock, a nudged box, a lighting shift.
- The naming service is rate-limited or the free quota runs out mid-run — the run
  resumes from the cache rather than starting over.
- Nothing happens in the whole clip. An empty result and a failed run must not
  look alike, in the window or in the numbers.

## Requirements

### What the run produces

- **001-FR-001**: System MUST produce a list of shelf events, each carrying a
  direction (take or put-back), the time bracket it happened in, which part of
  the shelf it happened in, and what the item was.
- **001-FR-002**: Each event MUST carry the **bracket** between the last moment
  the shelf was seen unoccluded before it and the first moment after, not a
  single instant. A shelf is only observed when nobody is standing in front of
  it, and naming a precise second would claim precision the footage cannot give.
- **001-FR-003**: Five things MUST be scored separately, each with its own catch
  rate and wrong rate, on its own stated sample size: takes, put-backs,
  item-in-hand, kind, and count. A single combined accuracy figure MUST NOT be
  reported anywhere for this feature.

### Seeing the item

- **001-FR-004**: A shot MUST be taken when an item is detected **in a hand** —
  not when a hand retracts. In MERL, 1,621 hands retract and only 674 are ever
  holding anything.
- **001-FR-005**: The crop sent for identification MUST be the item in the hand,
  and its size in pixels MUST be recorded with the answer it produced.
- **001-FR-006**: Identification MUST return two answers, scored apart: **how
  many** items, and **what kind** they are. Either may be unknown on its own.
- **001-FR-007**: The model MUST be offered the shelf's product list and the
  option "unknown", and MUST also be asked the same crop with no list, so the
  value of the list is measured on this footage rather than carried from a paper.
- **001-FR-008**: System MUST report accuracy **against the size of the crop in
  pixels**, so the width at which the answer stops being worth having is read off
  the data. No size threshold may be decreed in advance.
- **001-FR-009**: The unknown rate MUST be reported for count and for kind as a
  first-class number, never as a footnote.

### The window

- **001-FR-010**: Users MUST be able to load a video file and watch it play with
  a box drawn around the item in a hand, following it while it is held.
- **001-FR-011**: The side panel MUST show, for the item currently boxed: how
  many, what kind, and the moment in the video it was seen.
- **001-FR-012**: The window MUST attach what it shows to **a moment**, not to a
  person. It MUST NOT total items across a visit, show a running basket, label
  or number the people on screen, or use the word thief or any equivalent.
- **001-FR-013**: When identification is unavailable — quota spent, service down,
  crop too small — the window MUST say which, and MUST NOT show a blank box as
  though nothing was held.

### Honesty

- **001-FR-014**: A human MUST label a sample by eye before any model number is
  reported, and the human's own result on that sample MUST be printed beside the
  model's as the ceiling.
- **001-FR-015**: The pass/fail line for each of the five scored things MUST be
  written down after the human labelling and **before** any model is run,
  together with the reason for that number.
- **001-FR-016**: Every raw model response MUST be cached to disk, keyed on the
  crop and the prompt, so the same question is never paid for twice and a scoring
  run can be repeated offline months later.
- **001-FR-017**: Where a number cannot be measured on the available footage, the
  write-up MUST say which number, why not, and how much footage of what kind
  would settle it.
- **001-FR-018**: Every number MUST record the footage, the model version and the
  prompt version that produced it, and re-running on the same footage MUST
  produce identical numbers.

## Success Criteria

- **SC-001**: Mohamed loads a MERL clip, presses play, and sees a box on the item
  in the person's hand with a count and a kind beside it, without typing a
  command or editing a file.
- **SC-002**: The result shows **ten numbers, not one**: a catch rate and a wrong
  rate each for takes, put-backs, item-in-hand, kind and count, each with the
  size of the sample it came from.
- **SC-003**: Every number printed has a command beside it, and running that
  command twice gives the same number to the last digit.
- **SC-004**: The size of the human-labelled sample is stated, and no model score
  appears anywhere without the human's score on the same clips next to it.
- **SC-005**: Someone watching the window could not mistake it for a list of what
  a customer is carrying. It shows a moment, never a total and never a person.
- **SC-006**: The write-up names everything that could not be measured on this
  footage and says how much footage of what kind each one needs.
- **SC-007**: A full scoring run repeated with the network off produces identical
  numbers from the cache.
- **SC-008**: The kind and count results are readable as a curve against crop
  size, so anyone can see at what pixel width each answer stops being useful.

## Out of scope

- Attaching an event to a person, and anything that needs one: baskets,
  trolleys, tracking, re-identification, totals across a visit.
- The checkout, the till, and any comparison between what was taken and what was
  paid for. That is phase 2.
- Alerts, notifications, thresholds for acting, and any human workflow.
- **Matching two crops without naming them.** Dropped from this spec on 22 Sep;
  it may come back as its own, since if it worked nothing would need an API key.
- Video other than MERL Shopping. No footage of real customers is collected.
- Anything intended to ship. MERL is research and education only.
- A false-alert rate per camera-hour. There is no idle footage in this data; see
  001-FR-017.

## Constitution check

| Principle | How this feature satisfies it |
|---|---|
| I. A number or nothing | Five scored things, each with its own number, sample size and command. 001-FR-003, SC-002. |
| II. Never claim precision the data cannot give | No per-hour false-alert figure — the shelf is occupied almost continuously here. Events carry brackets, not instants. 001-FR-002, 001-FR-017. |
| III. Suspiciously good means broken | Any of the five scoring at or above 0.90 is investigated as a leak before it is reported. |
| IV. Never a random split | MERL's own subject split is used — 60 train / 18 val / 28 test by subject id — so people are split whole. |
| V. Nothing on screen says "thief" | The window shows a moment and an item. No person is labelled, nothing is totalled, no accusation appears. 001-FR-012, SC-005. |
| VI. Same clip, same answer | Seeds fixed, model and prompt versions recorded beside each number, every raw response cached. 001-FR-016, 001-FR-018, SC-007. |
| VII. Holds up in a shop it has never seen | Scored on MERL's held-out test subjects. **The unseen-shop number does not exist yet** and is named as missing, not estimated — MERL is one staged shelf in a lab, two metres from an overhead camera. |
| Boundaries — licences | MERL is research and education only, recorded in `docs/DATA_NOTES.md`. |
| Boundaries — before a real shop | Nothing here goes near a shop. No footage of real customers is collected, kept or shown. |

Open and deliberately not settled here: `TODO(UNKNOWN_ITEM_POLICY)` in the
constitution — what the *system* does when it cannot name an item. This spec
measures how often that happens and shows it honestly; it does not decide what
to do about it.

## Assumptions

Decided without being told, so they can be challenged.

- **Takes and put-backs stay in the spec.** "The end of this spec should be a
  GUI" is read as the window being added, not as the first two pieces being
  removed. If they are meant to go, say so and the spec halves.
- **Item-in-hand becomes a scored piece of its own**, not plumbing, because MERL
  labels it: 674 `Inspect Product` instances are ground truth for a hand holding
  a product. It is the only one of the five that has ground truth already.
- **Claude labels the sample first; Mohamed spot-checks about 30.** The
  constitution asks for a human ceiling; this buys one for half an hour of his
  time instead of two. A material disagreement means relabelling by hand.
- **The pass/fail line is set after labelling, before any code runs**, as a
  fraction of what the human managed. A bar set against nothing is a guess.
- **MERL's takes count.** Its shoppers take an item, inspect it and put it back.
  That take is a real take. Every quotation of the number says it covers takes
  that come back and says nothing about an item that leaves the shop.
- **The product list is written by eye** from MERL's shelf, since MERL ships no
  product labels.
- **"How many" is expected to be the hard half.** A tub in an outstretched hand
  measures about 30 x 30 px in MERL. Telling two from one at that size may not
  work at all, which is why count is scored apart from kind rather than with it.
