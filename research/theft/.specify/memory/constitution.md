<!--
Sync Impact Report
- Version change: 1.0.0 -> 1.1.0
- Modified principles: none renamed, none removed
- Added principles:
  - VI. Same clip, same answer
  - VII. It has to hold up in a shop it has never seen
- Added sections:
  - Boundaries -> "Before a real shop" (what must be true before any pilot)
  - Working rules -> false-alert ceiling is per spec; open-question marker
  - Governance (was absent; the template requires it)
- Removed sections: none
- Deferred, by the owner's decision on 2026-09-22:
  - TODO(UNKNOWN_ITEM_POLICY): what the system does when the shelf camera
    cannot name the item taken. Deferred as "discussed later". Deliberately
    left undecided here so that no spec settles it quietly.
  - No project-wide false-alert ceiling. Each spec states and argues its own.
-->
# Take-vs-Pay Constitution

Research rules. Short on purpose. These are inherited from what
`research/concealment-poc` already enforces in code and tests, because they are
the reason that project produced an answer worth trusting instead of a number
worth nothing.

## Core Principles

### I. A number or nothing

Every claim is a measurement, produced by a script in this repository, on real
data, reproducible with the command written next to it. Nothing is estimated,
rounded up, or carried over from a paper unless it says so.

If something could not be measured, the write-up says so plainly and says why.
"Not measured" is a finding. A guess dressed as a result is the one outcome
this project cannot survive.

### II. Never claim precision the data cannot give

No system-wide accuracy or false-alert figure without footage that supports it.
A rate measured over minutes is not a rate. Where the sample is too small, say
how much footage would settle it instead of printing a decimal point.

### III. Suspiciously good means broken

Any headline result at or above 0.90 raises a leak alarm and gets investigated
before it gets reported. This rule already saved the previous project once: an
AUC of 0.9524 on 13 clips became 0.5857 with more data. It was noise.

### IV. Never a random split

People, incidents and recording sessions are split whole. The same event filmed
twice never straddles train and test. Thresholds are chosen away from the test
set, and the optimistic version is printed beside the honest one so the gap is
visible.

### V. Nothing on screen says "thief"

The system reports what it saw, not what it concluded about a person. "Flagged
for review", never an accusation. A human decides, always. False alarms stay in
the record.

### VI. Same clip, same answer

Run the same footage through the same code twice and the numbers come out
identical. Seeds are fixed, file listings are sorted, the model and prompt
version that produced a score are written next to it, and every raw API reply
is kept on disk so a score can be rebuilt without paying for it again.

A number that moves while nothing changed is not a number. If a result cannot
be reproduced from this repository on the same data, it is withdrawn, not
explained.

### VII. It has to hold up in a shop it has never seen

Every headline result is reported twice: once on footage that resembles what it
learned from, and once on a camera, a shop or a time of day it has never seen.
Both go in the write-up, side by side, and the harder one is the one quoted
outside it.

The gap between them is the finding, not an embarrassment to be smoothed. The
previous project scored 0.6635 with incidents held out and 0.6010 with a whole
camera held out — same model, same data, one number honest about a new shop and
one not. A result that exists only on the easy split has not been shown to work.

## Boundaries

**This project is standalone.** It lives under `E:\VisionGuard\research\` for
convenience only. It imports nothing from VisionGuard, changes nothing in it,
and VisionGuard's constitution and AGENTS.md do not apply here. Integration, if
it ever happens, is a separate decision taken after the numbers are consistent.

**Data licences are respected and stated.** MERL Shopping is research and
educational use only — fine for finding out whether an idea works, not a
foundation to ship on. Any dataset used gets a line in `docs/DATA_NOTES.md`
saying what it is, what its licence permits, and where its own README is wrong.

**Synthetic data is not evidence.** Footage where the person who generated it
also decided what theft looks like teaches the animation, not the behaviour.

**Before a real shop.** This stays research until the numbers are steady. A
pilot in a working supermarket does not begin until four things are written
down and true: footage and faces are kept for a stated period and then deleted;
it is written who may open a clip, and there is a record of who did; a person
makes every decision about another person, and the system only shows them what
it saw; and the evidence behind every flag is kept, including the flags that
turned out to be wrong. These are not a later phase of a pilot. A pilot without
them is not one this project approves.

## Working rules

- Every fix to a bug found by running the code ships with its regression test.
- `python -m pytest` green, and pyflakes clean, before any task is called done.
- Raw API responses are cached to disk, so scoring can be redone without paying
  again and so a result can be re-checked months later.
- There is no project-wide false-alert ceiling. Each spec sets its own before
  building, says why that number, and measures against it. A ceiling chosen
  after seeing the results is not a ceiling.
- Specs are short. Fill the template's sections and stop.
- Requirement numbering is per spec, prefixed with the spec number.
- Not yet decided: what the system does when the shelf camera cannot name the
  item that was taken. No spec settles this on its own — ask first.
  TODO(UNKNOWN_ITEM_POLICY)

## Governance

This constitution outranks every other document in this project. Where a spec,
a plan or a README disagrees with it, this file wins and the other document is
the one that gets fixed.

Changing it takes four things: the change written down with its reason; a look
at which specs, code and results it affects; Mohamed's approval; and a note of
what has to be redone because of it. Versions move MAJOR when a rule is dropped
or reversed, MINOR when a rule is added or widened, PATCH for wording that
changes nothing that is owed.

Every plan checks itself against this file before it is approved, and anything
that reports a number says which rule it met and with which command. An
exception needs Mohamed's approval, a date it expires, and one line saying what
the risk is. No exception may hide a number that could not be reproduced, quote
only the easy split, or turn a flag into an accusation.

**Version**: 1.1.0 | **Ratified**: 2026-09-22 | **Last Amended**: 2026-09-22
