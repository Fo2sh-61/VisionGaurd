"""
ReportGenerator — Movement Tracking Report PDF (User Story 2, FR-012).

Five-section professional PDF built with reportlab:

  1. Identity header   — profile photo, name, role/dept, staff/student ID
  2. Movement timeline — per-sighting row: camera, timestamp, thumbnail,
                         confidence score + label (PRIMARY content)
  3. Route summary     — plain-language narrative of the path
  4. Uncertain section — grey-background entries below threshold
  5. Metadata footer   — operator, query time, cameras, window, parent ID

Zero-sighting case produces a single-page "No sightings above confidence
threshold found" report — never an empty PDF.

The generator accepts either a `SessionResult` (realtime) or a
`QueryResult` (historical) as its first argument; both expose the fields
needed for the footer (`started_at` / `submitted_at`, `camera_ids`,
etc.) via duck typing rather than a shared base class, so we read those
attributes defensively.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    Image,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from .enroll_db import EnrolledPerson
from .sighting import Sighting


_THUMB_WIDTH_CM = 3.2
_THUMB_HEIGHT_CM = 2.4


def _fmt_ts(ts: datetime | None) -> str:
    if ts is None:
        return "—"
    return ts.strftime("%Y-%m-%d %H:%M:%S")


def _getattr_any(obj: Any, names: Iterable[str], default: Any = None) -> Any:
    for n in names:
        if hasattr(obj, n):
            return getattr(obj, n)
    return default


def _safe_image(path: Path | str | None, width_cm: float, height_cm: float) -> Any:
    """Build a reportlab Image, or a placeholder Paragraph if the file is missing."""
    styles = getSampleStyleSheet()
    if path is None:
        return Paragraph("<i>(no image)</i>", styles["BodyText"])
    p = Path(path)
    if not p.exists():
        return Paragraph("<i>(image missing)</i>", styles["BodyText"])
    try:
        return Image(str(p), width=width_cm * cm, height=height_cm * cm)
    except Exception:
        return Paragraph("<i>(image unreadable)</i>", styles["BodyText"])


def _build_identity_header(person: EnrolledPerson) -> list[Any]:
    styles = getSampleStyleSheet()
    title = Paragraph(
        "<b>Movement Tracking Report</b>",
        ParagraphStyle("title", parent=styles["Title"], alignment=0),
    )

    photo = _safe_image(person.profile_photo_path, 3.0, 3.8)
    meta = [
        [Paragraph(f"<b>Name:</b> {person.name}", styles["BodyText"])],
        [Paragraph(f"<b>Role:</b> {person.role}", styles["BodyText"])],
        [Paragraph(f"<b>Department:</b> {person.department}", styles["BodyText"])],
        [Paragraph(f"<b>ID:</b> {person.staff_student_id}", styles["BodyText"])],
    ]
    meta_tbl = Table(meta, colWidths=[10 * cm])
    meta_tbl.setStyle(TableStyle([
        ("BOX", (0, 0), (-1, -1), 0.25, colors.grey),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 2),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
    ]))

    header_tbl = Table(
        [[photo, meta_tbl]],
        colWidths=[3.6 * cm, 11 * cm],
    )
    header_tbl.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))
    return [title, Spacer(1, 0.3 * cm), header_tbl, Spacer(1, 0.5 * cm)]


def _label_color(label: str) -> colors.Color:
    return {
        "HIGH": colors.HexColor("#2e7d32"),     # green
        "MEDIUM": colors.HexColor("#f9a825"),   # amber
        "LOW": colors.HexColor("#ef6c00"),      # orange
        "UNCERTAIN": colors.HexColor("#616161"),  # grey
    }.get(label, colors.black)


def _sighting_rows(
    sightings: list[Sighting], include_header: bool,
) -> list[list[Any]]:
    styles = getSampleStyleSheet()
    rows: list[list[Any]] = []
    if include_header:
        rows.append([
            Paragraph("<b>Camera</b>", styles["BodyText"]),
            Paragraph("<b>Timestamp</b>", styles["BodyText"]),
            Paragraph("<b>Thumbnail</b>", styles["BodyText"]),
            Paragraph("<b>Score</b>", styles["BodyText"]),
            Paragraph("<b>Label</b>", styles["BodyText"]),
        ])
    for s in sightings:
        thumb = _safe_image(s.thumbnail_path, _THUMB_WIDTH_CM, _THUMB_HEIGHT_CM)
        label_style = ParagraphStyle(
            f"label-{s.sighting_id}",
            parent=styles["BodyText"],
            textColor=_label_color(s.confidence_label),
            fontName="Helvetica-Bold",
        )
        rows.append([
            Paragraph(s.camera_display_name, styles["BodyText"]),
            Paragraph(_fmt_ts(s.timestamp), styles["BodyText"]),
            thumb,
            Paragraph(f"{s.confidence_score:.2f}", styles["BodyText"]),
            Paragraph(s.confidence_label, label_style),
        ])
    return rows


def _build_movement_timeline(confirmed: list[Sighting]) -> list[Any]:
    styles = getSampleStyleSheet()
    story: list[Any] = [
        Paragraph("<b>Movement Timeline</b>", styles["Heading2"]),
    ]
    if not confirmed:
        story.append(Paragraph(
            "<i>No sightings above confidence threshold found.</i>",
            styles["BodyText"],
        ))
        story.append(Spacer(1, 0.3 * cm))
        return story

    rows = _sighting_rows(confirmed, include_header=True)
    tbl = Table(
        rows,
        colWidths=[3.5 * cm, 3.8 * cm, 4.0 * cm, 1.8 * cm, 2.4 * cm],
        repeatRows=1,
    )
    tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1976d2")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ALIGN", (0, 0), (-1, -1), "LEFT"),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    story.append(tbl)
    story.append(Spacer(1, 0.4 * cm))
    return story


def _build_route_summary(confirmed: list[Sighting]) -> list[Any]:
    styles = getSampleStyleSheet()
    if not confirmed:
        return []
    ordered = sorted(confirmed, key=lambda s: s.timestamp)
    parts: list[str] = []
    parts.append(
        f"First seen at <b>{ordered[0].camera_display_name}</b> "
        f"at {_fmt_ts(ordered[0].timestamp)}."
    )
    for s in ordered[1:-1]:
        parts.append(
            f"Then at <b>{s.camera_display_name}</b> at {_fmt_ts(s.timestamp)}."
        )
    if len(ordered) >= 2:
        parts.append(
            f"Last seen at <b>{ordered[-1].camera_display_name}</b> "
            f"at {_fmt_ts(ordered[-1].timestamp)}."
        )
    body = " ".join(parts)
    return [
        Paragraph("<b>Route Summary</b>", styles["Heading2"]),
        Paragraph(body, styles["BodyText"]),
        Spacer(1, 0.4 * cm),
    ]


def _build_uncertain_section(uncertain: list[Sighting]) -> list[Any]:
    if not uncertain:
        return []
    styles = getSampleStyleSheet()
    story: list[Any] = [
        PageBreak(),
        Paragraph("<b>Uncertain Sightings</b>", styles["Heading2"]),
        Paragraph(
            "<i>These detections fell below the confidence threshold and "
            "MUST be operator-verified before acting on them.</i>",
            styles["BodyText"],
        ),
        Spacer(1, 0.2 * cm),
    ]
    rows = _sighting_rows(
        sorted(uncertain, key=lambda s: s.timestamp),
        include_header=True,
    )
    tbl = Table(
        rows,
        colWidths=[3.5 * cm, 3.8 * cm, 4.0 * cm, 1.8 * cm, 2.4 * cm],
        repeatRows=1,
    )
    tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#eeeeee")),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#9e9e9e")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    story.append(tbl)
    story.append(Spacer(1, 0.4 * cm))
    return story


def _build_metadata_footer(
    parent: Any,
    person: EnrolledPerson,
    mode: str,
) -> list[Any]:
    styles = getSampleStyleSheet()
    operator = _getattr_any(parent, ["operator"], "unknown")
    parent_id = _getattr_any(parent, ["session_id", "query_id"], "unknown")
    started = _getattr_any(parent, ["started_at", "submitted_at"])
    ended = _getattr_any(parent, ["stopped_at", "completed_at"])
    cam_ids = _getattr_any(parent, ["camera_ids"], [])
    window_start = _getattr_any(parent, ["time_window_start"])
    window_end = _getattr_any(parent, ["time_window_end"])

    rows = [
        ["Mode",               mode],
        ["Report ID",          parent_id],
        ["Operator",           operator],
        ["Person",             f"{person.name} ({person.staff_student_id})"],
        ["Cameras",            ", ".join(cam_ids) or "—"],
        ["Started at",         _fmt_ts(started) if isinstance(started, datetime) else "—"],
        ["Completed at",       _fmt_ts(ended) if isinstance(ended, datetime) else "—"],
    ]
    if window_start is not None or window_end is not None:
        rows.append(["Time window", f"{_fmt_ts(window_start)} → {_fmt_ts(window_end)}"])
    tbl = Table(rows, colWidths=[4.5 * cm, 11 * cm])
    tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f5f5f5")),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    return [
        PageBreak(),
        Paragraph("<b>Query Metadata</b>", styles["Heading2"]),
        tbl,
    ]


class ReportGenerator:
    """Render a Movement Tracking Report PDF from a session or query result."""

    def generate_report(
        self,
        session_or_query: Any,
        person: EnrolledPerson,
        confirmed: list[Sighting],
        uncertain: list[Sighting],
        output_path: str | Path,
    ) -> Path:
        """Write the PDF to `output_path` and return the path."""
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)

        mode = (
            "historical"
            if hasattr(session_or_query, "query_id")
            else "realtime"
        )

        doc = SimpleDocTemplate(
            str(out),
            pagesize=A4,
            leftMargin=1.8 * cm,
            rightMargin=1.8 * cm,
            topMargin=1.5 * cm,
            bottomMargin=1.5 * cm,
            title="Movement Tracking Report",
            author="Smart Campus AI",
        )

        story: list[Any] = []
        story += _build_identity_header(person)
        story += _build_movement_timeline(confirmed)
        story += _build_route_summary(confirmed)
        story += _build_uncertain_section(uncertain)
        story += _build_metadata_footer(session_or_query, person, mode)

        doc.build(story)
        return out
