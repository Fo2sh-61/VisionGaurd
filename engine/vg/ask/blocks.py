"""Interactive pieces under Ask's reply, filled by code (spec 031, part 2).

The model says which pieces it wants (`SHOW: table`); this module builds them
from the lookup's own rows. Nothing here comes from a model, so nothing here
can be untrue in a way the store's data is not.
"""

from __future__ import annotations

from vg.api import schemas as S

#: A table is offered when the list has at least this many rows: one or two
#: lines read better as a sentence.
TABLE_MIN_ROWS = 2

#: The most rows a table carries; the page has the rest.
TABLE_MAX_ROWS = 500

#: What the first column of each lookup's table holds. The console words it
#: (`v2.home.askCol.<key>`).
FIRST_COLUMN = {
    "attendance": "person", "people_seen": "person", "group_roster": "person",
    "person_directory": "person", "person_history": "day",
    "person_path": "place",
    "vehicle_passes": "plate", "vehicles_inside": "plate",
    "vehicle_registered": "plate", "gate_totals": "gate",
    "zone_breaches": "zone", "zone_status": "zone",
    "station_status": "station", "attention_now": "alert",
    "headcount": "area", "count_trend": "hour", "system_state": "camera",
}


def can_table(query: str | None, rows: list[S.AskRow]) -> bool:
    return bool(query) and len(rows) >= TABLE_MIN_ROWS


def table(query: str, rows: list[S.AskRow]) -> S.AskBlock:
    """The lookup's rows as a table, with only the columns that have values."""
    first = FIRST_COLUMN.get(query, "item")
    rows = rows[:TABLE_MAX_ROWS]
    columns = [first]
    if any(r.at for r in rows):
        columns.append("time")
    if any(r.camera and r.camera != r.label for r in rows):
        columns.append("camera")
    if any(r.status for r in rows):
        columns.append("status")
    if any(r.minutes is not None for r in rows):
        columns.append("minutes")
    if any(r.confidence is not None for r in rows):
        columns.append("confidence")

    def cells(r: S.AskRow) -> dict:
        values = {first: r.label, "time": r.at,
                  "camera": r.camera if r.camera != r.label else None,
                  "status": r.status, "minutes": r.minutes,
                  "confidence": r.confidence}
        return {c: values.get(c) for c in columns}

    return S.AskBlock(kind="table", columns=columns,
                      rows=[S.AskTableRow(cells=cells(r), ref=r.camera_id)
                            for r in rows])


#: How often the chat re-reads a live answer, in seconds: the Population
#: page's own refresh, so the two never disagree for long.
LIVE_EVERY = 10


def can_chart(chart) -> bool:
    """Worth drawing: at least two points, at least one measured."""
    return (chart is not None and len(chart.points) >= 2
            and any(v is not None for _, v in chart.points))


def chart(data) -> S.AskBlock:
    return S.AskBlock(kind="chart", style=data.style, measure=data.measure,
                      points=[S.AskPoint(label=str(k), value=v) for k, v in data.points])


def live(query: str, params: dict[str, str]) -> S.AskBlock:
    return S.AskBlock(kind="live", query=query, params=dict(params), every=LIVE_EVERY)


def rebuild(kinds: list[str], query: str, answer) -> list[S.AskBlock]:
    """The pieces a live answer shows, rebuilt from a fresh read."""
    out: list[S.AskBlock] = []
    if "table" in kinds and can_table(query, answer.rows):
        out.append(table(query, answer.rows))
    if "chart" in kinds and can_chart(answer.chart):
        out.append(chart(answer.chart))
    return out


def options(kind: str, labels: list[str]) -> S.AskBlock | None:
    """Choice buttons or next-question chips; None when there are none."""
    seen: list[str] = []
    for label in labels:
        label = label.strip().strip('"“”').strip()
        if label and label.casefold() not in {s.casefold() for s in seen}:
            seen.append(label[:120])
    if not seen:
        return None
    return S.AskBlock(kind=kind, options=[S.AskChoice(label=s, ask=s) for s in seen])
