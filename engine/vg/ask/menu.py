"""The thirteen queries Ask can run, and how each one becomes an answer.

**This file is the feature.** Adding a fourteenth query is one row here plus
its wording; nothing else in Ask changes, and nothing outside Ask changes at
all. That is the whole reason the menu is a table rather than a chain of `if`s.

Three rules hold every row, and each has a test in `test_ask.py`:

**One store call.** A `run` calls exactly one `Store` method. Two would be a
new calculation, and a calculation Ask invented is a figure no page can be
checked against.

**Data, never a signpost.** `run` returns figures or rows. "Track Ali" comes
back as Ali's stops with their cameras and times — not a link to the Track
page, which is the thing an operator can already do and the reason Ask exists.
The deep link is always *additional*. The single exemption is `stores_nothing`,
for a feature that records nothing at all, which today is lost items alone.

**No writes.** Nothing here may reach a store method that changes anything.
Ask is read-only (P12-FR-018) and a denylist test holds the line rather than a
comment asking people to be careful.

**Headline metrics are forwarded, never written.** Where the underlying query
already returns `metrics`, those are passed through unchanged — so Ask shows
what the page shows, and no new English sentence is born in the engine (P11).
Where it does not, the headline is empty and the rows speak for themselves;
the console counts them in its own language.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable
from urllib.parse import quote

from vg.api import schemas as S

#: A parameter default meaning "the site's today", resolved by the caller,
#: which is the only place that holds a clock. A literal date here would be
#: the fixed-anchor bug that emptied /breaches on 29 Aug 2026.
TODAY = "@today"


@dataclass(frozen=True)
class Param:
    """One parameter a query needs.

    `describe` is not decoration — it is what the model is told the parameter
    means, and it is the difference between "Grade 8" landing in `subject` and
    landing in `place`.
    """

    name: str
    describe: str
    required: bool = False
    default: str = ""


@dataclass(frozen=True)
class Answer:
    """What a `run` gives back: the figures and the evidence, nothing else."""

    headline: list[S.Metric] = field(default_factory=list)
    rows: list[S.AskRow] = field(default_factory=list)
    #: Plain fact lines for Ask's writer only (spec 031): what the rows are,
    #: and figures the rows do not carry ("Main gate: 12 in, 10 out"). Built
    #: from the store's own values, never shown on screen, never a model's.
    facts: list[str] = field(default_factory=list)
    #: The direct answer, said first to the writer ("1 person is inside a
    #: restricted zone right now"), and whether there IS something to report.
    #: With `anything` True, a reply saying "nobody" / "all fine" is dropped:
    #: the real model once said "nobody is in the restricted zone" while one
    #: person was (22 Nov 2026) - no number in it for `truth` to catch.
    summary: str | None = None
    anything: bool | None = None
    #: The figures a chart can draw (spec 031 part 2), from the same values:
    #: what is counted, bar or line, and (label, value) pairs.
    chart: "Chart | None" = None


@dataclass(frozen=True)
class Chart:
    """A chart's data, from a lookup's own result. `measure` is a key the
    console words (people, cars, entries, minutes). A None value is a gap:
    not measured, never drawn as zero."""

    measure: str
    style: str
    points: tuple[tuple[str, float | None], ...]


@dataclass(frozen=True)
class AskQuery:
    id: str
    describe: str
    params: tuple[Param, ...]
    #: The API path this stands for. `MockStore.ask` runs it through
    #: `auth/deps.py::requires_admin` and refuses a non-admin asker an entry
    #: that lands under an admin-only prefix (spec 022). One path
    #: (`POST /ask`) cannot be permissioned per-query, so the role stays
    #: decided by the path table and Ask is not a second place that decides it.
    reads: str
    run: Callable[[Any, dict[str, str]], Answer]
    route: Callable[[dict[str, str]], str]
    #: True only for a feature that records nothing, so there is no stored
    #: answer to return in any shape. Exempts the entry from the
    #: returns-data invariant, and it must emit `ask.not_recorded`.
    stores_nothing: bool = False
    #: A parameter needed only in some shapes of the question - a person's
    #: name when `mode` is person - or None. Checked with `required`.
    needs: Callable[[dict[str, str]], str | None] | None = None
    #: Figures that change minute to minute (a headcount, who is away): the
    #: chat re-reads them while the answer is on screen (spec 031 part 2).
    #: Never a lookup that writes an audit row per read (person_path).
    live: bool = False

    @property
    def required(self) -> tuple[str, ...]:
        return tuple(p.name for p in self.params if p.required)

    @property
    def feature(self) -> str | None:
        """The camera feature this entry reads, when a licence can leave it
        out (spec 028): car plates (`vehicles`) or work stations. Derived from
        `reads`, like the role rule, so a new entry cannot forget it."""
        for prefix, feature in _LICENSED_READS:
            if self.reads == prefix or self.reads.startswith(prefix + "/"):
                return feature
        return None


#: API prefix → the camera feature a licence decides (spec 028).
_LICENSED_READS = (("/vehicles", "vehicles"), ("/stations", "stations"))


# ---------------------------------------------------------------------------
# helpers — small, shared, and none of them build a sentence
# ---------------------------------------------------------------------------

def _q(params: dict[str, str], *names: str) -> str:
    """`?a=1&b=2` from the params that are actually set."""
    from urllib.parse import urlencode

    pairs = [(n, params[n]) for n in names if params.get(n)]
    return f"?{urlencode(pairs)}" if pairs else ""


def minutes_of(clock: str) -> int | None:
    """"08:30" -> 510. None for anything that is not a time of day.

    Accepts "8", "8:30", "08.30" and Arabic-Indic digits, because a model
    copies what the guard typed. A value that is not a time is dropped by the
    caller rather than guessed at.
    """
    import re

    text = (clock or "").strip().translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789"))
    found = re.fullmatch(r"(\d{1,2})(?:[:.](\d{2}))?", text)
    if not found:
        return None
    hours, minutes = int(found.group(1)), int(found.group(2) or 0)
    if hours > 23 or minutes > 59:
        return None
    return hours * 60 + minutes


def within(at: S.Instant | None, p: dict[str, str]) -> bool:
    """Is `at`, in the site's own time of day, inside the asked `from`-`to`?

    No range asked means everything is inside it. The site's offset comes
    with each instant, so a range means what the guard meant locally.
    """
    start, end = minutes_of(p.get("from", "")), minutes_of(p.get("to", ""))
    if start is None and end is None:
        return True
    if at is None:
        return False
    from datetime import timedelta

    local = at.utc + timedelta(minutes=at.tz_offset_minutes)
    minute = local.hour * 60 + local.minute
    return (start is None or minute >= start) and (end is None or minute < end)


def _person_row(name: str, at: S.Instant | None, camera: str | None,
                confidence: float | None = None,
                clip: S.Clip | None = None) -> S.AskRow:
    return S.AskRow(
        label=name,
        at=at,
        camera=camera,
        confidence=confidence,
        clip_url=clip.url if clip else None,
    )


# ---------------------------------------------------------------------------
# attendance
# ---------------------------------------------------------------------------

def _status(value: Any) -> str | None:
    """An enum's value as plain text, or None."""
    if value is None:
        return None
    return str(getattr(value, "value", value))


def _run_attendance(store: Any, p: dict[str, str]) -> Answer:
    result = store.attendance(p.get("mode", "group"), p.get("subject", ""),
                              p.get("date", ""))
    if result.mode == "person":
        rows = [
            S.AskRow(label=d.date, at=d.seen_at, camera=d.location,
                     status=_status(d.status), minutes=d.minutes_late or None)
            for d in result.days
        ]
    else:
        # Status and minutes late go with each row, so Ask's reply can say
        # who was late or absent rather than only who was seen (spec 031).
        # "who came late?" lists the late ones only: on a site of hundreds,
        # the late few would otherwise be lost past the rows shown.
        wanted = (p.get("status") or "").strip().casefold().replace(" ", "_")
        rows = [
            _person_row(r.person.name or "", r.seen_at, r.location,
                        r.person.confidence).model_copy(update={
                            "status": _status(r.status),
                            "minutes": r.minutes_late or None})
            for r in result.records
            if not wanted or _status(r.status) == wanted
        ]
        if wanted:
            # "who came late?" has a yes/no answer the reply must not flip.
            return Answer(headline=list(result.metrics), rows=rows,
                          summary=(f"{len(rows)} people listed as {wanted}." if rows
                                   else f"Nobody is listed as {wanted}."),
                          anything=bool(rows))
        # People by status, for a group: the register's own counts. Labels
        # are status values the console words.
        counts: dict[str, int] = {}
        for r in result.records:
            key = _status(r.status) or "unknown"
            counts[key] = counts.get(key, 0) + 1
        return Answer(headline=list(result.metrics), rows=rows,
                      chart=Chart("people", "bar",
                                  tuple((k, float(v)) for k, v in counts.items())))
    return Answer(headline=list(result.metrics), rows=rows)


# ---------------------------------------------------------------------------
# counting
# ---------------------------------------------------------------------------

def _run_headcount(store: Any, p: dict[str, str]) -> Answer:
    result = store.count(p.get("place", ""), p.get("when", "Today by hour"))
    rows = [
        S.AskRow(label=a.name, at=result.measured_at, camera=None)
        for a in result.areas
    ]
    # An area no camera measures is a gap, never a zero (rule 5).
    chart = Chart("people", "bar", tuple(
        (a.name, float(a.count) if a.live else None) for a in result.areas))
    return Answer(headline=list(result.metrics), rows=rows, chart=chart)


# ---------------------------------------------------------------------------
# restricted zones
# ---------------------------------------------------------------------------

def _run_breaches(store: Any, p: dict[str, str]) -> Answer:
    days = WINDOWS.get(p.get("window", "last7"), 7)
    rows = [
        S.AskRow(
            label=b.zone_name,
            at=b.at,
            camera=b.camera_name,
            confidence=b.confidence,
            clip_url=b.clip.url if b.clip else None,
        )
        for b in store.breaches(days)
    ]
    summary = (f"{len(rows)} entries into restricted zones in that period. So YES, "
               "someone entered." if rows else
               "No entries into restricted zones in that period.")
    per_zone: dict[str, int] = {}
    for r in rows:
        per_zone[r.label] = per_zone.get(r.label, 0) + 1
    chart = Chart("entries", "bar", tuple((z, float(n)) for z, n in per_zone.items()))
    return Answer(rows=rows, summary=summary, anything=bool(rows), chart=chart)


# ---------------------------------------------------------------------------
# periods
# ---------------------------------------------------------------------------

#: Period names the Restricted-zones page already uses, and how
#: many days back each one means. Ask must pick from this list rather than
#: invent its own, or the page it links to would show a different period from
#: the answer above it — the one thing SC-001 forbids.
WINDOWS: dict[str, int] = {
    "today": 1, "yesterday": 2, "last7": 7, "last30": 30, "last90": 90,
}


def _since(window: str) -> Any:
    """The window's start as an instant, or None for "everything"."""
    from datetime import datetime, timedelta, timezone

    days = WINDOWS.get(window)
    return None if days is None else datetime.now(timezone.utc) - timedelta(days=days)


# ---------------------------------------------------------------------------
# the gate
# ---------------------------------------------------------------------------

def _run_passes(store: Any, p: dict[str, str]) -> Answer:
    filters: dict[str, Any] = {}
    if p.get("plate"):
        filters["plate"] = p["plate"]
    if p.get("gate"):
        filters["gate"] = int(p["gate"])
    if p.get("direction"):
        filters["direction"] = p["direction"]
    if p.get("date"):
        filters["day"] = p["date"]
    # Which camera watched that gate in that direction, for the row's clip.
    # Not every store knows (the demo one does not), and that is fine: the
    # row simply offers no clip.
    camera_of = getattr(store, "gate_camera", lambda gate, direction: None)
    if p.get("from") or p.get("to"):
        # A time range needs every pass of the day, not the newest hundred.
        filters["limit"] = 1000
    rows = [
        S.AskRow(
            # The plate as it appears on the car, never the canonical form —
            # the operator is looking at a car, not at a matching key.
            label=v.plate_display,
            at=v.at,
            camera=v.gate_name,
            camera_id=camera_of(v.gate, v.direction),
            confidence=v.confidence,
        )
        for v in store.vehicle_passes(**filters)
        if within(v.at, p)
    ]
    return Answer(rows=rows)


def _run_inside(store: Any, p: dict[str, str]) -> Answer:
    rows = [
        S.AskRow(label=v.plate_display, at=v.entered, camera=str(v.entry_gate))
        for v in store.vehicles_inside()
    ]
    return Answer(rows=rows)


def _run_gate_totals(store: Any, p: dict[str, str]) -> Answer:
    gates = store.vehicle_gates(p.get("date", ""))
    rows = [S.AskRow(label=g.name, camera=g.name) for g in gates]
    facts = [
        f"{g.name}: {g.entered} cars in, {g.left} out, {g.inside} inside"
        + ("" if g.pairing_available else " (exits not matched at this gate)")
        for g in gates
    ]
    chart = Chart("cars", "bar", tuple((g.name, float(g.entered)) for g in gates))
    return Answer(rows=rows, facts=facts, chart=chart)


def _run_registered(store: Any, p: dict[str, str]) -> Answer:
    rows = [
        S.AskRow(label=v.plate_display, at=v.last_seen)
        for v in store.vehicle_register(p.get("plate", ""), "")
    ]
    return Answer(rows=rows)


# ---------------------------------------------------------------------------
# people
# ---------------------------------------------------------------------------

def _run_path(store: Any, p: dict[str, str]) -> Answer:
    """Where somebody went. **This is the shape every entry is held to.**

    "Track Ali" returns Ali's stops — each camera, when he arrived, how long,
    and how strong the evidence was. Not a summary and not a link.

    Only `anchors` are used. `appearance` stops say "the same body", never
    "this person": promoting them here would put a name on a stranger's
    movements, which is the bug that once made everybody read as one person.
    """
    skeleton = store.path_skeleton(p.get("person", ""), p.get("date", ""),
                                   p.get("actor", "ask"))
    rows = [
        S.AskRow(
            label=a.place or a.camera_name,
            at=a.at,
            camera=a.camera_name,
            camera_id=a.camera_id,
            confidence=a.score,
        )
        for a in skeleton.anchors
        if within(a.at, p)
    ]
    return Answer(rows=rows)


def _run_seen(store: Any, p: dict[str, str]) -> Answer:
    """Who was recognised at a place, and when — people, not cars.

    Faces only: a body matched by clothing is "the same body", never a name,
    so it has no row here.
    """
    rows = [
        row for row in store.seen_at(p.get("place", ""), p.get("date", ""))
        if within(row.at, p)
    ]
    return Answer(rows=rows)


def _run_history(store: Any, p: dict[str, str]) -> Answer:
    history = store.history(p.get("person", ""))
    if history is None:
        return Answer()
    rows = [
        S.AskRow(label=t.date, confidence=t.present_ratio)
        for t in history.trend
    ]
    return Answer(headline=list(history.metrics), rows=rows)


def _run_directory(store: Any, p: dict[str, str]) -> Answer:
    wanted = (p.get("person") or "").strip().casefold()
    people = [
        person for person in store.people()
        if not wanted or wanted in person.name.casefold()
    ]
    rows = [
        S.AskRow(label=person.name, at=person.last_seen,
                 camera=person.last_camera)
        for person in people
    ]
    return Answer(rows=rows)


def _run_group(store: Any, p: dict[str, str]) -> Answer:
    detail = store.group(p.get("group", ""))
    if detail is None:
        return Answer()
    rows = [
        _person_row(r.person.name or "", r.seen_at, r.location,
                    r.person.confidence)
        for r in detail.roster
    ]
    return Answer(rows=rows)


# ---------------------------------------------------------------------------
# the system itself
# ---------------------------------------------------------------------------

def _run_health(store: Any, p: dict[str, str]) -> Answer:
    health = store.health()
    rows = [
        S.AskRow(label=c.name, at=c.captured_at, camera=c.name)
        for c in health.cameras
    ]
    facts = [f"Cameras online: {health.cameras_online} of {health.cameras_total}"]
    facts += [f"{s.name}: {'working' if s.healthy else 'PROBLEM'} - {s.detail}"
              for s in health.pipeline]
    facts += [f"{c.name} is offline" + (f": {c.offline_reason}" if c.offline_reason else "")
              for c in health.cameras if c.offline][:20]
    return Answer(headline=list(health.metrics), rows=rows, facts=facts)


# ---------------------------------------------------------------------------
# spec 031, batch 1: work stations, zone status, what needs attention, counts
# over time. A person's name in a fact line is written {person:Name}, so the
# writer's facts block hides it like any other name.
# ---------------------------------------------------------------------------

def _mins(seconds: float | None) -> int | None:
    return None if seconds is None else int(round(seconds / 60))


def _run_stations(store: Any, p: dict[str, str]) -> Answer:
    wanted = (p.get("station") or "").strip().casefold()
    stations = [s for s in store.stations()
                if not wanted or wanted in s.name.casefold()]
    if wanted and not stations:
        # A station nobody drew is not "none found": ask which one.
        raise ValueError(f"no station called {wanted!r}")
    rows, facts = [], []
    for s in stations:
        rows.append(S.AskRow(label=s.name, camera=s.camera_name,
                             status=str(s.state) if s.state else None,
                             minutes=_mins(s.state_seconds) if s.state != "on" else None))
        line = f"{s.name}: now {s.state or 'unknown'}"
        if s.assignee_name:
            line += f", assigned to {{person:{s.assignee_name}}}"
        if s.state_seconds is not None:
            line += f" for {_mins(s.state_seconds)} minutes"
        if s.absent_seconds is not None:
            line += f"; empty {_mins(s.absent_seconds)} minutes today"
        if s.work_seconds is not None:
            line += f", staffed {_mins(s.work_seconds)} minutes today"
        if s.rate is not None:
            line += f", on-station rate {round(s.rate * 100)}%"
        if s.limit_minutes:
            line += f"; alerts after {s.limit_minutes} minutes empty"
        if s.unacknowledged_alert:
            line += "; an absence alert is waiting to be acknowledged"
        if s.unknown_reason:
            line += f"; cannot tell because: {s.unknown_reason}"
        facts.append(line)
    away = [s for s in stations if s.state and s.state != "on"]
    summary = (f"{len(away)} of {len(stations)} stations are NOT staffed right now: "
               + ", ".join(f"{s.name} ({s.state})" for s in away)
               if away else f"All {len(stations)} stations are staffed right now.")
    chart = Chart("empty_minutes", "bar", tuple(
        (s.name, float(_mins(s.absent_seconds)) if s.absent_seconds is not None else None)
        for s in stations))
    return Answer(rows=rows, facts=facts, summary=summary, anything=bool(away),
                  chart=chart)


def _schedule_words(z) -> str:
    mode = getattr(z.watched, "mode", None) or ""
    return {"always": "watched around the clock",
            "outsideWorking": "watched outside working hours",
            "working": "watched during working hours"}.get(
                mode, f"watched {z.schedule.start} to {z.schedule.end}"
                if getattr(z, "schedule", None) else "schedule unknown")


def _run_zone_status(store: Any, p: dict[str, str]) -> Answer:
    wanted = (p.get("zone") or "").strip().casefold()
    zones = [z for z in store.zones() if not wanted or wanted in z.name.casefold()]
    if wanted and not zones:
        raise ValueError(f"no zone called {wanted!r}")
    rows, facts = [], []
    for z in zones:
        on = "on" if z.enabled else "paused"
        rows.append(S.AskRow(label=z.name, status=on,
                             minutes=None))
        line = (f"{z.name}: {on}, {_schedule_words(z)}, "
                f"{z.in_zone_now if z.in_zone_now is not None else 'unknown'} inside now, "
                f"{z.breaches_today} entries today, alerts after "
                f"{int(z.alert_after_seconds or 0)} seconds")
        if not z.enabled and z.paused_by:
            line += f"; paused by {{person:{z.paused_by}}}"
        facts.append(line)
    inside = [z for z in zones if (z.in_zone_now or 0) > 0]
    summary = ("Right now " + ", ".join(f"{z.in_zone_now} inside {z.name}" for z in inside)
               + ". So YES, someone is inside a restricted zone." if inside else
               "Right now nobody is inside any restricted zone that is being watched.")
    return Answer(rows=rows, facts=facts, summary=summary, anything=bool(inside))


def _run_attention(store: Any, p: dict[str, str]) -> Answer:
    items = [i for i in store.attention() if not i.acknowledged]
    rows = [S.AskRow(label=i.title, at=i.at, status=str(getattr(i.severity, "value", i.severity)))
            for i in items]
    facts = [f"Waiting for someone to acknowledge: {len(items)}"]
    facts += [f"{i.title}: {i.detail}" for i in items[:30] if i.detail]
    summary = (f"{len(items)} things are waiting for attention." if items
               else "Nothing is waiting for attention.")
    return Answer(rows=rows, facts=facts, summary=summary, anything=bool(items))


def _run_count_trend(store: Any, p: dict[str, str]) -> Answer:
    place = p.get("place") or "All"
    window = "This week by day" if p.get("when") == "This week by day" else "Today by hour"
    result = store.count(place, window)
    bars = [b for b in result.bars if b.value is not None]
    # The number rides in the label: AskRow has no count field, and an hour
    # alone on screen ("11:00 —") says nothing.
    rows = [S.AskRow(label=f"{b.label} · {b.value}") for b in bars]
    facts = [f"{result.bars_title or window} for {place}: "
             + ", ".join(f"{b.label} {b.value}" for b in bars)]
    if bars:
        top = max(bars, key=lambda b: b.value)
        low = min(bars, key=lambda b: b.value)
        facts.append(f"Busiest: {top.label} with {top.value}. Quietest: {low.label} with {low.value}.")
    if not result.deduplicated:
        facts.append("Added up across cameras, not de-duplicated: an upper bound.")
    chart = Chart("people", "bar", tuple((b.label, float(b.value)) for b in bars))
    return Answer(headline=list(result.metrics), rows=rows, facts=facts, chart=chart)


# ---------------------------------------------------------------------------
# the menu
# ---------------------------------------------------------------------------

QUERIES: tuple[AskQuery, ...] = (
    AskQuery(
        id="attendance",
        describe="Who arrived, who was late or absent, and when: one person, "
                 "one group, or the whole site when no group is named. "
                 "Register data.",
        params=(
            Param("mode", "'person' for one named person, 'group' for a group "
                          "or for everyone", default="group"),
            # Not required (spec 031): "who came late today?" names no group
            # and means the whole site. Live, a blank subject IS everyone; a
            # person asked about without a name is caught by `needs` below.
            Param("subject", "the person's or group's name; leave empty for "
                             "the whole site"),
            Param("status", "'late', 'absent' or 'on_time' when the question "
                            "asks only about those"),
            Param("date", "the day being asked about, as YYYY-MM-DD",
                  default=TODAY),
        ),
        needs=lambda p: ("subject" if p.get("mode") == "person"
                         and not p.get("subject") else None),
        reads="/attendance",
        run=_run_attendance,
        route=lambda p: "/attendance" + _q(p, "mode", "subject", "date"),
    ),
    AskQuery(
        id="headcount",
        describe="How many people are in a place, or on the whole site, right "
                 "now or over a period.",
        params=(
            # "All" (spec 031): "how many people are on site?" names no area.
            # Both stores add every measured area up under that name.
            Param("place", "the area's name, e.g. 'Main entrance'; 'All' for "
                           "the whole site", default="All"),
            Param("when", "'Today by hour' or 'This week by day'",
                  default="Today by hour"),
        ),
        reads="/count",
        run=_run_headcount,
        live=True,
        route=lambda p: "/counting" + _q(p, "place", "when"),
    ),
    AskQuery(
        id="zone_breaches",
        describe="Who entered a restricted area, and when.",
        params=(Param("window", "the period: today, last7 or last30",
                      default="last7"),),
        reads="/breaches",
        run=_run_breaches,
        route=lambda p: "/intrusion" + _q(p, "window"),
    ),
    AskQuery(
        id="vehicle_passes",
        describe="Cars that passed a gate — by plate, gate, direction, day or "
                 "time of day ('cars through gate 1 between 8:00 and 8:30'). "
                 "Cars only: people at a place are people_seen.",
        params=(
            Param("plate", "the number plate, in either digit system"),
            Param("gate", "the gate number"),
            Param("direction", "'entry' or 'exit'"),
            Param("date", "the day, as YYYY-MM-DD", default=TODAY),
            Param("from", "start of a time range, HH:MM 24-hour"),
            Param("to", "end of a time range, HH:MM 24-hour"),
        ),
        reads="/vehicles/passes",
        run=_run_passes,
        # `direction` is deliberately absent: the movements tab has no
        # direction filter, and a parameter nothing reads is the decoration
        # this whole exercise was about removing.
        route=lambda p: "/vehicles" + _q(
            {**p, "tab": "movements"}, "tab", "plate", "gate", "date"),
    ),
    AskQuery(
        id="vehicles_inside",
        describe="Which cars are inside the site now and have not left.",
        params=(),
        reads="/vehicles/inside",
        run=_run_inside,
        live=True,
        route=lambda p: "/vehicles?tab=movements",
    ),
    AskQuery(
        id="gate_totals",
        describe="How many cars entered and left each gate on a day.",
        params=(Param("date", "the day, as YYYY-MM-DD", default=TODAY),),
        reads="/vehicles/gates",
        run=_run_gate_totals,
        route=lambda p: "/vehicles?tab=movements",
    ),
    AskQuery(
        id="vehicle_registered",
        describe="Whether a plate is in the register, and what it is allowed.",
        params=(Param("plate", "the number plate", required=True),),
        reads="/vehicles/register",
        run=_run_registered,
        route=lambda p: "/vehicles" + _q({**p, "tab": "register"},
                                         "tab", "plate"),
    ),
    AskQuery(
        id="person_path",
        describe="Where a named person is or was — every camera that "
                 "identified them, in order, most recent last. Use this for "
                 "ANY question about a person's location or movement: "
                 "'where is X', 'where is X now', 'track X', 'where did X "
                 "go', 'find X', 'which camera saw X'. Present tense counts: "
                 "the most recent stop is where they are.",
        params=(
            Param("person", "the person's name", required=True),
            Param("date", "the day, as YYYY-MM-DD", default=TODAY),
            Param("from", "start of a time range, HH:MM 24-hour"),
            Param("to", "end of a time range, HH:MM 24-hour"),
        ),
        reads="/path",
        run=_run_path,
        route=lambda p: "/track" + _q(p, "person", "date"),
    ),
    AskQuery(
        id="people_seen",
        describe="Which PEOPLE were recognised at a place, and when — 'who "
                 "came in through the main entrance between 8:00 and 8:30'. "
                 "People by face only; cars at a gate are vehicle_passes.",
        params=(
            Param("place", "the area's name, e.g. 'Main entrance'",
                  required=True),
            Param("date", "the day, as YYYY-MM-DD", default=TODAY),
            Param("from", "start of a time range, HH:MM 24-hour"),
            Param("to", "end of a time range, HH:MM 24-hour"),
        ),
        # Names of who came and when: the register's data, so the register's
        # rule. An IT account is refused, exactly as it is on /attendance.
        reads="/people",
        run=_run_seen,
        route=lambda p: "/attendance" + _q(p, "date"),
    ),
    AskQuery(
        id="person_history",
        describe="One person's attendance over time — days present, days "
                 "absent, the pattern.",
        params=(Param("person", "the person's name", required=True),),
        reads="/people",
        run=_run_history,
        # The page for one person's history already exists and already reads
        # the name out of its own path. Nothing to teach it.
        route=lambda p: f"/people/history/{quote(p.get('person', ''))}",
    ),
    AskQuery(
        id="person_directory",
        describe="Whether somebody is enrolled, and when they were last seen.",
        params=(Param("person", "the person's name"),),
        reads="/people",
        run=_run_directory,
        route=lambda p: "/people" + _q({"query": p.get("person", "")}, "query"),
    ),
    AskQuery(
        id="group_roster",
        describe="Who is in a class or year group, and who is present today.",
        params=(Param("group", "the group's name, e.g. 'Grade 8'",
                      required=True),),
        reads="/people",
        run=_run_group,
        route=lambda p: f"/people/groups/{quote(p.get('group', ''))}",
    ),
    AskQuery(
        id="lost_item",
        describe="A lost bag or item. Use this for any question about finding "
                 "a bag, a case or a left item.",
        params=(Param("colour", "the item's colour, if the question says one"),),
        reads="/lost",
        # Nothing to run. Bag search happens live on the tiles somebody is
        # watching and records nothing at all — no clip, no still, no history —
        # so a bag taken this morning has left no trace to search. Returning an
        # empty result would read as "no bag was found", which is a lie about a
        # search that never happened. The caller sees `stores_nothing` and says
        # so, then offers the page with the colour filled in.
        run=lambda store, p: Answer(),
        route=lambda p: "/lost-items" + _q(p, "colour"),
        stores_nothing=True,
    ),
    AskQuery(
        id="station_status",
        describe="Work stations: who is on or away from their station now, "
                 "how long a station was empty today, its on-station rate, "
                 "and absence alerts waiting.",
        params=(Param("station", "the station's name, if one is named"),),
        reads="/stations",
        run=_run_stations,
        live=True,
        route=lambda p: "/stations",
    ),
    AskQuery(
        id="zone_status",
        describe="Restricted zones as they stand: which are on or paused and "
                 "by whom, when each is watched, and whether anyone is "
                 "inside one right now.",
        params=(Param("zone", "the zone's name, if one is named"),),
        reads="/zones",
        run=_run_zone_status,
        live=True,
        route=lambda p: "/intrusion",
    ),
    AskQuery(
        id="attention_now",
        describe="What needs attention now: alerts nobody has acknowledged "
                 "yet, across every feature.",
        params=(),
        reads="/attention",
        run=_run_attention,
        live=True,
        route=lambda p: "/",
    ),
    AskQuery(
        id="count_trend",
        describe="How the headcount changed over today by hour or this week "
                 "by day: the busiest and quietest times.",
        params=(
            Param("place", "the area's name; 'All' for the whole site",
                  default="All"),
            Param("when", "'Today by hour' or 'This week by day'",
                  default="Today by hour"),
        ),
        reads="/count",
        run=_run_count_trend,
        live=True,
        route=lambda p: "/counting" + _q(p, "place", "when"),
    ),
    AskQuery(
        id="system_state",
        describe="What the system itself is doing — cameras online, what is "
                 "degraded and why.",
        params=(),
        reads="/system/health",
        run=_run_health,
        live=True,
        route=lambda p: "/system",
    ),
)

#: Every id, for the parser's schema. A model constrained to this list cannot
#: name a query nobody has.
QUERY_IDS: tuple[str, ...] = tuple(q.id for q in QUERIES)

#: Every parameter name any query takes, for the parser's schema.
#:
#: One flat set rather than a shape per query, because the schema is fixed
#: before the query is chosen. Twelve optional slots is a small price for the
#: thing it buys: a model given a NAMED field fills it, and a model given an
#: open dictionary very often does not. Measured — "how many people in the
#: Library" returned `{}` about half the time with an open `params` object and
#: `{"place": "Library"}` reliably once the slots existed.
PARAM_NAMES: tuple[str, ...] = tuple(sorted(
    {p.name for q in QUERIES for p in q.params}))


def find(query_id: str | None) -> AskQuery | None:
    """The entry with that id, or None. None is "unsupported", not an error."""
    if not query_id:
        return None
    return next((q for q in QUERIES if q.id == query_id), None)
