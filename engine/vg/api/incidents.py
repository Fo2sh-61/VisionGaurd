"""Incidents and the emergency roll call, as `LiveStore` serves them (spec 038, slice 4).

Contract: `specs/038-nursery-console/contracts/incidents-api.md`. A mixin, so
`LiveStore(IncidentsMixin, MockStore)` overrides the demo store's empties
without growing `live.py` any further.

**Incidents are derived on every read** from rows the engine already keeps
forever - room alerts, danger-area scenes, pickup rows, camera outages, roll
calls - and joined to two small overlays: who acknowledged (`attention_ack`,
the table Home already uses, so one acknowledgement answers both pages) and a
Manager's note. Nothing here is copied, so nothing can drift.

- No row names a person. The place is a room, an area, a camera or a door; the
  Pickup page keeps the names and an incident only links to it.
- `resolved` is **automatic**: acknowledged and the moment has ended. There is
  no resolve control and no resolve endpoint (owner, 16 Dec).
- A roll call is resolved when it ends; "acknowledged by" is who ended it.
  It is left out of the average response (nobody "responds" to a drill).
- Every write writes its audit entry first, and the audit detail carries ids
  and counts, never a child's name and never a note's text.
"""

from __future__ import annotations

import csv
import io
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from vg.api import schemas as S
from vg.api.store import (
    IncidentRefused,
    NothingThere,
    SubsystemUnavailable,
    TodayOnly,
)
from vg.events import rollcalls as rc

log = logging.getLogger(__name__)

ALL_KINDS = ("alone", "unconfirmed", "ratio", "danger", "camera",
             "notAuthorised", "notSure", "unknownAdult", "rollCall")

#: Kinds whose source is switched off by the owner's decision, not by a fault.
ALWAYS_UNAVAILABLE = ("unknownAdult",)

#: A note's longest length (the wire type enforces it too).
NOTE_MAX = 1000


@dataclass
class _Raw:
    """One incident before its status is worked out."""

    id: str
    kind: str
    raised: datetime
    ended: datetime | None
    place_kind: str
    place_id: str | None
    place_name: str
    ack: tuple[str, datetime] | None = None
    clip: S.Clip | None = None
    clip_reason: str | None = None
    pickup_id: str | None = None
    rollcall_id: str | None = None


def status_of(acknowledged: bool, ended: bool) -> str:
    """open: nobody answered. acknowledged: answered, the moment goes on.
    resolved: answered and the moment is over (automatic)."""
    if not acknowledged:
        return "open"
    return "resolved" if ended else "acknowledged"


def seconds_between(raised: datetime, answered: datetime) -> int:
    """Raised to answered, whole seconds, never negative."""
    return max(0, int((answered - raised).total_seconds()))


class IncidentsMixin:
    """Methods of `LiveStore`. Relies on its stores and helpers."""

    # -- small helpers -------------------------------------------------------

    def _inst(self, when):
        from vg.api.live import _instant

        return _instant(when, self.clock)

    def _need_rollcall(self):
        if getattr(self, "rollcall_store", None) is None:
            raise SubsystemUnavailable(
                getattr(self, "rollcall_error", None)
                or "The roll call record is not open, so a roll call cannot "
                   "be started or read.")
        return self.rollcall_store

    def _outages_reason(self) -> str | None:
        """Why camera outages are not being written down, or None when they are.
        Without the writer an empty "camera" count would read as "no outages"."""
        writer = getattr(self, "outage_writer", None)
        if writer is not None and getattr(writer, "alive", True):
            return None
        if writer is not None:
            return "The camera outage writer stopped."
        return (getattr(self, "outage_error", None)
                or "The camera outage writer is not running.")

    def _incidents_state(self):
        """Incidents need the alert database and nothing else; a missing room,
        pickup or zone source only removes that kind (and says so in the tiles)."""
        if self.alerts_store is None:
            return (S.DataState.UNAVAILABLE,
                    self.alerts_error
                    or "The alert database is not available, so incidents "
                       "cannot be listed. Detection is unaffected.")
        why = self._outages_reason()
        parts = []
        if why is not None:
            parts.append(f"Camera outages are not being recorded: {why}")
        for worker, what in (("rooms_worker", "Room alerts (alone, unconfirmed, ratio)"),
                             ("zones_worker", "Danger-zone alerts"),
                             ("pickup_worker", "Pickup alerts (not authorised, not sure)")):
            if getattr(self, worker, None) is None:
                parts.append(f"{what} are not being watched because that "
                             "detection is not running; older ones still list.")
        if parts:
            # Still LIVE: the other kinds are read. The reason says what is
            # missing, and the tiles list those kinds as unavailable.
            return S.DataState.LIVE, " ".join(parts)
        return S.DataState.LIVE, None

    def _range(self, from_date: str, to_date: str) -> tuple[datetime, datetime]:
        start, _ = self._day_bounds(from_date)
        _, end = self._day_bounds(to_date)
        return start, end

    def _place_name(self, camera_id: str | None) -> str:
        return self._roster_name(camera_id) or (camera_id or "")

    # -- sources -> raw incidents ---------------------------------------------

    def _room_raws(self, alerts) -> list[_Raw]:
        rooms = {r.id: r for r in self.room_store.list(include_deleted=True)}
        out = []
        for alert in alerts:
            room = rooms.get(alert.room_id)
            out.append(_Raw(
                id=(f"room:{alert.room_id}:{alert.kind}:"
                    f"{int(alert.started_at.timestamp())}"),
                kind=alert.kind, raised=alert.raised_at, ended=alert.ended_at,
                place_kind="room", place_id=alert.room_id,
                place_name=room.name if room is not None else alert.room_id))
        return out

    def _scene_raws(self, scenes) -> list[_Raw]:
        zones = ({a.id: a for a in
                  self.area_store.list(kind="zone", include_deleted=True)}
                 if self.area_store is not None else {})
        out = []
        for scene in scenes:
            zone = zones.get(scene.zone_id or "")
            # A zone told to alert after N seconds is an incident only once its
            # alert was raised (the same rule as Home). With no delay every
            # entry is one.
            if (zone is not None and (zone.alert_after_seconds or 0.0) > 0
                    and not scene.alerted):
                continue
            path, why = self.clip_for_breach(scene.id)
            clip = self._scene_clip(scene) if path is not None else None
            out.append(_Raw(
                id=f"intrusion:{scene.id}", kind="danger",
                # The alert time, so a response is measured from the alert and
                # not from the entry. Old rows fall back to the entry.
                raised=scene.alerted_at or scene.started_at,
                ended=scene.ended_at, place_kind="area",
                place_id=scene.zone_id or scene.camera_id,
                place_name=(zone.name if zone is not None
                            else self._place_name(scene.camera_id)),
                clip=clip, clip_reason=None if clip is not None else why))
        return out

    def _pickup_raws(self, rows) -> list[_Raw]:
        out = []
        for row in rows:
            if row.result not in ("notAuthorised", "notSure"):
                continue
            ack = None
            if row.checked_at is not None:
                # A teacher's check on the Pickup page is the answer: nobody is
                # asked twice.
                ack = (row.checked_by or "", row.checked_at)
            out.append(_Raw(
                id=f"pickup:{row.id}",
                kind="notAuthorised" if row.result == "notAuthorised" else "notSure",
                raised=row.at, ended=row.at, place_kind="door",
                place_id=row.camera_id, place_name=self._place_name(row.camera_id),
                ack=ack, pickup_id=row.id))
        return out

    def _outage_raws(self, outages) -> list[_Raw]:
        return [_Raw(id=o.item_id, kind="camera", raised=o.since, ended=o.ended_at,
                     place_kind="camera", place_id=o.camera_id,
                     place_name=self._place_name(o.camera_id))
                for o in outages]

    def _call_raws(self, calls) -> list[_Raw]:
        site = self._site_name()
        return [_Raw(
            id=f"rollcall:{c.id}", kind="rollCall", raised=c.started_at,
            ended=c.ended_at, place_kind="site", place_id=None, place_name=site,
            ack=((c.ended_by or "", c.ended_at) if c.ended_at is not None else None),
            rollcall_id=c.id) for c in calls]

    def _raws_in(self, start: datetime, end: datetime) -> list[_Raw]:
        """Every incident whose moment began in [start, end) (a camera that is
        still dark counts while it overlaps). A source that is not running
        simply adds nothing; the tiles say which."""
        raws: list[_Raw] = []
        if self.room_store is not None:
            raws += self._room_raws(
                a for a in self.room_store.alerts_since(start)
                if a.raised_at < end)
        if self.scenes is not None:
            days = max(1, int((datetime.now(timezone.utc) - start).days) + 2)
            raws += self._scene_raws(
                s for s in self.scenes.recent(since_days=days)
                if start <= (s.alerted_at or s.started_at) < end)
        if self.pickup_store is not None:
            raws += self._pickup_raws(self.pickup_store.list_range(
                self.clock.local_date(start), self.clock.local_date(end - timedelta(seconds=1))))
        raws += self._outage_raws(self.alerts_store.outages(start, end))
        if getattr(self, "rollcall_store", None) is not None:
            raws += self._call_raws(self.rollcall_store.list_calls(
                self.clock.local_date(start), self.clock.local_date(end - timedelta(seconds=1))))
        # A pickup row's date can sit a little outside the instants (a row is
        # filed under its site date); keep exactly the asked-for instants.
        return [r for r in raws
                if (start <= r.raised < end) or (r.kind == "camera")]

    def _raw_by_id(self, incident_id: str) -> _Raw | None:
        kind, _, rest = incident_id.partition(":")
        try:
            if kind == "room" and self.room_store is not None:
                stamp = int(incident_id.rsplit(":", 1)[1])
                since = datetime.fromtimestamp(stamp, timezone.utc)
                found = [r for r in self._room_raws(
                    self.room_store.alerts_since(since)) if r.id == incident_id]
            elif kind == "intrusion" and self.scenes is not None:
                scene = self.scenes.get(rest)
                found = self._scene_raws([scene]) if scene is not None else []
            elif kind == "pickup" and self.pickup_store is not None:
                row = self.pickup_store.get(rest)
                found = self._pickup_raws([row]) if row is not None else []
            elif kind == "camera":
                found = [r for r in self._outage_raws(self.alerts_store.outages())
                         if r.id == incident_id]
            elif kind == "rollcall" and getattr(self, "rollcall_store", None) is not None:
                call = self.rollcall_store.get(rest)
                found = self._call_raws([call]) if call is not None else []
            else:
                found = []
        except (ValueError, IndexError, OverflowError, OSError):
            return None
        return found[0] if found else None

    # -- raw -> wire -----------------------------------------------------------

    def _incident(self, raw: _Raw, acks: dict, notes: dict) -> S.Incident:
        ack = raw.ack
        stored = acks.get(raw.id)
        if stored is not None and (ack is None or stored[1] < ack[1]):
            ack = stored                                     # the earlier answer
        note = notes.get(raw.id)
        return S.Incident(
            id=raw.id, kind=raw.kind,
            status=status_of(ack is not None, raw.ended is not None),
            raised_at=self._inst(raw.raised), ended_at=self._inst(raw.ended),
            place_kind=raw.place_kind, place_id=raw.place_id,
            place_name=raw.place_name,
            acknowledged=(S.IncidentAck(
                by=ack[0], at=self._inst(ack[1]),
                seconds=seconds_between(raw.raised, ack[1]))
                if ack is not None else None),
            note=(S.IncidentNote(text=note.text, by=note.by, at=self._inst(note.at))
                  if note is not None else None),
            clip=raw.clip, clip_reason=raw.clip_reason,
            pickup_id=raw.pickup_id, rollcall_id=raw.rollcall_id)

    def _unavailable_kinds(self) -> list[str]:
        gone = list(ALWAYS_UNAVAILABLE)
        # A store without its watcher is an old log, not a live source: an empty
        # count there would read as "none happened". Old rows still list.
        if self.room_store is None or getattr(self, "rooms_worker", None) is None:
            gone += ["alone", "unconfirmed", "ratio"]
        if self.scenes is None or getattr(self, "zones_worker", None) is None:
            gone.append("danger")
        if self.pickup_store is None or getattr(self, "pickup_worker", None) is None:
            gone += ["notAuthorised", "notSure"]
        if getattr(self, "rollcall_store", None) is None:
            gone.append("rollCall")
        if self._outages_reason() is not None:
            gone.append("camera")
        return [k for k in ALL_KINDS if k in gone]

    @staticmethod
    def _tiles(items: list[S.Incident], unavailable: list[str]) -> S.IncidentTiles:
        by_kind = {k: 0 for k in ALL_KINDS}
        for i in items:
            by_kind[i.kind] += 1
        # Only answered incidents count, and a roll call is not answered: it is
        # ended. None, never 0, when nothing was answered.
        answered = [i.acknowledged.seconds for i in items
                    if i.acknowledged is not None and i.kind != "rollCall"]
        return S.IncidentTiles(
            open=sum(1 for i in items if i.status == "open"),
            by_kind=by_kind,
            average_response_seconds=(round(sum(answered) / len(answered))
                                      if answered else None),
            answered=len(answered), unavailable=unavailable)

    # -- reading ---------------------------------------------------------------

    def incidents(self, from_date: str, to_date: str, kind: str | None = None,
                  place: str | None = None, status: str | None = None,
                  q: str | None = None) -> S.IncidentList:
        """The period, newest first. The tiles count the whole period, before
        the kind, place, status and text filters, so the chips keep their numbers."""
        alerts = self._need_alerts()
        start, end = self._range(from_date, to_date)
        acks, notes = alerts.acks(), alerts.notes()
        items = [self._incident(r, acks, notes) for r in self._raws_in(start, end)]
        items.sort(key=lambda i: i.raised_at.utc, reverse=True)
        tiles = self._tiles(items, self._unavailable_kinds())
        needle = (q or "").strip().lower()

        def keep(i: S.Incident) -> bool:
            if kind and i.kind != kind:
                return False
            if place and i.place_id != place:
                return False
            if status and i.status != status:
                return False
            if needle:
                text = " ".join(filter(None, (
                    i.place_name, i.kind, i.note.text if i.note else "",
                    i.acknowledged.by if i.acknowledged else ""))).lower()
                if needle not in text:
                    return False
            return True

        return S.IncidentList(items=[i for i in items if keep(i)], tiles=tiles,
                              from_date=from_date, to_date=to_date)

    def _today_view(self, raw: _Raw) -> bool:
        """What a Teacher may open: today's moments, and a camera still dark."""
        if self.clock.local_date(raw.raised) == self.site_today():
            return True
        if raw.kind != "camera":
            return False
        # An outage that overlaps today is on the Teacher's list, so it opens.
        return raw.ended is None or (
            self.clock.local_date(raw.ended) >= self.site_today())

    def _own_incident(self, incident_id: str, today_only: bool) -> _Raw | None:
        self._need_alerts()
        raw = self._raw_by_id(incident_id)
        if raw is not None and today_only and not self._today_view(raw):
            raise TodayOnly("Teachers see today only.")
        return raw

    def incident(self, incident_id: str,
                 today_only: bool = False) -> S.Incident | None:
        raw = self._own_incident(incident_id, today_only)
        if raw is None:
            return None
        return self._incident(raw, self.alerts_store.acks(), self.alerts_store.notes())

    # -- writing ---------------------------------------------------------------

    def ack_incident(self, incident_id: str, actor: str,
                     today_only: bool = False) -> S.Incident | None:
        """Somebody on duty has answered. Audit first, then the one row Home
        also reads, so the two pages agree. 409 when already answered."""
        raw = self._own_incident(incident_id, today_only)
        if raw is None:
            return None
        current = self.incident(incident_id)
        if raw.kind == "rollCall":
            raise IncidentRefused(
                "A roll call is closed by ending it." if raw.ended is None
                else "This roll call has already ended.")
        if current.acknowledged is not None:
            raise IncidentRefused("This incident was already acknowledged.")
        self._log(actor, "incident.ack", incident_id,
                  f"{raw.kind} at {raw.place_name}")
        if not self.alerts_store.ack(incident_id, actor, datetime.now(timezone.utc)):
            raise IncidentRefused("This incident was already acknowledged.")
        return self.incident(incident_id)

    def set_incident_note(self, incident_id: str, text: str,
                          actor: str) -> S.Incident | None:
        """The Manager's note. "" clears it. The audit line says that a note
        was set and how long it is - the words are the Manager's own and may
        hold a name, so they stay out of the log."""
        raw = self._own_incident(incident_id, False)
        if raw is None:
            return None
        text = (text or "").strip()
        if len(text) > NOTE_MAX:
            raise ValueError(f"A note is at most {NOTE_MAX} characters.")
        self._log(actor, "incident.note", incident_id,
                  f"set a note of {len(text)} characters" if text
                  else "cleared the note")
        self.alerts_store.set_note(incident_id, text, actor, datetime.now(timezone.utc))
        return self.incident(incident_id)

    def incidents_csv(self, from_date: str, to_date: str, actor: str) -> str:
        """The period as CSV, oldest first. No child's name: places are rooms,
        areas, cameras and doors. Audited before the body is built."""
        self._need_alerts()
        self._log(actor, "incident.export", f"{from_date}_{to_date}",
                  "exported incidents as CSV")
        listing = self.incidents(from_date, to_date)

        def safe(value) -> str:
            text = "" if value is None else str(value)
            return "'" + text if text[:1] in ("=", "+", "-", "@") else text

        def local(inst) -> str:
            if inst is None:
                return ""
            shifted = inst.utc + timedelta(minutes=inst.tz_offset_minutes)
            return shifted.strftime("%Y-%m-%d %H:%M:%S")

        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(["id", "kind", "place", "raised", "ended", "status",
                         "acknowledged_by", "acknowledged_at", "seconds", "note"])
        for i in reversed(listing.items):
            ack = i.acknowledged
            writer.writerow([safe(x) for x in (
                i.id, i.kind, i.place_name, local(i.raised_at), local(i.ended_at),
                i.status, ack.by if ack else "", local(ack.at) if ack else "",
                ack.seconds if ack else "", i.note.text if i.note else "")])
        return buffer.getvalue()

    # -- the emergency roll call ------------------------------------------------

    def _day_facts(self, today: str) -> tuple[set[str], dict[str, datetime | None]]:
        """Children read at an arrival door today, and children collected today
        by an authorised adult (id -> when). A pickup nobody could vouch for
        is deliberately not "collected": that child stays on the list."""
        arrived: set[str] = set()
        picked: dict[str, datetime | None] = {}
        if self.pickup_store is not None:
            for row in self.pickup_store.list(today, limit=100000):
                if not row.child_id:
                    continue
                if row.kind == "arrival":
                    arrived.add(row.child_id)
                elif row.kind == "pickup" and row.result == "authorised":
                    picked.setdefault(row.child_id, row.at)
        return arrived, picked

    def _room_names(self) -> dict[str, str]:
        if self.room_store is None:
            return {}
        return {r.id: r.name for r in self.room_store.list(include_deleted=True)}

    STAFF_UNREAD = ("Staff seen today could not be read, so staff are not on "
                    "this list. Add them by hand.")

    def _staff_unread_now(self) -> str | None:
        if self.sightings is None or self.gallery is None:
            return self.STAFF_UNREAD
        return None

    def _staff_today(self, today: str) -> list[rc.StaffInfo]:
        self._staff_failed = False
        if self.sightings is None or self.gallery is None:
            self._staff_failed = True
            return []
        try:
            seen = self.sightings.people_seen_on(today)
            if self.ledger is not None:
                seen = seen - self.ledger.excused_on(today)
            last = self.sightings.last_seen()
        except Exception:                                  # noqa: BLE001
            log.exception("who was seen today could not be read for a roll call")
            self._staff_failed = True
            return []
        out = []
        for person in self.gallery.people():
            if person.type != "Staff" or person.id not in seen:
                continue
            seen_at = last.get(person.id)
            out.append(rc.StaffInfo(
                person_id=person.id, name=person.name, team=person.group,
                last_seen_at=seen_at[0] if seen_at else None))
        return out

    def _children(self) -> list[rc.ChildInfo]:
        rooms = self._room_names()
        extras = self.links.extras() if self.links is not None else {}
        out = []
        for person in self._need_gallery().people():
            if person.type != "Child":
                continue
            room_id = getattr(extras.get(person.id), "room_id", None)
            out.append(rc.ChildInfo(person.id, person.name, room_id,
                                    rooms.get(room_id) if room_id else None))
        return out

    def _reading(self) -> tuple[bool, str | None]:
        """Whether faces at doors can move people to Out right now, and why not."""
        store = self.pickup_store
        if store is None:
            return False, (self.pickup_error or "The pickup log is not open, so "
                           "door cameras cannot read faces.")
        if self.pickup_error and self.pickup_worker is None:
            return False, f"Face reading at doors did not start: {self.pickup_error}"
        try:
            doors = store.doors()
        except Exception:                                  # noqa: BLE001
            log.exception("the door list could not be read for a roll call")
            return False, "The door cameras could not be read."
        if not doors:
            return False, ("No door camera is set, so faces cannot move anyone "
                           "to Out. Mark people by hand.")
        worker = self.pickup_worker
        if worker is None:
            return False, "Face reading at doors is not running."
        stats = self._stats_of(worker)
        if stats is None:
            return False, "Face reading at doors could not report how it is doing."
        if self._died_on(stats):
            return False, ("Face reading at doors stopped on a camera. "
                           "Restart the engine.")
        if getattr(worker, "rollcall_on", None) is None:
            return False, "Face reading at doors is not linked to the roll call."
        return True, None

    def _doors(self) -> list[S.RollDoor]:
        if self.pickup_store is None:
            return []
        out = []
        for camera_id, kind in self.pickup_store.doors().items():
            worker = self.registry.worker(camera_id)
            out.append(S.RollDoor(
                camera_id=camera_id, name=self._place_name(camera_id), kind=kind,
                online=worker is not None and worker.status == "ok"))
        out.sort(key=lambda d: d.name.lower())
        return out

    def _wire_call(self, row: rc.RollCallRow) -> S.RollCall:
        members = [S.RollMember(
            person_id=m.person_id, kind=m.kind, name=m.name, room_id=m.room_id,
            room_name=m.room_name, team=m.team, seen_today=m.seen_today,
            last_seen_at=self._inst(m.last_seen_at), out=m.out,
            out_how=m.out_how, out_at=self._inst(m.out_at), out_by=m.out_by,
            out_camera=self._place_name(m.out_camera) if m.out_camera else None)
            for m in self.rollcall_store.members(row.id)]
        reading, why = self._reading()
        return S.RollCall(
            id=row.id, started_at=self._inst(row.started_at),
            started_by=row.started_by, ended_at=self._inst(row.ended_at),
            ended_by=row.ended_by, members=members, doors=self._doors(),
            reading=reading, reading_reason=why, unknown_seen=row.unknown_seen,
            staff_note=self._staff_note_for(row),
            elapsed_seconds=max(0, int(
                ((row.ended_at or datetime.now(timezone.utc)) - row.started_at).total_seconds())))

    def _staff_note_for(self, row: rc.RollCallRow) -> str | None:
        """Only a running call says it: an ended call's list is history."""
        if not row.running:
            return None
        notes = getattr(self, "_staff_notes", None)
        if notes is not None and row.id in notes:
            return self.STAFF_UNREAD
        return self._staff_unread_now()

    def rollcall_current(self) -> S.RollCall | None:
        """The running call or None. Polled by every console, so a missing
        store is "none running" and never an error."""
        store = getattr(self, "rollcall_store", None)
        if store is None:
            return None
        row = store.current()
        return self._wire_call(row) if row is not None else None

    def rollcall_get(self, call_id: str) -> S.RollCall | None:
        row = self._need_rollcall().get(call_id)
        return self._wire_call(row) if row is not None else None

    def rollcall_start(self, actor: str) -> S.RollCall:
        store = self._need_rollcall()
        running = store.running_id()
        if running:
            raise IncidentRefused(f"A roll call is already running ({running}).")
        today = self.site_today()
        arrived, picked = self._day_facts(today)
        seeds = rc.build_members(self._children(), arrived, picked,
                                 self._staff_today(today))
        self._log(actor, "rollcall.start", "rollcall",
                  f"{sum(1 for s in seeds if s.kind == 'child')} children, "
                  f"{sum(1 for s in seeds if s.kind == 'staff')} staff on the list")
        try:
            row = store.start(actor, datetime.now(timezone.utc), today, seeds)
        except rc.RollCallError as exc:
            raise IncidentRefused(
                f"A roll call is already running ({exc.running_id})."
                if exc.why == "running" else "That roll call cannot start.") from exc
        if getattr(self, "_staff_failed", False):
            notes = getattr(self, "_staff_notes", None)
            if notes is None:
                notes = self._staff_notes = set()
            notes.add(row.id)
        return self._wire_call(row)

    def _open_call(self, call_id: str) -> rc.RollCallRow | None:
        """The call when it is running; None when there is none; 409 once ended."""
        row = self._need_rollcall().get(call_id)
        if row is None:
            return None
        if not row.running:
            raise IncidentRefused("This roll call has ended.")
        return row

    def rollcall_mark(self, call_id: str, person_id: str, out: bool,
                      actor: str) -> S.RollCall | None:
        """A hand mark (`out`) or an undo. Both are events with who did them."""
        row = self._open_call(call_id)
        if row is None:
            return None
        store = self.rollcall_store
        if person_id not in {m.person_id for m in store.members(call_id)}:
            raise NothingThere("That person is not on this roll call.")
        self._log(actor, "rollcall.mark", call_id,
                  f"one person {'out' if out else 'undone'}")
        try:
            store.mark_hand(call_id, person_id, out, actor, datetime.now(timezone.utc))
        except rc.RollCallError as exc:
            self._raise_call_error(exc)
        return self._wire_call(store.get(call_id))

    def rollcall_add(self, call_id: str, person_id: str,
                     actor: str) -> S.RollCall | None:
        row = self._open_call(call_id)
        if row is None:
            return None
        store = self.rollcall_store
        if person_id in {m.person_id for m in store.members(call_id)}:
            return self._wire_call(row)                       # already on it
        person = self._need_gallery().person(person_id)
        if person is None:
            raise NothingThere(f"no person {person_id!r}")
        if person.type not in ("Child", "Staff"):
            raise IncidentRefused("Only children and staff go on the roll.")
        today = self.site_today()
        if person.type == "Child":
            arrived, _ = self._day_facts(today)
            room_id = (self.links.extra(person_id).room_id
                       if self.links is not None else None)
            seed = rc.MemberSeed(
                person_id=person.id, kind="child", name=person.name, source="hand",
                room_id=room_id, room_name=self._room_names().get(room_id or ""),
                seen_today=person.id in arrived, added_by=actor)
        else:
            staff = {s.person_id: s for s in self._staff_today(today)}.get(person.id)
            seed = rc.MemberSeed(
                person_id=person.id, kind="staff", name=person.name, source="hand",
                team=person.group, seen_today=staff is not None,
                last_seen_at=staff.last_seen_at if staff else None, added_by=actor)
        self._log(actor, "rollcall.add", call_id, "one person added")
        try:
            store.add_member(call_id, seed, actor, datetime.now(timezone.utc))
        except rc.RollCallError as exc:
            self._raise_call_error(exc)
        return self._wire_call(store.get(call_id))

    def rollcall_candidates(self, call_id: str) -> list[S.RollCandidate] | None:
        """Who the picker offers: enrolled children and staff, minus whoever is
        already on the list. Read-only; a running call only (409 once ended)."""
        if self._open_call(call_id) is None:
            return None
        listed = {m.person_id for m in self.rollcall_store.members(call_id)}
        rooms = self._room_names()
        extras = self.links.extras() if self.links is not None else {}
        out: list[S.RollCandidate] = []
        for person in self._need_gallery().people():
            if person.id in listed or person.type not in ("Child", "Staff"):
                continue
            if person.type == "Child":
                room_id = getattr(extras.get(person.id), "room_id", None)
                out.append(S.RollCandidate(
                    person_id=person.id, kind="child", name=person.name,
                    room_name=rooms.get(room_id) if room_id else None))
            else:
                out.append(S.RollCandidate(
                    person_id=person.id, kind="staff", name=person.name,
                    team=person.group))
        out.sort(key=lambda c: (c.kind, c.name.lower()))
        return out

    def rollcall_end(self, call_id: str, actor: str) -> S.RollCall | None:
        row = self._open_call(call_id)
        if row is None:
            return None
        store = self.rollcall_store
        members = store.members(call_id)
        self._log(actor, "rollcall.end", call_id,
                  f"{sum(1 for m in members if not m.out)} of {len(members)} "
                  "not out when it ended")
        try:
            done = store.end(call_id, actor, datetime.now(timezone.utc))
        except rc.RollCallError as exc:
            self._raise_call_error(exc)
        return self._wire_call(done)

    @staticmethod
    def _raise_call_error(exc: rc.RollCallError):
        if exc.why in ("running", "ended"):
            raise IncidentRefused(
                "This roll call has ended." if exc.why == "ended"
                else f"A roll call is already running ({exc.running_id}).") from exc
        raise NothingThere("That roll call or person is not there.") from exc
