"""The writer: Ask's reply in the model's own words, from the real result.

Spec 031 (P31-FR-001). The parser chose a lookup and the store ran it; this
module turns what came back into a short reply a person would write, and
refuses to let anything untrue through:

    facts_for(...)   the result as plain lines, names masked as PERSON_n
    WRITER_RULES     what the model is told, once, cached by llama.cpp
    reply_for(...)   write -> truth.check -> put the names back -> reply

Like the parser, the writer is handed text and nothing else. It cannot reach
the store, a frame or a face. The names it sees are placeholders; the real
ones go back in only after the check has passed.

Nothing here decides what is true. The facts block is built by code from the
lookup's own result; the model only words it, and `truth.check` drops any
reply that states a number, time, person or place the block did not.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from datetime import timedelta, timezone
from typing import Callable

from vg.ask.mask import mask, normalise
from vg.ask.truth import check

log = logging.getLogger(__name__)

_TOKEN = re.compile(r"\b(?:PERSON(?:_UNCLEAR)?|PLATE)_\d+\b")

#: Lookups whose row labels are people's names. Attendance in person mode
#: labels its rows with dates instead; `_DATE` keeps those as they are.
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
PERSON_ROWS = frozenset({"attendance", "people_seen", "group_roster",
                         "person_directory"})
#: Lookups whose row labels are plates.
PLATE_ROWS = frozenset({"vehicle_passes", "vehicles_inside",
                        "vehicle_registered"})
#: How a lookup marks a person in its own fact lines (`menu.py`).
_PERSON_MARK = re.compile(r"\{person:([^{}]*)\}")

#: Parameters that carry a person or a plate.
_NAME_PARAMS = frozenset({"subject", "person", "name", "plate"})

#: Rows shown to the model. A long list is summarised by count; the full list
#: is under the reply on screen anyway.
MAX_ROWS = 30

#: The rules, sent as the system prompt of the writing call. Fixed text, so
#: llama.cpp keeps it cached in the writer's own slot.
WRITER_RULES = """\
You are Ask, the assistant inside VisionGuard, a camera system that watches a site: attendance at the gates by face, people counting, restricted zones, work stations, car plates at the gates, cameras and system health.

You write the reply a guard or manager reads. Write like a helpful colleague, not a form: short, warm, natural, 1 to 3 sentences, then ONE closing question. Answer the question that was asked first, directly.

Facts:
- Use ONLY the facts in the "Facts" block. Never add a number, time, date, name, plate, camera, place or count that is not written there.
- Write numbers as digits, exactly as they appear in the facts.
- People and plates appear as PERSON_1, PLATE_2 and so on. Copy them exactly; never translate, change or invent one.
- If nothing is listed, say plainly that nothing was found. Nothing found is not the same as "not running": say which one the facts say.
- If the facts say a feature is off, not running, not in this version or needs an administrator, say that plainly and kindly, with the reason given.
- Counting across cameras is not de-duplicated: never say "exactly" or "unique" about it.
- Never claim you did something (sent, saved, changed, called). You only read. If asked to do something, say where on the screen they can do it themselves.
- Never mention the words lookup, facts, rows, entries, data block or database. The person sees a list under your reply; you may say "the list below".

The closing question:
- End with exactly one question that offers ONE specific next thing VisionGuard can show, tied to what was just said: late arrivals -> their week or who is still absent; a zone entry -> the clip or who it was; cars -> which are still inside; a camera problem -> the other cameras in that area.
- Small talk ("I'm tired", "how's your day", football): reply like a friendly person first, then tie your question to what they said (tired -> offer to show how the shift has gone at the gates; football -> offer to show who is still on site tonight; morning greeting -> offer who has arrived so far).
- Tired, stressed, sad or sick: show sympathy first, in their dialect ("ربنا يقويك", "معلش، سلامتك", "sorry to hear that, take it easy"), never "glad to hear".
- In small talk nothing was looked up: never say how the site is (quiet, busy, all fine, running well, nothing new). Only offer to look.
- Answer what the NEW message actually says. Asked your name or who you are: you are Ask, VisionGuard's assistant. Asked how you are: answer that, once. Said thanks: you're welcome. Do not answer a question they did not ask.
- Every reply in fresh words: never reuse an opening, sentence or offer from earlier in the conversation, and never say the same thing twice in one reply.
- Offer system health only when they talk about something not working.
- Never repeat a closing question you already asked in this conversation.

Pieces under the reply (optional). After the reply, you may add up to three lines, each on its own line, nothing after them:
SHOW: chart   - when the facts say a chart is available and they asked for a chart or graph, or the answer is numbers per hour, per day or per area.
SHOW: table   - only when the facts say a table is available and the list helps (who, which, several items). When you show a table, do NOT list its rows in the reply: say the answer in one sentence (how many, who stands out) and let the table hold the rest.
CHOICES: a | b | c   - when your closing question asks them to choose: 2 to 4 short answers they can tap, in their language (e.g. "Cars | People", "Today | Yesterday | This week").
NEXT: question | question   - up to 3 short questions they might ask next, in their language, about things VisionGuard can show, tied to this conversation.
Labels follow the same fact rules as the reply.

Language: write in the language named in the request.
- Never assume whether the person is a man or a woman: in Arabic use the usual masculine "you" (تحب، عايز), never feminine forms (تحبي، بيكي).
- Egyptian Arabic in Arabic letters: everyday Egyptian, e.g. "النهارده اتأخر 3 من Grade 7. تحب تشوف مين لسه ماجاش؟"
- Franco-Arabic: Egyptian Arabic in Latin letters and digits for letters, e.g. "el naharda da5al 12 3arabeya. 3ayez teshoof meen lessa gowa?"
Plain words, no lists, no headings, no markdown.
"""

#: What the router's label means, when there is no lookup. Without it a
#: refusal reads "I don't see any gun" when the truth is "weapon detection is
#: not in this version".
_KIND = {
    "weapons": "Weapon (knife and gun) detection is not in this version of VisionGuard.",
    "action": "They asked Ask to DO something. Ask only reads; it cannot send, save, change or delete. Say where they can do it themselves.",
    "why": "They asked WHY people behave as they do. VisionGuard sees what happened, not the reasons.",
    "future": "They asked about the future. VisionGuard only knows what has already happened.",
    "opinion": "They asked for an opinion. Ask answers with what the cameras recorded, not opinions.",
    "private": "They asked for private details VisionGuard does not keep.",
    "off_topic": "Not about the site at all. Reply kindly and briefly, then offer something about the site.",
    "chat": "Small talk. Nothing was looked up. Reply to what they said.",
    "unclear": "The question could mean more than one thing. Ask which they meant.",
}

#: Each lookup in plain words, for the facts block.
_PLAIN = {
    "attendance": "attendance", "headcount": "people counting",
    "zone_breaches": "entries into restricted zones",
    "vehicle_passes": "car passes", "vehicles_inside": "cars inside",
    "gate_totals": "gate totals", "vehicle_registered": "the car register",
    "person_path": "where the person went", "people_seen": "people seen",
    "person_history": "the person's attendance history",
    "person_directory": "the people directory", "group_roster": "the group",
    "system_state": "system health", "station_status": "work stations",
    "zone_status": "restricted zones now", "attention_now": "alerts waiting",
    "count_trend": "headcount over time", "lost_item": "lost items",
}

#: What a lookup's list is, so the writer does not have to guess.
_LISTS = {
    "attendance": "people of the group or person asked about, each with their status today (on_time, late, absent, excused)",
    "headcount": "areas with their live headcount",
    "zone_breaches": "entries into restricted zones: zone, time, camera",
    "vehicle_passes": "car passes at the gates: plate, time, gate",
    "vehicles_inside": "cars inside now: plate, when it entered, gate",
    "gate_totals": "the gates",
    "vehicle_registered": "matching cars in the register",
    "person_path": "where the person was seen, in order",
    "people_seen": "people recognised there that day",
    "person_history": "the person's days",
    "person_directory": "matching people in the directory",
    "group_roster": "members of the group",
    "system_state": "every camera, with when its last picture arrived",
    "station_status": "work stations with their state now (on, away, absent) and minutes in that state",
    "zone_status": "restricted zones, on or paused",
    "attention_now": "alerts waiting to be acknowledged: what, when, how serious",
    "count_trend": "headcount per hour or per day",
}

#: What each Ask outcome means, for the model. Wording for people lives in the
#: console; this is a description for the writer, never shown on screen.
_SITUATION = {
    "answered": "The lookup ran. These are its real results.",
    "chat": "Small talk. Nothing was looked up. Reply to what they said.",
    "unsupported": "This is outside what VisionGuard can see or knows.",
    "needs_detail": "The question is missing a detail before anything can be looked up.",
    "unavailable": "The answer cannot be given right now.",
}

#: The Ask notes, described for the model. Codes not listed are passed as
#: their code and arguments, which a model reads well enough.
_NOTES = {
    "ask.unsupported": "Not something Ask can look up. Offer the nearest thing it can.",
    "ask.needs_detail": "Missing detail: {parameter}. Ask for it.",
    "ask.unknown_person": "Nobody called {name} is enrolled. Do not guess who was meant.",
    "ask.cloud_unavailable": "Not available right now. Reason: {reason}",
    "ask.not_recorded": "This feature records nothing, so there is no history to search. Offer its page.",
    "ask.adminsOnly": "Only an administrator can see this.",
    "ask.notInPlan": "The feature '{feature}' is not in this site's plan. An administrator can upgrade.",
    "ask.notSetUp": "The feature '{feature}' is not set up on this site.",
    "ask.words_left_site": "",
}


def _clock(at, today: str) -> str:
    """An Instant as the site's local "HH:MM", with the date when it is not
    today. Facts are written the way a reply would say them."""
    if at is None:
        return ""
    local = at.utc.astimezone(timezone(timedelta(minutes=at.tz_offset_minutes)))
    day = local.date().isoformat()
    return local.strftime("%H:%M") if day == today else f"{day} {local:%H:%M}"


def _number(value: float | None) -> str:
    if value is None:
        return "unknown"
    return str(int(value)) if float(value).is_integer() else f"{value:g}"


def _metric(m) -> str:
    label = m.label or m.key
    if m.unit == "text" or m.value is None:
        return f"{label}: {m.text or 'unknown'}"
    if m.unit in ("ratio", "percent"):
        # Both are fractions on the wire (format.ts multiplies by 100).
        # A share, said the way a person says it.
        return f"{label}: {_number(round(m.value * 100, 1))}%"
    unit = {"percent": "%", "seconds": " seconds"}.get(m.unit, "")
    out = f"{label}: {_number(m.value)}{unit}"
    if m.total is not None:
        out += f" of {_number(m.total)}"
    return out


def _row(r, today: str, label: str | None = None) -> str:
    parts = [label if label is not None else (r.label or "(no name)")]
    if getattr(r, "status", None):
        parts.append(str(r.status))
    if getattr(r, "minutes", None) is not None:
        # "late, 27 minutes" was read as "has been there for 27 minutes".
        parts.append(f"late by {r.minutes} minutes" if r.status == "late"
                     else f"for {r.minutes} minutes")
    if r.at is not None:
        parts.append(f"at {_clock(r.at, today)}")
    if r.camera:
        parts.append(f"at {r.camera}")
    if r.note is not None:
        parts.append(f"({r.note.code})")
    return ", ".join(parts)


def _note(note, hide) -> str:
    if note is None:
        return ""
    # A name in a note ("nobody called X") is hidden like any other name.
    args = {k: hide(str(v)) if k in ("name", "person", "plate") else v
            for k, v in note.args.items()}
    text = _NOTES.get(note.code)
    if text is None:
        shown = ", ".join(f"{k}={v}" for k, v in args.items())
        return f"{note.code}" + (f" ({shown})" if shown else "")
    try:
        return text.format(**args)
    except (KeyError, IndexError):
        return text


def facts_for(outcome: str, query: str | None, params: dict[str, str],
              headline, rows, note, dictionary, today: str, *,
              kind: str | None = None, extra: list[str] | None = None,
              summary: str | None = None,
              ) -> tuple[str, dict[str, str]]:
    """The result as the lines the model may state, names masked.

    Returns the text and the placeholders used in it (to put names back).
    Built from the lookup's own result: nothing here comes from a model.
    `kind` is the router's label; `extra` the lookup's own fact lines.
    """
    # Names are hidden VALUE BY VALUE, never by masking the finished text:
    # the dictionary matches by sound, and run over these sentences it once
    # turned the word "answer" into a person ("Nassar") whom the model then
    # named in a reply about a zone.
    used: dict[str, str] = {}
    spare = iter(range(901, 10_000))

    def hide(value: str, person: bool = False) -> str:
        value = value.strip()
        if not value or _TOKEN.fullmatch(value):
            return value
        masked_value, found = mask(value, dictionary)
        used.update(found)
        if person and masked_value == value and not _DATE.fullmatch(value):
            # A row of a people lookup IS a person, even one the directory
            # does not know (a demo row): hidden with a number no directory
            # name uses.
            token = next((t for t, real in used.items() if real == value), None)
            if token is None:
                token = f"PERSON_{next(spare)}"
                used[token] = value
            return token
        return masked_value

    situation = _SITUATION.get(outcome, outcome)
    if not query and kind in _KIND:
        situation = _KIND[kind]
    lines = [f"Situation: {situation}"]
    if outcome != "answered" and query:
        # Live, 22 Nov 2026: "who came late?" routed to a person called
        # "everyone", and the reply said "nothing was found about late
        # arrivals" while 2 were late. Nothing ran, so nothing was found or
        # not found.
        lines.append("NOTHING WAS LOOKED UP. Do not say nothing was found, "
                      "nobody, none or zero. Say why it could not be answered "
                      "(the note below) and what they can ask instead.")
    lines.append(f"Today is {today}.")
    if query:
        shown = ", ".join(
            f"{k}={hide(v) if k in _NAME_PARAMS else v}"
            for k, v in params.items() if v)
        # A plain name, never the menu id: a reply once said "station_status".
        lines.append(f"Looked up: {_PLAIN.get(query, query.replace('_', ' '))}"
                     + (f" ({shown})" if shown else ""))
    if summary:
        # The direct answer, first and in capitals: given the details alone,
        # the model once read "1 inside now" as "nobody is in the zone".
        lines.append(f"THE ANSWER: {_PERSON_MARK.sub(lambda mm: hide(mm.group(1), person=True), summary)}")
    for m in headline or []:
        lines.append(_metric(m))
    for line in extra or []:
        # A lookup marks a person in its own fact lines as {person:Name}.
        line = _PERSON_MARK.sub(lambda mm: hide(mm.group(1), person=True), line)
        # Safety net: an enrolled name written plainly in a fact line (an
        # alert's detail) is replaced by EXACT match - never by sound.
        for token, real in dictionary.values.items():
            if real and real in line:
                line = re.sub(rf"(?<!\w){re.escape(real)}(?!\w)", token, line)
                used[token] = real
        lines.append(line)
    rows = list(rows or [])
    if query and outcome == "answered" and not summary:
        what = _LISTS.get(query, "results")
        # Said outright: a small model given one row once wrote "nobody
        # entered" and then described the entry.
        if rows:
            lines.append(f"Found {len(rows)}, so if they asked whether there "
                         f"were any, the answer is YES. Each line is: {what}.")
        else:
            # Only the plain fact: given the list's description with nothing
            # in it, the model read the description out ("shows 0 plate,
            # when it entered, gate").
            lines.append("Found none. The answer is no.")
    for r in rows[:MAX_ROWS]:
        label = r.label or ""
        if query in PERSON_ROWS:
            label = hide(label, person=True)
        elif query in PLATE_ROWS:
            label = hide(label)
        lines.append("- " + _row(r, today, label or "(no name)"))
    if len(rows) > MAX_ROWS:
        lines.append(f"... and {len(rows) - MAX_ROWS} more in the list")
    described = _note(note, hide)
    if described:
        lines.append(f"Note: {described}")
    if query and outcome == "answered" and len(rows) >= 2:
        lines.append(f"A table is available ({len(rows)} lines): SHOW: table puts it under your reply.")
    return "\n".join(lines), used


def language_line(language: str) -> str:
    return f"Write the reply in {language}."


#: "Nothing found" in a reply where nothing was looked up is untrue: the
#: search never ran. Caught here as well as forbidden in the prompt.
_NOTHING_FOUND = re.compile(
    r"\b(?:nothing (?:was )?found|found nothing|no (?:one|records?|results?|data)"
    r"|nobody|none|zero)\b|مفيش|لا يوجد|محدش|ma ?fe?ee?sh|ma7adsh",
    re.IGNORECASE)


#: "Nobody", "all fine", in any of the three languages. Used when the lookup
#: DID find something (`Answer.anything`): real model, 22 Nov 2026, said
#: "مفيش حد في المنطقة الممنوعة" with one person inside, and "المحطات كلها
#: حالياً في حالة التشغيل" with one station empty.
_DENIAL = re.compile(
    r"\b(?:nobody|no ?one|none|nothing (?:to report|unusual|found)"
    r"|all (?:\w+ )?(?:are|is) (?:on|fine|ok|okay|staffed|clear|empty|quiet)"
    r"|everything (?:is|looks|seems) (?:fine|ok|okay|normal|clear))\b"
    r"|مفيش (?:أي |اي )?(?:حد|حاجه|حاجة|تنبيه|حالات)|محدش|لا يوجد|لا أحد"
    # One word may sit between: "كلها حالياً في حالة التشغيل".
    r"|كله?ا? (?:\S+ )?(?:تمام|شغال|في حال)"
    r"|كل (?:المحطات|المناطق|حاجه|حاجة|شيء) (?:\S+ )?(?:تمام|شغال|في حال)"
    r"|ma ?7add?sh|mafee?sh ?7ad|kollo tamam",
    re.IGNORECASE)


#: In small talk nothing was looked up, so a sentence saying how the site is
#: has no source: "مفيش أي حاجة ظهرت دلوقتي", "everything is running fine".
#: "No problem" / "مفيش مشكلة" is manners, not a claim, and stays.
_SITE_CLAIM = re.compile(
    r"\b(?:nothing (?:new|unusual|has|came|showed)|all (?:quiet|clear|good)"
    r"|everything (?:is|seems|looks)|(?:running|working) (?:fine|well|smoothly)"
    r"|smoothly|quiet|calm|at the gates"
    r"|no (?:alerts?|issues?|problems? (?:at|on|with)))"
    r"|مفيش (?:أي|اي)? ?(?:حاجه|حاجة|حد|تنبيه|مشاكل)|كل(?: ?حاجه| ?حاجة| شيء| شي)"
    r" (?:تمام|ماشيه|ماشية|شغال|تحت السيطره|تحت السيطرة)",
    re.IGNORECASE)


def _prune(text: str, earlier: list[str],
           small_talk: bool) -> tuple[str, list[str]]:
    """The reply without the sentences it must not say: repeats (of earlier
    replies or of itself) and, in small talk, claims about the site."""
    repeats = set(repeated_sentences(text, earlier))
    kept, cut = [], []
    for s in _sentences(text):
        if s in repeats or (small_talk and _SITE_CLAIM.search(s)):
            cut.append(s)
        else:
            kept.append(s)
    return " ".join(kept), cut


def _has_new_content(text: str, answered: bool = False) -> bool:
    """Something left worth showing. An answer needs a sentence that is not
    a question - cutting repeats once left only "Would you like to see who
    is absent too?" under "who came late?". Anything else needs a closing
    question or more than a short greeting."""
    words = re.findall(r"\w+", text or "")
    if not words:
        return False
    if answered:
        return any(not s.endswith(("?", "؟")) and len(re.findall(r"\w+", s)) >= 3
                   for s in _sentences(text))
    return text.rstrip().endswith(("?", "؟")) or len(words) > 6


@dataclass
class Pieces:
    """What the model asked to show under its reply (spec 031, part 2):
    `SHOW:` piece kinds, `CHOICES:` tappable answers, `NEXT:` questions.
    Labels are already checked and have real names back in."""

    show: set[str] = field(default_factory=set)
    choices: list[str] = field(default_factory=list)
    next: list[str] = field(default_factory=list)


_PIECE_LINE = re.compile(r"^\s*[-*]?\s*(SHOW|CHOICES|NEXT)\s*:\s*(.*)$",
                         re.IGNORECASE | re.MULTILINE)


def split_pieces(raw: str | None) -> tuple[str, Pieces]:
    """The reply without its SHOW/CHOICES/NEXT lines, and those lines read.
    A label line the model wrote inline at the end ("...? SHOW: table") is
    found too."""
    raw = raw or ""
    raw = re.sub(r"\s+(?=(?:SHOW|CHOICES|NEXT)\s*:)", "\n", raw)
    pieces = Pieces()
    for m in _PIECE_LINE.finditer(raw):
        kind, value = m.group(1).upper(), m.group(2)
        items = [v.strip() for v in re.split(r"\s*[|،,]\s*" if kind == "SHOW"
                                             else r"\s*\|\s*", value) if v.strip()]
        if kind == "SHOW":
            pieces.show |= {i.casefold() for i in items}
        elif kind == "CHOICES":
            pieces.choices += items[:4]
        else:
            pieces.next += items[:3]
    return _PIECE_LINE.sub("", raw).strip(), pieces


def reply_for(write: Callable[[str], str | None], *, user_text: str,
              allowed: str, used: dict[str, str],
              site_names: list[str],
              language: str = "",
              looked_up: bool = True,
              earlier: list[str] | None = None,
              small_talk: bool = False,
              answered: bool = False,
              anything: bool | None = None) -> tuple[str | None, str, Pieces]:
    """Write, check, unmask. Returns `(reply or None, audit note, pieces)`.

    `earlier` is what Ask already said in this chat: a sentence repeated from
    it, or twice in one reply, is cut. `small_talk`: nothing was looked up,
    so a sentence about how the site is ("nothing new came up") is cut too.

    `allowed` is everything the reply may draw a fact from: the facts block,
    the question and the conversation, all masked the same way. `used` maps
    each placeholder back to its real value. The pieces' labels are held to
    the same check, one by one; a label that fails is dropped, not the reply.
    """
    from vg.ask.parser import ParserUnavailable

    none = Pieces()

    def attempt(prompt: str) -> tuple[str | None, Pieces, str]:
        try:
            body, pieces = split_pieces(write(prompt))
            return _clean(body), pieces, ""
        except ParserUnavailable as exc:
            return None, none, f"reply not written: {exc.reason}"
        except Exception as exc:                    # noqa: BLE001 - never a 5xx
            log.warning("ask writer failed: %s", exc)
            return None, none, "reply not written: error"

    text, pieces, why = attempt(user_text)
    if text is None:
        return None, why, none
    text, cut = _prune(text, earlier or [], small_talk)
    if not _has_new_content(text, answered):
        # All it had was what it said before. One more try, told so.
        again, again_pieces, _ = attempt(
            f"{user_text}\n\nIMPORTANT: Do not repeat anything you said "
            "before. Answer only the new message, in fresh words, then ask a "
            "different question.")
        if again:
            text, _cut = _prune(again, earlier or [], small_talk)
            pieces = again_pieces
        if not _has_new_content(text, answered):
            return None, ("reply dropped: only repeated what it said before"
                          if cut else "reply dropped: no answer in it"), none
    if text and language and not _in_script(text, language):
        # A small model slides into the wrong script - Franco asked, Arabic
        # letters back. One more try with the rule said loudly; then the
        # second reply stands or falls on the truth check like any other.
        again, again_pieces, _ = attempt(
            f"{user_text}\n\nIMPORTANT: {_SCRIPT_RULE[_script(language)]}")
        if not again or not _in_script(again, language):
            # Half Arabic letters, half Latin reads as broken. The plain
            # result is better than that.
            return None, "reply dropped: wrong language", none
        text, pieces = again, again_pieces
    if not text:
        return None, "reply not written: empty", none
    if not looked_up and _NOTHING_FOUND.search(text):
        return None, "reply dropped: says nothing found, but nothing ran", none
    if anything and _DENIAL.search(text):
        # The lookup found something; a reply saying "nobody" / "all fine"
        # flips the answer, with no number in it for `check` to catch.
        return None, "reply dropped: says nothing, but there is something", none
    ok, bad = check(text, allowed, site_names)
    if not ok:
        return None, f"reply dropped: {bad}", none
    real = _unmask(text, used)
    if _TOKEN.search(real):
        return None, "reply dropped: placeholder left", none

    def fine(label: str) -> str | None:
        if len(label) > 120 or not check(label, allowed, site_names)[0]:
            return None
        if language and not _in_script(label, language):
            return None
        label = _unmask(label, used)
        return None if _TOKEN.search(label) else label

    checked = Pieces(
        show=pieces.show,
        choices=[c for c in map(fine, pieces.choices) if c],
        next=[n for n in map(fine, pieces.next) if n])
    return real, "reply ok", checked


def _unmask(text: str, used: dict[str, str]) -> str:
    """Token by token, not `unmask`'s plain replace: PERSON_1 must not eat
    the front of PERSON_12."""
    return _TOKEN.sub(lambda m: used.get(m.group(0), m.group(0)), text)


_ARABIC_LETTER = re.compile(r"[؀-ۿ]")

_SCRIPT_RULE = {
    "arabic": "Write the whole reply in Arabic letters (Egyptian Arabic).",
    "latin": "Write the whole reply in Latin letters only. Not one Arabic letter.",
}


def _script(language: str) -> str:
    return "arabic" if "Arabic letters" in language else "latin"


def _in_script(text: str, language: str) -> bool:
    """Is the reply in the script the asker wrote in? Placeholders and site
    names are ignored by being few: a reply is judged by its letters."""
    words = _TOKEN.sub(" ", text)
    arabic = len(_ARABIC_LETTER.findall(words))
    latin = len(re.findall(r"[A-Za-z]", words))
    if _script(language) == "arabic":
        return arabic >= latin
    return arabic == 0


#: A sentence ends at . ! ? ؟ or a line break; the mark stays with it.
_SENTENCE = re.compile(r"[^.!?؟\n]+[.!?؟]*")


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENTENCE.findall(text or "") if s.strip()]


def _same(a: str, b: str) -> bool:
    """Two sentences say the same thing in nearly the same words."""
    from difflib import SequenceMatcher

    fa = " ".join(re.findall(r"\w+", normalise(a)))
    fb = " ".join(re.findall(r"\w+", normalise(b)))
    if not fa or not fb:
        return False
    return fa == fb or SequenceMatcher(None, fa, fb).ratio() >= 0.85


def repeated_sentences(reply: str, earlier: list[str]) -> list[str]:
    """Sentences of `reply` already said - earlier in the chat, or earlier in
    this same reply. Mohamed, 22 Nov 2026: four replies running opened "I'm
    doing well, thanks for asking", and the last said its offer four times."""
    before = [s for text in earlier for s in _sentences(text)]
    out: list[str] = []
    seen: list[str] = []
    for s in _sentences(reply):
        if len(re.findall(r"\w+", s)) >= 3 and any(_same(s, b) for b in before + seen):
            out.append(s)
        seen.append(s)
    return out


def _clean(text: str | None) -> str:
    """Trim what a small model adds around a reply: quotes, a 'Reply:' label,
    markdown stars."""
    if not text:
        return ""
    text = text.strip().strip('"“”').strip()
    text = re.sub(r"^(?:reply|answer|ask)\s*:\s*", "", text, flags=re.I)
    text = text.replace("**", "")
    return " ".join(text.split())


__all__ = ["WRITER_RULES", "facts_for", "language_line", "reply_for",
           "MAX_ROWS"]
