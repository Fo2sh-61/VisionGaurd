"""The truth check: a reply the model wrote may only state facts it was given.

Spec 031 (P31-FR-002). The model writes Ask's reply in its own words; this
module decides whether those words can be shown. It does not judge wording,
tone or grammar - the model is free in all of that. It looks only for the
things that make an answer untrue:

    numbers        "3 people", "٣ أشخاص", "three", "تلاتة", "talata"
    clock times    "08:05", "8.05", "٨:٠٥"
    placeholders   PERSON_2, PLATE_1 - somebody the result never named
    site names     a camera, area, zone, station or group

Every one found in the reply must also appear in `allowed` - the facts block
plus the question and the conversation. The first one that does not is
returned, and the caller shows the plain result instead (rule 4/5).

Pure: text in, verdict out. No model, no store, nothing to mock.

Known limit, said rather than hidden: a reply that states a fact *in words*
with no number or name - "nobody was late" over a result of three - is not
caught here. The writer's instructions forbid it and the facts block states
counts outright; a check for it would need to understand the sentence.
"""

from __future__ import annotations

import re

from vg.ask.mask import normalise

#: Placeholders, read before `normalise` casefolds them.
_PLACEHOLDER = re.compile(r"\b(?:PERSON(?:_UNCLEAR)?|PLATE)_\d+\b")

#: "8:05", "08.05", "8:05pm" - read after digits are folded to ASCII.
_TIME = re.compile(r"(?<![\d.:])(\d{1,2})[:.](\d{2})(?!\d)(?![.:]\d)")

#: Integers and decimals; "1,234" is one number. Not digits inside a word:
#: Franco-Arabic writes letters with them ("et2a5aro", "3ashara").
_NUMBER = re.compile(r"(?<![^\W\d_])(?:\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)(?![^\W\d_])")

#: Number words, as `normalise` leaves them (taa marbuta -> haa, alef folded).
#: English "one" is special-cased below: "no one", "anyone", "this one" are
#: not counts.
_WORDS: dict[str, int] = {
    # English
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11,
    "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15,
    "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19,
    "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "hundred": 100,
    "dozen": 12,
    # Egyptian / standard Arabic
    "اتنين": 2, "اثنين": 2, "اثنان": 2, "تلاته": 3, "ثلاثه": 3, "تلات": 3,
    "ثلاث": 3, "اربعه": 4, "اربع": 4, "خمسه": 5, "خمس": 5, "سته": 6,
    # Not "ست" (a lady), "سبع" (a lion) or "تمن" (a price): words a reply
    # uses for other things would drop good replies for nothing.
    "سبعه": 7, "تمانيه": 8, "ثمانيه": 8,
    "تسعه": 9, "تسع": 9, "عشره": 10, "عشر": 10, "عشرين": 20, "عشرون": 20,
    "تلاتين": 30, "ثلاثين": 30, "اربعين": 40, "خمسين": 50, "ميه": 100,
    "مائه": 100, "مية": 100,
    # Franco-Arabic
    "etneen": 2, "itnein": 2, "etnen": 2, "talata": 3, "talat": 3,
    "arba3a": 4, "arba3": 4, "khamsa": 5, "5amsa": 5, "setta": 6,
    "sab3a": 7, "tamanya": 8, "tes3a": 9, "3ashara": 10, "3ashra": 10,
    "3eshreen": 20,
}

#: "one" after these is a pronoun, not a count.
_NOT_A_COUNT = frozenset({"no", "any", "some", "every", "each", "the", "this",
                          "that", "which", "another", "other", "last", "next"})

_WORD = re.compile(r"[\w']+", re.UNICODE)


def _canon(number: str) -> str:
    """One spelling per value: "1,234" and "1234.0" are both "1234"."""
    value = float(number.replace(",", ""))
    return str(int(value)) if value == int(value) else f"{value:g}"


def _times(folded: str) -> tuple[set[str], str]:
    """Clock times found, as "H:MM" with the hour also in 12-hour form, and
    the text with them cut out so their digits are not read again."""
    found: set[str] = set()

    def take(m: re.Match[str]) -> str:
        hour, minute = int(m.group(1)), m.group(2)
        if hour <= 23 and int(minute) <= 59:
            found.add(f"{hour}:{minute}")
            found.add(f"{hour % 12 or 12}:{minute}")
            return " "
        return m.group(0)

    return found, _TIME.sub(take, folded)


def _numbers(folded: str) -> set[str]:
    found = {_canon(n) for n in _NUMBER.findall(folded)}
    words = _WORD.findall(folded)
    for i, word in enumerate(words):
        value = _WORDS.get(word)
        if value is None:
            continue
        if word == "one" and (
                (i > 0 and words[i - 1] in _NOT_A_COUNT)
                or (i + 1 < len(words) and words[i + 1] in {"of", "more", "another"})):
            continue
        found.add(str(value))
    return found


def facts_in(text: str) -> tuple[set[str], set[str], set[str]]:
    """(placeholders, times, numbers) stated in `text`."""
    placeholders = set(_PLACEHOLDER.findall(text))
    folded = normalise(_PLACEHOLDER.sub(" ", text))
    times, rest = _times(folded)
    numbers = _numbers(rest)
    return placeholders, times, numbers


def check(reply: str, allowed: str,
          site_names: list[str] | tuple[str, ...] = ()) -> tuple[bool, str | None]:
    """Is every fact in `reply` also in `allowed`?

    Returns `(True, None)`, or `(False, what)` naming the first fact that has
    no source - which goes into the audit row, so a dropped reply can be
    understood later.
    """
    r_place, r_times, r_numbers = facts_in(reply)
    a_place, a_times, a_numbers = facts_in(allowed)
    # A time's parts are allowed as plain numbers too: "at 8" over "08:05".
    for t in a_times:
        h, m = t.split(":")
        a_numbers.update({h, str(int(m))})
    # A decimal may be said rounded: "about 94%" over 93.6%.
    for n in list(a_numbers):
        if "." in n:
            a_numbers.add(str(round(float(n))))

    for p in sorted(r_place):
        if p not in a_place:
            return False, p
    for t in sorted(r_times):
        if t not in a_times:
            return False, t
    for n in sorted(r_numbers, key=lambda s: (len(s), s)):
        if n not in a_numbers:
            return False, n

    folded_reply = f" {normalise(reply)} "
    folded_allowed = f" {normalise(allowed)} "
    # Longest first, so "Gate 2" is judged before "Gate".
    for name in sorted({n for n in site_names if n and n.strip()},
                       key=len, reverse=True):
        folded = normalise(name)
        pattern = re.compile(rf"(?<!\w){re.escape(folded)}(?!\w)")
        if pattern.search(folded_reply) and not pattern.search(folded_allowed):
            return False, name
    return True, None
