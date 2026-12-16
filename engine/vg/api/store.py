"""The data source behind the API.

`Store` is the seam inside the seam. Routes only ever call this protocol, so
today's `MockStore` (fixtures translated into the wire shape) and tomorrow's
`EngineStore` (real detections out of the database) are interchangeable and the
route code never changes.

That matters for sequencing: the front end can be rewired against the mock and
verified *before* a single model runs. When intrusion goes live, only the
breach/zone methods swap over — the other twenty endpoints keep serving demo
data and nothing regresses.

The demo values here mirror web/src/services/mockData.ts so that swapping the
front end onto the API is a visibly no-op change.
"""

from __future__ import annotations

import logging
import random
import re
from datetime import date, datetime, time, timedelta, timezone
from typing import Protocol

from vg.api import schemas as S
from vg.auth.deps import requires_admin
from vg.config import HoursConfig
from vg.developer import machine as _machine
from vg import settings_store as site_store
from vg.settings_store import checked_changes, overlay

log = logging.getLogger(__name__)

# Cairo. The demo fixtures are written in local site time.
TZ_OFFSET_MINUTES = 180
# No customer is baked into the product. A deployment sets `site_name` in
# engine.yaml; until then there is no site to name, and the console says so by
# showing nothing rather than someone else's name.
SCHOOL_NAME = ""
# The demo day is the day it is served, never the day it was written. A fixed
# anchor silently ages out: this was `date(2026, 7, 29)`, so on 29 Aug 2026 —
# thirty days later — every demo breach fell outside the `last30` window and
# /breaches began returning an empty list. Empty reads as "no breaches", which
# is the demo store telling a lie about a safety feature rather than admitting
# its fixtures expired.
#
# Read once, at import. A demo process left running for thirty days would go
# empty again; demo mode is for a laptop and a browser tab, not a long run.
TODAY = date.today()
CAMERA_TOTAL = 208


def at(hh: int, mm: int, day: date | None = None) -> S.Instant:
    """A school-local wall-clock time, carried as UTC plus the site's offset."""
    local = datetime.combine(day or TODAY, time(hh, mm))
    return S.Instant(
        utc=(local - timedelta(minutes=TZ_OFFSET_MINUTES)).replace(tzinfo=timezone.utc),
        tz_offset_minutes=TZ_OFFSET_MINUTES,
    )


def now() -> S.Instant:
    return S.Instant(
        utc=datetime.now(timezone.utc), tz_offset_minutes=TZ_OFFSET_MINUTES
    )


def box(x, y, w, h, **kw) -> S.Box:
    return S.Box(x=x, y=y, w=w, h=h, **kw)


def poly(x, y, w, h) -> list[S.Point]:
    return [
        S.Point(x=x, y=y),
        S.Point(x=x + w, y=y),
        S.Point(x=x + w, y=y + h),
        S.Point(x=x, y=y + h),
    ]


def _recount(records: list[S.AttendanceRecord]) -> dict:
    """The register's counts, worked out again from the rows that are left.

    Used when a register is narrowed (by kind of person): the engine's own
    totals count everyone, and would not match the rows under them.
    """
    st = S.AttendanceStatus
    late = sum(1 for r in records if r.status == st.LATE)
    on_time = sum(1 for r in records if r.status == st.ON_TIME)
    absent = sum(1 for r in records if r.status == st.ABSENT)
    excused = sum(1 for r in records if r.status == st.EXCUSED)
    return {"expected": len(records), "present": on_time + late, "late": late,
            "absent": absent, "excused": excused}


class SubsystemUnavailable(RuntimeError):
    """The subsystem this call needs is not running.

    Deliberately not the same answer as "not found". A 404 for a person who is
    perfectly present, on an engine where recognition never started, sends an
    administrator hunting for a problem that is not theirs. The reason travels
    in the message and reaches the screen.
    """


class RoomRefused(RuntimeError):
    """The room cannot do that right now (409). The message is the reason, in
    words a person can act on: "2 people in view", "feet not visible"."""


class PickupRefused(RuntimeError):
    """The pickup log cannot do that (409): the row is not one a check applies
    to, or it was checked already. The message is the reason."""


class IncidentRefused(RuntimeError):
    """Incidents or the roll call cannot do that (409): already acknowledged,
    a roll call already running, or one that has ended. The message is the
    reason, and names the running call's id when that is the reason."""


class TodayOnly(PermissionError):
    """A Teacher asked for a day other than today (403). Enforced here and in
    the handler, never by the page."""


class NothingThere(LookupError):
    """What was asked for is not there — 404, and usually retryable.

    Separate from `SubsystemUnavailable` for the same reason that one exists:
    "nobody is standing where you clicked" and "tracking never started" send
    an operator to two completely different places.
    """


class AlreadyBusy(RuntimeError):
    """Something is already doing this — 409. The message names what."""


class NoPlacesLeft(ValueError):
    """The licence has no camera place for this — 422, with the numbers
    (spec 028, P14-FR-712). A ValueError, so every camera route already
    answers it as a refusal and a recorder add reports it per channel."""


class NotInPlan(ValueError):
    """A save that would switch on a feature this box's plan does not
    include — 422 (spec 028, P14-FR-741). A feature already set on a camera
    stays set; only switching one on is refused."""


class NotAffordable(ValueError):
    """More work than the budget allows — 422, with the arithmetic.

    Distinct from `AlreadyBusy` on purpose: "come back in a minute" and
    "narrow your question" are different instructions, and only one of them
    is worth the operator's time to follow.
    """


class Store(Protocol):
    """Everything the API needs. Implement this to go live."""

    def site(self) -> S.SiteInfo: ...
    def zones(self, include_deleted: bool = False) -> list[S.Zone]: ...
    def set_zone_enabled(self, zone_id: str, enabled: bool,
                         actor: str = "unknown") -> S.Zone | None: ...
    def create_zone(self, req: S.ZoneCreate, actor: str = "unknown") -> S.Zone: ...
    def update_zone(self, zone_id: str, req: S.ZoneUpdate,
                    actor: str = "unknown") -> S.Zone | None: ...
    def delete_zone(self, zone_id: str, actor: str = "unknown") -> bool: ...
    def breaches(self, since_days: int,
                 zone_id: str | None = None) -> list[S.Breach]: ...
    def clip_for_breach(self, breach_id: str): ...
    def intrusion_cameras(self) -> list[S.CameraView]: ...
    def stations(self, include_deleted: bool = False) -> list[S.Station]: ...
    def station(self, station_id: str, day: str = "") -> S.StationDetail | None: ...
    def create_station(self, req: S.StationCreate,
                       actor: str = "unknown") -> S.Station: ...
    def update_station(self, station_id: str, req: S.StationUpdate,
                       actor: str = "unknown") -> S.Station | None: ...
    def delete_station(self, station_id: str, actor: str = "unknown") -> bool: ...
    def acknowledge_station(self, station_id: str, actor: str,
                            event_id: str | None = None,
                            names: bool = True) -> S.StationDetail | None: ...
    def face_reach(self, camera_id: str) -> S.FaceReach: ...
    def site_today(self) -> str: ...
    def person_profile(self, person_id: str) -> S.PersonProfile | None: ...
    def update_profile(self, person_id: str, change: dict,
                       actor: str) -> S.PersonProfile | None: ...
    def set_child_link(self, adult_id: str, child_id: str,
                       valid_until: str | None,
                       actor: str) -> S.PersonProfile | None: ...
    def remove_child_link(self, adult_id: str, child_id: str,
                          actor: str) -> bool: ...
    def people_ending(self, days: int) -> list[S.EndingSoon]: ...
    def check_enrolment_profile(self, kind: str, profile: dict | None) -> None: ...
    def apply_enrolment_profile(self, person_id: str, profile: dict | None,
                                actor: str) -> None: ...
    def pickups(self, on: str, kind: str | None = None,
                q: str | None = None) -> list[S.PickupRow]: ...
    def pickup_summary(self, on: str) -> S.PickupSummary: ...
    def check_pickup(self, row_id: str, actor: str,
                     today_only: bool = False) -> S.PickupRow | None: ...
    def pickup_picture(self, row_id: str, actor: str,
                       today_only: bool = False): ...
    def pickups_csv(self, on: str, actor: str) -> str: ...
    def set_door(self, camera_id: str, kind: str,
                 actor: str) -> S.DoorSetResult | None: ...

    # -- incidents and the emergency roll call (spec 038, slice 4) --
    def incidents(self, from_date: str, to_date: str, kind: str | None = None,
                  place: str | None = None, status: str | None = None,
                  q: str | None = None) -> S.IncidentList: ...
    def incident(self, incident_id: str,
                 today_only: bool = False) -> S.Incident | None: ...
    def ack_incident(self, incident_id: str, actor: str,
                     today_only: bool = False) -> S.Incident | None: ...
    def set_incident_note(self, incident_id: str, text: str,
                          actor: str) -> S.Incident | None: ...
    def incidents_csv(self, from_date: str, to_date: str, actor: str) -> str: ...
    # -- insights and the reports (spec 038, slice 5) --
    def insights(self, period: str, on: str | None = None) -> S.Insights: ...
    def daily_report(self, on: str | None, actor: str) -> S.DailyReport: ...
    def weekly_report(self, start: str | None, actor: str) -> S.WeeklyReport: ...
    def report_list(self, kind: str | None = None,
                    limit: int = 14) -> S.ReportList: ...
    def rollcall_current(self) -> S.RollCall | None: ...
    def rollcall_start(self, actor: str) -> S.RollCall: ...
    def rollcall_mark(self, call_id: str, person_id: str, out: bool,
                      actor: str) -> S.RollCall | None: ...
    def rollcall_add(self, call_id: str, person_id: str,
                     actor: str) -> S.RollCall | None: ...
    def rollcall_end(self, call_id: str, actor: str) -> S.RollCall | None: ...
    def rollcall_get(self, call_id: str) -> S.RollCall | None: ...
    def rollcall_candidates(self, call_id: str) -> list[S.RollCandidate] | None: ...
    def rooms(self) -> list[S.Room]: ...
    def room(self, room_id: str) -> S.Room | None: ...
    def rooms_summary(self) -> S.RoomsSummary: ...
    def room_history(self, room_id: str, days: int = 7) -> list[S.RoomDay] | None: ...
    def room_timeline(self, room_id: str,
                      day: str = "") -> list[S.RoomSegment] | None: ...
    def create_room(self, req: S.RoomCreate, actor: str = "unknown") -> S.Room: ...
    def update_room(self, room_id: str, req: S.RoomUpdate,
                    actor: str = "unknown") -> S.Room | None: ...
    def delete_room(self, room_id: str, actor: str = "unknown") -> bool: ...
    def pause_room(self, room_id: str, req: S.RoomPause,
                   actor: str = "unknown") -> S.Room | None: ...
    def resume_room(self, room_id: str, actor: str = "unknown") -> S.Room | None: ...
    def set_room_ruler(self, room_id: str, req: S.RulerSet,
                       actor: str = "unknown") -> S.Room | None: ...
    def room_ruler_mark(self, room_id: str) -> S.RulerMark | None: ...
    def set_room_count(self, room_id: str, req: S.RoomCountSet,
                       actor: str = "unknown") -> S.Room | None: ...

    def weapons(
        self, since: datetime | None, until: datetime | None = None
    ) -> list[S.WeaponDetection]: ...
    def review_weapon(
        self, detection_id: str, review: S.WeaponReview,
        reviewer: str | None = None,
    ) -> S.WeaponDetection | None: ...
    def weapon_cameras(self) -> list[S.CameraView]: ...
    def clip_for_weapon(self, detection_id: str): ...


    def attendance(
        self, mode: str, subject: str, on: str, type: str | None = None
    ) -> S.AttendanceResult: ...
    def excuse(self, person_id: str, on: str, actor: str,
               reason: str | None = None) -> S.AttendanceRecord: ...
    def timesheet(self, start: str, end: str, type: str | None = None,
                  group: str | None = None) -> S.Timesheet: ...
    def week(self, person_id: str, on: str) -> list[S.AttendanceDay]: ...
    def note_enrolment(self, actor: str, name: str, group: str | None,
                       photos: int) -> None: ...
    def count(self, place: str, window: str) -> S.CountResult: ...
    def note_lost_interest(self, camera_id: str) -> None: ...
    def camera_wall(self) -> S.CameraWall: ...
    def track(self, query: S.TrackQuery, actor: str) -> S.TrackResult: ...

    def path_skeleton(
        self, person: str, on: str, actor: str,
        start: str | None = None, end: str | None = None,
    ) -> S.PathSkeleton: ...

    def sweep_estimate(self, req: S.SweepRequest) -> S.SweepEstimate: ...
    def start_sweep(self, req: S.SweepRequest, actor: str) -> S.SweepJob: ...
    def follow_stranger(
        self, point: S.ChunkPoint, req: S.SweepRequest, actor: str
    ) -> S.SweepJob: ...
    def sweep(self, job_id: str) -> S.SweepJob: ...
    def stop_sweep(self, job_id: str, actor: str) -> S.SweepJob: ...

    def start_leg(self, req: S.LegRequest, actor: str) -> S.LegJob: ...
    def leg(self, job_id: str) -> S.LegJob: ...
    def leg_chunk(self, job_id: str, index: int): ...

    def follow_start(
        self, camera_id: str, x: float, y: float, actor: str
    ) -> S.FollowView: ...
    def follow_view(self) -> S.FollowView | None: ...
    def follow_end(self, actor: str) -> S.FollowView | None: ...
    def follow_record_start(
        self, timer_seconds: float | None, actor: str
    ) -> S.FollowView: ...
    def follow_record_stop(self, actor: str) -> S.FollowView: ...

    def recording(self, camera_id: str) -> S.RecordingResult: ...
    def start_recording(self, camera_id: str, actor: str) -> S.RecordingResult: ...
    def stop_recording(self, camera_id: str, actor: str) -> S.RecordingResult: ...

    def health(self) -> S.SystemHealth: ...
    def sources(self) -> list[S.CameraSource]: ...
    def areas(self) -> list[str]: ...
    def scan(self) -> S.ScanResult: ...
    def connect_dvr(self, req: S.DvrConnectRequest) -> S.DvrConnectResult: ...
    def test_connection(self, req: S.TestConnectionRequest) -> S.TestConnectionResult: ...
    def bulk_add(self, req: S.BulkAddRequest, actor: str) -> list[S.AddCameraOutcome]: ...
    def edit_camera(
        self, camera_id: str, req: S.EditCameraRequest, actor: str
    ) -> S.EditCameraResult: ...

    def people(self) -> list[S.DirectoryPerson]: ...
    def remove_person(self, person_id: str, actor: str) -> bool: ...
    def groups(self) -> list[S.GroupSummary]: ...
    def group(self, name: str) -> S.GroupDetail | None: ...
    def history(self, person: str) -> S.PersonHistory | None: ...
    def users(self) -> list[S.User]: ...
    def create_user(self, actor: str, *, name: str, email: str, role: str,
                    password: str) -> S.User: ...
    def push_key(self) -> S.PushKey: ...
    def register_push_device(self, user, body: S.PushSubscription) -> S.PushDevice: ...
    def push_devices(self, user) -> list[S.PushDevice]: ...
    def remove_push_device(self, user, device_id: str) -> None: ...

    # -- vehicle gate --
    def vehicle_summary(self) -> S.GateSummary: ...
    def vehicle_passes(self, **filters) -> list[S.VehiclePass]: ...
    def vehicle_cameras(self) -> list[S.CameraView]: ...
    def vehicle_reader(self) -> S.GateReaderNow: ...
    def vehicle_crop(self, camera_id: str) -> bytes | None: ...
    def plate_alphabet(self) -> S.PlateAlphabet: ...
    def correct_plate(self, pass_id: str, plate: str,
                      actor: str) -> S.VehiclePass | None: ...
    def vehicle_alerts(self) -> list[S.GateAlert]: ...
    def dismiss_alert(self, pass_id: str, actor: str,
                      action_taken: bool = False) -> bool: ...
    def vehicle_register(self, query: str, category: str) -> list[S.RegisteredVehicle]: ...
    def add_vehicle(self, body: S.VehicleRegistration, actor: str) -> S.RegisteredVehicle: ...
    def edit_vehicle(self, vehicle_id: str, body: S.VehicleRegistration,
                     actor: str) -> S.RegisteredVehicle | None: ...
    def remove_vehicle(self, vehicle_id: str, actor: str) -> bool: ...
    def import_vehicles(self, filename: str, data: bytes,
                        actor: str) -> S.VehicleImportResult: ...
    def vehicle_gates(self, day: str = "") -> list[S.GateTotals]: ...
    def vehicles_inside(self) -> list[S.VehicleVisit]: ...
    def vehicle_visits(self, day: str = "") -> list[S.VehicleVisit]: ...
    def vehicle_traffic(self, day: str = "") -> list[S.TrafficHour]: ...
    def last_import(self) -> S.VehicleImportRun | None: ...
    def delete_pass(self, pass_id: str, actor: str) -> bool: ...
    def mark_gone(self, entry_pass_id: str, actor: str) -> S.GoneResult: ...
    def export_passes(self, actor: str, **filters) -> bytes: ...

    def attention(self) -> list[S.AttentionItem]: ...
    def acknowledge(self, item_id: str, actor: str) -> S.AttentionItem | None: ...
    def school_profile(self) -> S.SchoolProfile: ...
    def save_site_settings(self, actor: str, update: S.SiteSettingsUpdate) -> S.SchoolProfile: ...

    # -- licence (spec 028) --
    def licence(self) -> S.Licence: ...
    def activate_licence(self, actor: str, body: S.ActivateLicenceRequest) -> S.LicenceActivation: ...

    # -- alert delivery (spec 013) --
    #
    # Every write audits first and is administrator-only by path (`/settings`
    # in ADMIN_WRITE_PREFIXES). KeyError: no such kind or recipient.
    # ValueError: a destination or switch that cannot be. SubsystemUnavailable:
    # no alert database, or no sender for a test.
    def alert_settings(self) -> S.AlertSettings: ...
    def update_rule(self, kind: str, update: S.AlertRuleUpdate,
                    actor: str) -> S.AlertRule: ...
    def add_recipient(self, body: S.RecipientCreate, actor: str) -> S.Recipient: ...
    def edit_recipient(self, recipient_id: str, body: S.RecipientUpdate,
                       actor: str) -> S.Recipient: ...
    def remove_recipient(self, recipient_id: str, actor: str) -> None: ...
    def test_send(self, recipient_id: str, actor: str) -> S.DeliveryRow: ...
    def deliveries(self, limit: int, offset: int = 0, outcome: str | None = None,
                   recipient: str | None = None) -> S.DeliveryLog: ...
    def delete_deliveries(self, ids: list[str], actor: str) -> S.DeliveriesDeleted: ...
    def clear_deliveries(self, actor: str) -> S.DeliveriesDeleted: ...
    def restore_deliveries(self, ids: list[str], actor: str) -> S.DeliveriesRestored: ...

    def audit(self, limit: int) -> list[S.AuditEntry]: ...
    def log_access(self, actor: str, action: str, subject: str | None,
                   detail: str) -> S.AuditEntry: ...
    def capabilities(self) -> list[S.Capability]: ...

    # -- ask (P12) --
    #
    # Implemented once, on MockStore, and inherited by LiveStore. It holds no
    # data of its own: it calls `self.attendance(...)` and the rest, which
    # resolve to whichever store is mounted. See `MockStore.ask`.
    def ask(self, question: str, actor: str,
            parser: object | None = None, role: str = "admin",
            history: list[S.AskTurn] | None = None) -> S.AskAnswer: ...
    def ask_usage(self) -> S.AskUsage: ...


# ===========================================================================
# MockStore
# ===========================================================================

class MockStore:
    """Fixtures in the wire shape. Mutations are in-memory and non-persistent.

    Writes here are real enough to exercise the UI's state machines — reviewing
    a weapon, pausing a zone, acknowledging an alert all stick for the life of
    the process — so the front end can be validated properly before the engine
    exists.
    """

    def __init__(self, seed: int = 7) -> None:
        self._rng = random.Random(seed)
        #: What a demo "save" on Settings keeps, over the demo's own hours.
        self._site: dict = {}
        self._seed_hours = HoursConfig(term_from="2025-09-01", term_to="2026-06-20")
        self._started = datetime.now(timezone.utc)
        self._zones = self._build_zones()
        self._breaches = self._build_breaches()
        self._weapons = self._build_weapons()
        self._attention = self._build_attention()
        self._audit: list[S.AuditEntry] = []
        self._sources = self._build_sources()
        self._people = self._build_people()
        self._follow: S.FollowView | None = None
        self._follow_audit: str | None = None

    # -- overlays -----------------------------------------------------------

    def overlay(self, camera_id: str, feature: str | None = None) -> list[S.Box]:
        """Boxes to draw on one camera, for the page that asked.

        Empty here: `MockStore`'s fixture cameras carry their boxes inline,
        and there is no per-feature overlay machinery behind them to query.
        Returning nothing is the honest answer rather than handing back some
        other camera's fixtures.

        It exists on the mock at all so that callers have one interface to
        use. `app.py` previously did `getattr(store, "_tracked_boxes", None)`
        and called it if it happened to be there - which silently returned no
        identities whenever the store was a mock, and reached into another
        object's private method when it was not.
        """
        return []

    # -- site ---------------------------------------------------------------

    # -- vehicle gate -------------------------------------------------------
    #
    # Deliberately empty rather than fixtured. The design file this feature
    # was built from carries invented figures - 2,140 registered, 148 entered
    # today - and a mock that served those would put them on screen in the one
    # mode nobody expects to be lying to them differently. VG_MOCK=1 says the
    # whole store is fixtures; this feature answers "nothing configured".

    def vehicle_summary(self) -> S.GateSummary:
        return S.GateSummary(
            gates=0,
            reason="Vehicle gate is not configured in this demo store.",
        )

    def vehicle_passes(self, **filters) -> list[S.VehiclePass]:
        return []

    def vehicle_cameras(self) -> list[S.CameraView]:
        return []

    def vehicle_reader(self) -> S.GateReaderNow:
        return S.GateReaderNow(
            reason="Vehicle gate is not configured in this demo store, so "
                   "nothing is being read.",
        )

    def vehicle_crop(self, camera_id: str) -> bytes | None:
        return None

    def plate_alphabet(self) -> S.PlateAlphabet:
        # Real, not a fixture: it is a property of the plate alphabet rather
        # than of any gate, so the demo store can answer it honestly.
        from vg import platetext

        confusions: dict[str, list[str]] = {}
        for a, b in platetext.CONFUSIONS:
            confusions.setdefault(a, []).append(b)
            confusions.setdefault(b, []).append(a)
        return S.PlateAlphabet(
            letters=list(platetext.LETTERS),
            common_letters=list(platetext.STRICT_LETTERS),
            digits=list("0123456789"),
            confusions=confusions,
        )

    def correct_plate(self, pass_id: str, plate: str, actor: str):
        raise SubsystemUnavailable(
            "The vehicle log is not available in this demo store.")

    def vehicle_alerts(self) -> list[S.GateAlert]:
        return []

    def dismiss_alert(self, pass_id: str, actor: str,
                      action_taken: bool = False) -> bool:
        raise SubsystemUnavailable(
            "The vehicle gate is not available in this demo store.")

    def vehicle_register(self, query: str = "",
                         category: str = "") -> list[S.RegisteredVehicle]:
        return []

    def add_vehicle(self, body, actor: str):
        raise SubsystemUnavailable(
            "The vehicle register is not available in this demo store.")

    def edit_vehicle(self, vehicle_id: str, body, actor: str):
        raise SubsystemUnavailable(
            "The vehicle register is not available in this demo store.")

    def remove_vehicle(self, vehicle_id: str, actor: str) -> bool:
        raise SubsystemUnavailable(
            "The vehicle register is not available in this demo store.")

    def import_vehicles(self, filename: str, data: bytes, actor: str):
        raise SubsystemUnavailable(
            "The vehicle register is not available in this demo store.")

    def vehicle_gates(self, day: str = "") -> list[S.GateTotals]:
        return []

    def vehicles_inside(self) -> list[S.VehicleVisit]:
        return []

    def vehicle_visits(self, day: str = "") -> list[S.VehicleVisit]:
        return []

    def vehicle_traffic(self, day: str = "") -> list[S.TrafficHour]:
        return []

    def last_import(self) -> S.VehicleImportRun | None:
        # Nobody has imported anything into a demo store, and saying so is
        # more useful than inventing the design file's "2,140 rows".
        return None

    def delete_pass(self, pass_id: str, actor: str) -> bool:
        raise SubsystemUnavailable(
            "The vehicle log is not available in this demo store.")

    def mark_gone(self, entry_pass_id: str, actor: str) -> S.GoneResult:
        raise SubsystemUnavailable(
            "The vehicle log is not available in this demo store.")

    def export_passes(self, actor: str, **filters) -> bytes:
        raise SubsystemUnavailable(
            "The vehicle log is not available in this demo store.")

    def site(self) -> S.SiteInfo:
        health = self.health()
        return S.SiteInfo(
            name=SCHOOL_NAME,
            today=str(TODAY),
            timezone="Africa/Cairo",
            tz_offset_minutes=TZ_OFFSET_MINUTES,
            cameras_online=health.cameras_online,
            cameras_total=health.cameras_total,
            places=["All"] + [a.name for a in self.count("Cafeteria", "Right now").areas],
            areas=self.areas(),
            clip_retention_days=30,
        )

    # -- intrusion ----------------------------------------------------------

    def _build_zones(self) -> list[S.Zone]:
        weekdays = ["mon", "tue", "wed", "thu", "fri"]
        return [
            S.Zone(
                id="chem", name="Chemistry lab", camera_id="i-chem",
                schedule=S.Schedule(mode=S.ScheduleMode.OUTSIDE, days=weekdays,
                                    start="08:00", end="16:00"),
                enabled=True, polygon=poly(0.10, 0.18, 0.52, 0.62), breaches_today=1,
                status="personInZone", in_zone_now=1,
                watched=S.WatchedHours(mode="outsideWorking"),
            ),
            S.Zone(
                id="server", name="Server room", camera_id="i-server",
                schedule=S.Schedule(mode=S.ScheduleMode.ALWAYS, days=[]),
                enabled=True, polygon=poly(0.20, 0.22, 0.48, 0.58), breaches_today=0,
                status="clear", in_zone_now=0,
                watched=S.WatchedHours(mode="always"),
            ),
            S.Zone(
                id="roof", name="Roof access", camera_id="i-roof",
                schedule=S.Schedule(mode=S.ScheduleMode.ALWAYS, days=[]),
                enabled=True, polygon=poly(0.14, 0.24, 0.55, 0.60), breaches_today=0,
                status="clear", in_zone_now=0,
                watched=S.WatchedHours(mode="always"),
            ),
            S.Zone(
                id="pool", name="Swimming pool", camera_id="i-pool",
                schedule=S.Schedule(mode=S.ScheduleMode.OUTSIDE, days=weekdays,
                                    start="14:00", end="17:00"),
                # Paused, and deliberately still returned — the UI promises a
                # disabled zone stays visible rather than vanishing.
                enabled=False, polygon=poly(0.12, 0.20, 0.60, 0.64), breaches_today=0,
                status="paused", watched=S.WatchedHours(mode="outsideWorking"),
            ),
        ]

    def _build_breaches(self) -> list[S.Breach]:
        return [
            S.Breach(
                id="b1", zone_id="chem", zone_name="Chemistry lab",
                camera_id="i-chem", camera_name="Chemistry lab - door",
                at=at(6, 12), subject=S.PersonRef(match=S.MatchKind.NONE),
                status=S.BreachStatus.OPEN, severity=S.Severity.CRITICAL,
                confidence=0.93, dwell_seconds=41.0,
                clip=S.Clip(id="clip-b1", url="/clips/b1.mp4",
                            duration_seconds=24.0, starts_at=at(6, 12)),
                model_version="coco-yolov8s",
            ),
            S.Breach(
                id="b2", zone_id="roof", zone_name="Roof access",
                camera_id="i-roof", camera_name="Roof stairwell",
                at=at(22, 47, TODAY - timedelta(days=2)),
                subject=S.PersonRef(match=S.MatchKind.NONE),
                status=S.BreachStatus.RESOLVED, severity=S.Severity.WARN,
                confidence=0.81, dwell_seconds=12.0, model_version="coco-yolov8s",
            ),
            S.Breach(
                id="b3", zone_id="server", zone_name="Server room",
                camera_id="i-server", camera_name="Server room - door",
                at=at(19, 20, TODAY - timedelta(days=3)),
                subject=S.PersonRef(id="p-nassar", name="Tarek Nassar",
                                    type=S.PersonType.STAFF,
                                    match=S.MatchKind.FACE, confidence=0.96),
                status=S.BreachStatus.AUTHORISED, severity=S.Severity.INFO,
                confidence=0.96, dwell_seconds=380.0, model_version="sface-2021dec",
            ),
            S.Breach(
                id="b4", zone_id="chem", zone_name="Chemistry lab",
                camera_id="i-chem", camera_name="Chemistry lab - door",
                at=at(5, 58, TODAY - timedelta(days=9)),
                subject=S.PersonRef(match=S.MatchKind.NONE),
                status=S.BreachStatus.RESOLVED, severity=S.Severity.WARN,
                confidence=0.74, dwell_seconds=8.0, model_version="coco-yolov8s",
            ),
        ]

    # Demo mode keeps its own zones in memory (rule 4: the demo is allowed its
    # own world; the live store never reaches this). The shape matches the live
    # one so the page renders the same thing in both.

    def zones(self, include_deleted: bool = False) -> list[S.Zone]:
        return [z for z in self._zones if include_deleted or z.deleted_at is None]

    def set_zone_enabled(self, zone_id: str, enabled: bool,
                         actor: str = "unknown") -> S.Zone | None:
        return self.update_zone(zone_id, S.ZoneUpdate(enabled=enabled), actor)

    def create_zone(self, req: S.ZoneCreate, actor: str = "unknown") -> S.Zone:
        from vg.areas import validate_polygon

        points = validate_polygon([(p.x, p.y) for p in req.polygon])
        self._log(actor, "zone.create", req.name, f"on {req.camera_id}")
        zone = S.Zone(
            id=f"z{len(self._zones) + 1}", name=req.name.strip(),
            camera_id=req.camera_id,
            schedule=S.Schedule(mode=S.ScheduleMode.ALWAYS, days=[]),
            enabled=True, polygon=[S.Point(x=x, y=y) for x, y in points],
            status="clear", in_zone_now=0, watched=req.watched,
            alert_after_seconds=req.alert_after_seconds or 0.0,
            notify_in_app=True if req.notify_in_app is None else req.notify_in_app,
            notify_email=bool(req.notify_email),
        )
        self._zones.append(zone)
        return zone

    def update_zone(self, zone_id: str, req: S.ZoneUpdate,
                    actor: str = "unknown") -> S.Zone | None:
        for i, zone in enumerate(self._zones):
            if zone.id != zone_id or zone.deleted_at is not None:
                continue
            changes: dict = {}
            if req.enabled is not None and req.enabled != zone.enabled:
                self._log(actor, "zone.resume" if req.enabled else "zone.pause",
                          zone.name, None)
                changes.update(
                    enabled=req.enabled,
                    status="clear" if req.enabled else "paused",
                    paused_by=None if req.enabled else actor,
                    paused_at=None if req.enabled else now())
            rest = req.model_dump(exclude={"enabled", "polygon"},
                                  exclude_none=True)
            if rest or req.polygon is not None:
                self._log(actor, "zone.edit", zone.name, None)
            changes.update({k: v for k, v in rest.items() if k != "watched"})
            if req.watched is not None:
                changes["watched"] = req.watched
            if req.polygon is not None:
                from vg.areas import validate_polygon

                pts = validate_polygon([(p.x, p.y) for p in req.polygon])
                changes["polygon"] = [S.Point(x=x, y=y) for x, y in pts]
            self._zones[i] = zone.model_copy(update=changes)
            return self._zones[i]
        return None

    def delete_zone(self, zone_id: str, actor: str = "unknown") -> bool:
        for i, zone in enumerate(self._zones):
            if zone.id == zone_id and zone.deleted_at is None:
                self._log(actor, "zone.delete", zone.name, None)
                self._zones[i] = zone.model_copy(update={"deleted_at": now()})
                return True
        return False

    # -- work stations: demo mode only (rule 4: the demo keeps its own world;
    # the live store never reaches this). The shape matches the live one.

    def _demo_stations(self) -> list[S.Station]:
        if not hasattr(self, "_stations_demo"):
            def box(x0, y0, x1, y1):
                return [S.Point(x=x0, y=y0), S.Point(x=x1, y=y0),
                        S.Point(x=x1, y=y1), S.Point(x=x0, y=y1)]
            self._stations_demo = [
                S.Station(
                    id="demo-desk", name="Server room desk", camera_id="i-server",
                    camera_name="Server room - door", polygon=box(0.2, 0.4, 0.6, 0.9),
                    watched=S.WatchedHours(mode="working"), limit_minutes=5,
                    state="on", work_seconds=5400.0, absent_seconds=600.0,
                    rate=0.9),
                S.Station(
                    id="demo-lab", name="Lab bench 2", camera_id="i-chem",
                    camera_name="Chemistry lab - door", polygon=box(0.3, 0.45, 0.7, 0.95),
                    watched=S.WatchedHours(mode="working"), limit_minutes=10,
                    state="absent", work_seconds=1800.0, absent_seconds=2400.0,
                    rate=0.43,
                    unacknowledged_alert=S.StationAlertRef(
                        event_id="demo-alert", at=now())),
            ]
        return self._stations_demo

    def stations(self, include_deleted: bool = False) -> list[S.Station]:
        return [s for s in self._demo_stations()
                if include_deleted or s.deleted_at is None]

    def station(self, station_id: str, day: str = "") -> S.StationDetail | None:
        found = next((s for s in self._demo_stations() if s.id == station_id),
                     None)
        return S.StationDetail(**found.model_dump(), events=[]) if found else None

    def create_station(self, req: S.StationCreate,
                       actor: str = "unknown") -> S.Station:
        from vg.areas import validate_polygon

        points = validate_polygon([(p.x, p.y) for p in req.polygon])
        self._log(actor, "station.create", req.name, f"on {req.camera_id}")
        made = S.Station(
            id=f"demo-{len(self._demo_stations()) + 1}", name=req.name.strip(),
            camera_id=req.camera_id, camera_name=req.camera_id,
            polygon=[S.Point(x=x, y=y) for x, y in points], watched=req.watched,
            assignee_id=req.assignee_id, limit_minutes=req.limit_minutes,
            state="unknown", unknown_reason="notRunning")
        self._demo_stations().append(made)
        return made

    def update_station(self, station_id: str, req: S.StationUpdate,
                       actor: str = "unknown") -> S.Station | None:
        rows = self._demo_stations()
        for i, row in enumerate(rows):
            if row.id == station_id and row.deleted_at is None:
                self._log(actor, "station.edit", row.name, None)
                changes = {k: v for k, v in req.model_dump(
                    exclude={"polygon", "watched"}, exclude_unset=True).items()}
                if req.watched is not None:
                    changes["watched"] = req.watched
                rows[i] = row.model_copy(update=changes)
                return rows[i]
        return None

    def delete_station(self, station_id: str, actor: str = "unknown") -> bool:
        rows = self._demo_stations()
        for i, row in enumerate(rows):
            if row.id == station_id and row.deleted_at is None:
                self._log(actor, "station.delete", row.name, None)
                rows[i] = row.model_copy(update={"deleted_at": now()})
                return True
        return False

    def acknowledge_station(self, station_id: str, actor: str,
                            event_id: str | None = None,
                            names: bool = True) -> S.StationDetail | None:
        rows = self._demo_stations()
        for i, row in enumerate(rows):
            if row.id == station_id and row.unacknowledged_alert is not None:
                self._log(actor, "station.ack", row.name, None)
                rows[i] = row.model_copy(update={"unacknowledged_alert": None})
                return S.StationDetail(**rows[i].model_dump(), events=[])
        return None

    def face_reach(self, camera_id: str) -> S.FaceReach:
        return S.FaceReach(face_px=None, needed=80)

    # -- people profile and pickup: demo mode has none (rule 4: no sample
    # children, no fake saves). Reading says "nothing"; writing says why not.

    @staticmethod
    def _no_pickup():
        return SubsystemUnavailable(
            "People links and the pickup log need the live engine; demo mode "
            "has none, so nothing can be read or changed here.")

    def site_today(self) -> str:
        return datetime.now(timezone.utc).strftime("%Y-%m-%d")

    def person_profile(self, person_id: str) -> S.PersonProfile | None:
        return None

    def update_profile(self, person_id: str, change: dict,
                       actor: str) -> S.PersonProfile | None:
        raise self._no_pickup()

    def set_child_link(self, adult_id: str, child_id: str,
                       valid_until: str | None,
                       actor: str) -> S.PersonProfile | None:
        raise self._no_pickup()

    def remove_child_link(self, adult_id: str, child_id: str,
                          actor: str) -> bool:
        raise self._no_pickup()

    def people_ending(self, days: int) -> list[S.EndingSoon]:
        return []

    def check_enrolment_profile(self, kind: str, profile: dict | None) -> None:
        return None

    def apply_enrolment_profile(self, person_id: str, profile: dict | None,
                                actor: str) -> None:
        return None

    def pickups(self, on: str, kind: str | None = None,
                q: str | None = None) -> list[S.PickupRow]:
        return []

    def pickup_summary(self, on: str) -> S.PickupSummary:
        return S.PickupSummary(date=on)

    def check_pickup(self, row_id: str, actor: str,
                     today_only: bool = False) -> S.PickupRow | None:
        raise self._no_pickup()

    def pickup_picture(self, row_id: str, actor: str, today_only: bool = False):
        raise self._no_pickup()

    def pickups_csv(self, on: str, actor: str) -> str:
        raise self._no_pickup()

    def set_door(self, camera_id: str, kind: str,
                 actor: str) -> S.DoorSetResult | None:
        raise self._no_pickup()

    # -- incidents and the roll call: demo mode has none (rule 4). Reading
    # says "nothing"; writing says why it cannot. No sample incident, ever.

    @staticmethod
    def _no_incidents():
        return SubsystemUnavailable(
            "Incidents and the roll call need the live engine; demo mode has "
            "none, so nothing can be read or changed here.")

    def incidents(self, from_date: str, to_date: str, kind: str | None = None,
                  place: str | None = None, status: str | None = None,
                  q: str | None = None) -> S.IncidentList:
        # Demo mode runs nothing, so every kind is "not watched" - never a
        # zero that reads as "watched and clear".
        from vg.api.incidents import ALL_KINDS

        return S.IncidentList(
            items=[], from_date=from_date, to_date=to_date,
            tiles=S.IncidentTiles(
                open=0, by_kind={k: 0 for k in ALL_KINDS},
                average_response_seconds=None, answered=0,
                unavailable=list(ALL_KINDS)))

    def incident(self, incident_id: str,
                 today_only: bool = False) -> S.Incident | None:
        return None

    def ack_incident(self, incident_id: str, actor: str,
                     today_only: bool = False) -> S.Incident | None:
        raise self._no_incidents()

    def set_incident_note(self, incident_id: str, text: str,
                          actor: str) -> S.Incident | None:
        raise self._no_incidents()

    def incidents_csv(self, from_date: str, to_date: str, actor: str) -> str:
        raise self._no_incidents()

    # -- insights and the reports: demo mode has none (rule 4). No sample
    # figure, no sample report; the engine says why.

    @staticmethod
    def _no_insights():
        return SubsystemUnavailable(
            "Insights and the reports are worked out from what the cameras "
            "recorded; demo mode recorded nothing, so there is nothing to show.")

    def insights(self, period: str, on: str | None = None) -> S.Insights:
        raise self._no_insights()

    def daily_report(self, on: str | None, actor: str) -> S.DailyReport:
        raise self._no_insights()

    def weekly_report(self, start: str | None, actor: str) -> S.WeeklyReport:
        raise self._no_insights()

    def report_list(self, kind: str | None = None,
                    limit: int = 14) -> S.ReportList:
        raise self._no_insights()

    def rollcall_current(self) -> S.RollCall | None:
        return None

    def rollcall_start(self, actor: str) -> S.RollCall:
        raise self._no_incidents()

    def rollcall_mark(self, call_id: str, person_id: str, out: bool,
                      actor: str) -> S.RollCall | None:
        raise self._no_incidents()

    def rollcall_add(self, call_id: str, person_id: str,
                     actor: str) -> S.RollCall | None:
        raise self._no_incidents()

    def rollcall_end(self, call_id: str, actor: str) -> S.RollCall | None:
        raise self._no_incidents()

    def rollcall_get(self, call_id: str) -> S.RollCall | None:
        return None

    def rollcall_candidates(self, call_id: str) -> list[S.RollCandidate] | None:
        return None                      # no roll call exists here, so no one to add

    # -- rooms: demo mode has none (rule 4: no sample rooms, no fake saves).
    # Reading says "nothing"; writing says why it cannot.

    def rooms(self) -> list[S.Room]:
        return []

    def room(self, room_id: str) -> S.Room | None:
        return None

    def rooms_summary(self) -> S.RoomsSummary:
        return S.RoomsSummary()

    def room_history(self, room_id: str, days: int = 7) -> list[S.RoomDay] | None:
        return None

    def room_timeline(self, room_id: str,
                      day: str = "") -> list[S.RoomSegment] | None:
        return None

    @staticmethod
    def _no_rooms():
        return SubsystemUnavailable(
            "Rooms need the live engine; demo mode has no rooms, so nothing "
            "can be drawn or changed here.")

    def create_room(self, req: S.RoomCreate, actor: str = "unknown") -> S.Room:
        raise self._no_rooms()

    def update_room(self, room_id: str, req: S.RoomUpdate,
                    actor: str = "unknown") -> S.Room | None:
        raise self._no_rooms()

    def delete_room(self, room_id: str, actor: str = "unknown") -> bool:
        raise self._no_rooms()

    def pause_room(self, room_id: str, req: S.RoomPause,
                   actor: str = "unknown") -> S.Room | None:
        raise self._no_rooms()

    def resume_room(self, room_id: str, actor: str = "unknown") -> S.Room | None:
        raise self._no_rooms()

    def set_room_ruler(self, room_id: str, req: S.RulerSet,
                       actor: str = "unknown") -> S.Room | None:
        raise self._no_rooms()

    def room_ruler_mark(self, room_id: str) -> S.RulerMark | None:
        raise self._no_rooms()

    def set_room_count(self, room_id: str, req: S.RoomCountSet,
                       actor: str = "unknown") -> S.Room | None:
        raise self._no_rooms()

    def breaches(self, since_days: int,
                 zone_id: str | None = None) -> list[S.Breach]:
        cutoff = datetime.now(timezone.utc) - timedelta(days=since_days)
        return [b for b in self._breaches
                if b.at.utc >= cutoff and (zone_id is None or b.zone_id == zone_id)]

    def clip_for_breach(self, breach_id: str):
        """Demo mode has no files. `(path, reason)` — the reason is honest."""
        return None, "Demo mode does not record video, so there is no clip."

    def intrusion_cameras(self) -> list[S.CameraView]:
        chem = next(z for z in self._zones if z.id == "chem")
        return [
            S.CameraView(
                id="i-chem", name="Chemistry lab - door", captured_at=at(6, 12),
                people_count=1,
                boxes=[box(0.24, 0.34, 0.19, 0.42, label="Person in zone",
                           confidence=0.93, kind="person",
                           severity=S.Severity.CRITICAL)],
                zone=S.ZoneOverlay(id="chem", label="Restricted",
                                   polygon=chem.polygon, enabled=True),
                snapshot_url="/cameras/i-chem/snapshot",
            ),
            S.CameraView(
                id="i-server", name="Server room - door", captured_at=now(),
                people_count=0,
                zone=S.ZoneOverlay(id="server", label="Restricted",
                                   polygon=poly(0.20, 0.22, 0.48, 0.58)),
                snapshot_url="/cameras/i-server/snapshot",
            ),
        ]

    # -- weapons ------------------------------------------------------------

    def _build_weapons(self) -> list[S.WeaponDetection]:
        return [
            S.WeaponDetection(
                id="w1", at=at(9, 14, date(2026, 5, 6)), camera_id="w-gate",
                camera_name="Main gate", location="Main gate - bag check",
                item="Kitchen utensil", confidence=0.62, severity=S.Severity.WARN,
                verdict=S.ReviewVerdict.DISMISSED, reviewed_by="Mohamed Fouad",
                reviewed_at=at(9, 16, date(2026, 5, 6)),
                dismissal_reason="Cafeteria knife, catering staff",
                model_version="worldv2-school-2026-05-06",
            ),
            S.WeaponDetection(
                id="w2", at=at(13, 22, date(2026, 3, 11)), camera_id="w-yard",
                camera_name="Yard 1", location="Building A - yard",
                item="Scissors", confidence=0.55, severity=S.Severity.INFO,
                verdict=S.ReviewVerdict.DISMISSED, reviewed_by="Tarek Nassar",
                reviewed_at=at(13, 25, date(2026, 3, 11)),
                dismissal_reason="Art class supplies",
                model_version="worldv2-school-2026-05-06",
            ),
            S.WeaponDetection(
                id="w3", at=at(14, 40, date(2026, 2, 18)), camera_id="w-corridor",
                camera_name="Building C corridor", location="Building C - corridor",
                item="Knife-shaped object", confidence=0.88,
                severity=S.Severity.CRITICAL, verdict=S.ReviewVerdict.CONFIRMED,
                reviewed_by="Mohamed Fouad", reviewed_at=at(14, 41, date(2026, 2, 18)),
                box=box(0.42, 0.38, 0.10, 0.14, label="Knife-shaped object",
                        confidence=0.88, kind="weapon", severity=S.Severity.CRITICAL),
                clip=S.Clip(id="clip-w3", url="/clips/w3.mp4",
                            duration_seconds=18.0, starts_at=at(14, 40, date(2026, 2, 18))),
                model_version="worldv2-school-2026-05-06",
            ),
        ]

    def weapons(
        self, since: datetime | None, until: datetime | None = None
    ) -> list[S.WeaponDetection]:
        # Either bound may be None, meaning open-ended: the page's "All"
        # period asks for every row there has ever been.
        #
        # Dismissed detections are returned too. The product promises false
        # alarms stay in the history; there is no delete and no hiding.
        return [
            w for w in self._weapons
            if (since is None or w.at.utc >= since)
            and (until is None or w.at.utc < until)
        ]

    def review_weapon(
        self, detection_id: str, review: S.WeaponReview,
        reviewer: str | None = None,
    ) -> S.WeaponDetection | None:
        # The signed-in account wins over anything the body claims. Demo
        # mode has no session, so it falls back to the body's `actor`.
        who = reviewer or review.actor or "unknown"
        for i, det in enumerate(self._weapons):
            if det.id == detection_id:
                self._weapons[i] = det.model_copy(update={
                    "verdict": review.verdict,
                    "reviewed_by": who,
                    "reviewed_at": now(),
                    "dismissal_reason": review.reason,
                })
                self._log(who, f"weapon.{review.verdict.value}",
                          detection_id, review.reason)
                return self._weapons[i]
        return None

    def clip_for_weapon(self, detection_id: str):
        """Demo mode has no files. `(path, reason)` — the reason is honest."""
        return None, "Demo mode does not record video, so there is no clip."

    def weapon_cameras(self) -> list[S.CameraView]:
        return [
            S.CameraView(
                id="w-gate", name="Main gate", captured_at=now(), people_count=3,
                boxes=[box(0.20, 0.30, 0.16, 0.40, label="Person", confidence=0.91),
                       box(0.48, 0.28, 0.17, 0.44, label="Person", confidence=0.94)],
                snapshot_url="/cameras/w-gate/snapshot",
            )
        ]

    # -- attendance ---------------------------------------------------------

    def attendance(self, mode: str, subject: str, on: str,
                   type: str | None = None) -> S.AttendanceResult:
        result = self._attendance_all(mode, subject, on)
        if type is None or mode == "person":
            return result
        # Narrow to one kind of person and count again from what is left.
        records = [r for r in result.records if r.person.type.value == type]
        return result.model_copy(update=_recount(records) | {"records": records})

    def _attendance_all(self, mode: str, subject: str, on: str) -> S.AttendanceResult:
        if mode == "person":
            days = [
                S.AttendanceDay(date=str(TODAY - timedelta(days=d)),
                                status=(S.AttendanceStatus.ABSENT if d == 3
                                        else S.AttendanceStatus.LATE if d == 1
                                        else S.AttendanceStatus.ON_TIME),
                                seen_at=None if d == 3 else at(7, 42 + d),
                                location=None if d == 3 else "Main entrance")
                for d in range(5)
            ]
            present = sum(1 for d in days if d.status != S.AttendanceStatus.ABSENT)
            return S.AttendanceResult(
                mode="person", date=on, subject=subject,
                expected=len(days), present=present, late=1,
                absent=len(days) - present,
                metrics=[
                    S.Metric(key="present_days", label="Days present",
                             value=present, total=len(days)),
                    S.Metric(key="late_days", label="Days late", value=1),
                ],
                days=days, cameras=self._entrance_cameras(),
            )

        roster = [
            ("Layla Ahmed", "8 - B", S.AttendanceStatus.ON_TIME, at(7, 42)),
            ("Nour Hassan", "8 - B", S.AttendanceStatus.ON_TIME, at(7, 44)),
            ("Omar Khaled", "8 - A", S.AttendanceStatus.LATE, at(8, 9)),
            ("Youssef Ali", "8 - C", S.AttendanceStatus.ABSENT, None),
            ("Malak Samir", "8 - A", S.AttendanceStatus.ON_TIME, at(7, 39)),
        ]
        records = [
            S.AttendanceRecord(
                person=S.PersonRef(id=f"p-{n.split()[0].lower()}", name=n,
                                   type=S.PersonType.STUDENT,
                                   match=S.MatchKind.FACE if seen else S.MatchKind.NONE,
                                   confidence=0.94 if seen else None),
                status=st, seen_at=seen,
                location="Main entrance" if seen else None,
                minutes_late=27 if st is S.AttendanceStatus.LATE else None,
            )
            for n, _grp, st, seen in roster
        ]
        present = sum(1 for r in records if r.status != S.AttendanceStatus.ABSENT)
        return S.AttendanceResult(
            mode="group", date=on, subject=subject,
            expected=142, present=133, late=6, absent=9,
            metrics=[
                S.Metric(key="present", label="Here", value=133, total=142),
                S.Metric(key="late", label="Late", value=6),
                S.Metric(key="absent", label="Absent", value=9),
                S.Metric(key="rate", label="Attendance", value=0.936,
                         unit="percent"),
            ],
            records=records, cameras=self._entrance_cameras(),
        )

    def _entrance_cameras(self) -> list[S.CameraView]:
        return [
            S.CameraView(
                id="c-main", name="Main entrance", captured_at=at(7, 42),
                people_count=2,
                boxes=[box(0.18, 0.26, 0.20, 0.44, label="Layla A.",
                           confidence=0.96, kind="match", match=S.MatchKind.FACE),
                       box(0.52, 0.31, 0.19, 0.41, label="Nour H.",
                           confidence=0.94, kind="match", match=S.MatchKind.FACE)],
                snapshot_url="/cameras/c-main/snapshot",
            )
        ]

    # -- counting -----------------------------------------------------------

    def count(self, place: str, window: str) -> S.CountResult:
        areas_spec = [
            ("cafeteria", "Cafeteria", 372, 400, 0.28, 0.56, 0.33, 0.40),
            ("yard-a", "Yard A", 210, 500, 0.05, 0.10, 0.20, 0.35),
            ("library", "Library", 64, 120, 0.66, 0.12, 0.28, 0.30),
            ("gym", "Sports hall", 88, 250, 0.66, 0.52, 0.30, 0.42),
            ("corridor-b", "Building B corridor", 41, 150, 0.30, 0.10, 0.32, 0.36),
            ("entrance", "Main entrance", 12, 80, 0.05, 0.52, 0.20, 0.40),
        ]
        areas = [
            S.CountArea(
                id=i, name=n, count=c, capacity=cap, x=x, y=y, w=w, h=h,
                severity=(S.Severity.CRITICAL if c / cap > 0.9
                          else S.Severity.WARN if c / cap > 0.7
                          else S.Severity.INFO),
            )
            for i, n, c, cap, x, y, w, h in areas_spec
        ]
        # "All" is every area added up, not an area of its own — it never
        # appears on the plan, only in the picker.
        if place == "All":
            selected = S.CountArea(
                id="all", name="All", x=0.0, y=0.0, w=0.0, h=0.0,
                count=sum(a.count for a in areas),
                capacity=sum(a.capacity for a in areas),
                severity=S.Severity.INFO,
            )
        else:
            selected = next((a for a in areas if a.name == place), areas[0])

        bars: list[S.CountBar] = []
        title = None
        if window == "Today by hour":
            title = "Today by hour"
            bars = [S.CountBar(label=f"{h}:00", value=v)
                    for h, v in zip(range(7, 16),
                                    [40, 180, 320, 290, 372, 355, 210, 160, 90])]
        elif window == "This week by day":
            title = "This week by day"
            bars = [S.CountBar(label=d, value=v) for d, v in
                    zip(["Mon", "Tue", "Wed", "Thu", "Fri"],
                        [341, 366, 372, 358, 291])]

        return S.CountResult(
            place=selected.name, count=selected.count, capacity=selected.capacity,
            measured_at=now(), deduplicated=True,
            metrics=[
                S.Metric(key="here", label="People here", value=selected.count),
                S.Metric(key="capacity", label="Safe capacity",
                         value=selected.capacity),
                S.Metric(key="fill", label="Of capacity",
                         value=selected.count / selected.capacity, unit="percent"),
            ],
            bars=bars, bars_title=title, areas=areas,
            cameras=[S.CameraView(id="cnt-caf", name="Cafeteria - north",
                                  captured_at=now(), people_count=37,
                                  count_line=0.62,
                                  snapshot_url="/cameras/cnt-caf/snapshot")],
        )

    # -- lost bag -----------------------------------------------------------

    def note_lost_interest(self, camera_id: str) -> None:
        """Demo mode has no model to point at a camera."""

    def camera_wall(self) -> S.CameraWall:
        """Demo mode holds no live cameras, and no fixture stands in for them."""
        raise SubsystemUnavailable(
            "The camera wall needs the live engine; demo mode has no cameras.")

    # -- track --------------------------------------------------------------

    def track(self, query: S.TrackQuery, actor: str) -> S.TrackResult:
        # Audit FIRST. The UI promises every tracking search is recorded, and
        # the promise only means something if the write precedes the result.
        entry = self._log(actor, "track.search", query.who or query.person_id or "?",
                          f"{query.date} {query.start or ''}-{query.end or ''}")
        path = [
            S.TrackStop(at=at(7, 42), camera_id="c-main", camera_name="Main entrance",
                        place="Main entrance", match=S.MatchKind.FACE, confidence=0.96),
            S.TrackStop(at=at(8, 3), camera_id="t-corr-a",
                        camera_name="Building A corridor", place="Building A",
                        match=S.MatchKind.APPEARANCE, confidence=0.89),
            S.TrackStop(at=at(11, 20), camera_id="cnt-caf", camera_name="Cafeteria",
                        place="Cafeteria", match=S.MatchKind.FACE, confidence=0.92),
            S.TrackStop(at=at(14, 55), camera_id="c-main", camera_name="Main entrance",
                        place="Main entrance", match=S.MatchKind.FACE, confidence=0.95),
        ]
        return S.TrackResult(
            subject=S.PersonRef(id=query.person_id or "p-layla",
                                name=query.who or "Layla Ahmed",
                                type=S.PersonType.STUDENT, match=S.MatchKind.FACE),
            date=query.date, audit_id=entry.id, sightings=len(path),
            first_seen=path[0].at, last_seen=path[-1].at,
            metrics=[
                S.Metric(key="sightings", label="Sightings", value=len(path)),
                S.Metric(key="cameras", label="Cameras",
                         value=len({s.camera_id for s in path})),
            ],
            path=path,
            cameras=[S.CameraView(
                id="c-main", name="Main entrance", captured_at=at(7, 42),
                boxes=[box(0.18, 0.26, 0.20, 0.44, label="Layla Ahmed",
                           confidence=0.96, kind="match", match=S.MatchKind.FACE)],
                snapshot_url="/cameras/c-main/snapshot")],
        )


    def path_skeleton(
        self, person: str, on: str, actor: str,
        start: str | None = None, end: str | None = None,
    ) -> S.PathSkeleton:
        # Audit FIRST, exactly as the live store does — demo mode teaches the
        # same habit rather than a different one.
        entry = self._log(actor, "path.skeleton", person, f"{on} {start or ''}-{end or ''}")
        anchors = [
            S.PathAnchor(camera_id="c-main", camera_name="Main entrance",
                         place="Main entrance", at=at(7, 42), until=at(7, 43),
                         matches=6, score=0.71, face_px=112),
            S.PathAnchor(camera_id="cnt-caf", camera_name="Cafeteria",
                         place="Cafeteria", at=at(11, 20), until=at(11, 22),
                         matches=4, score=0.66, face_px=94),
        ]
        return S.PathSkeleton(
            subject=S.PersonRef(id="p-layla", name=person or "Layla Ahmed",
                                type=S.PersonType.STUDENT, match=S.MatchKind.FACE),
            date=on, audit_id=entry.id, anchors=anchors,
            appearance=[
                S.TrackStop(at=at(8, 3), camera_id="t-corr-a",
                            camera_name="Building A corridor", place="Building A",
                            match=S.MatchKind.APPEARANCE, confidence=0.89),
            ],
        )

    NO_ARCHIVE = ("Demo mode has no recorded-video archive, so there is no "
                  "footage to play behind a stop.")

    def start_leg(self, req: S.LegRequest, actor: str) -> S.LegJob:
        # Audited even though it refuses: an operator asking to watch somebody
        # is the thing worth recording, and it happened.
        self._log(actor, "path.leg", req.person_id or req.camera_id, "demo mode")
        raise SubsystemUnavailable(self.NO_ARCHIVE)

    def leg(self, job_id: str) -> S.LegJob:
        raise SubsystemUnavailable(self.NO_ARCHIVE)

    def leg_chunk(self, job_id: str, index: int):
        return None, self.NO_ARCHIVE

    def sweep_estimate(self, req: S.SweepRequest) -> S.SweepEstimate:
        # An estimate with no measurement behind it is the one number this
        # feature must never invent, and demo mode has no machine to measure.
        return S.SweepEstimate(
            seconds=0.0, camera_hours=0.0, cameras=0, allowed=False,
            reason=("Demo mode has no recorded video to sweep and no measured "
                    "speeds to estimate from."),
        )

    def start_sweep(self, req: S.SweepRequest, actor: str) -> S.SweepJob:
        self._log(actor, "path.sweep", req.person, "demo mode")
        raise SubsystemUnavailable(self.NO_ARCHIVE)

    def follow_stranger(self, point: S.ChunkPoint, req: S.SweepRequest,
                        actor: str) -> S.SweepJob:
        self._log(actor, "path.sweep", "an unidentified person", "demo mode")
        raise SubsystemUnavailable(self.NO_ARCHIVE)

    def sweep(self, job_id: str) -> S.SweepJob:
        raise SubsystemUnavailable(self.NO_ARCHIVE)

    def stop_sweep(self, job_id: str, actor: str) -> S.SweepJob:
        raise SubsystemUnavailable(self.NO_ARCHIVE)

    # -- following one person, live -----------------------------------------

    def follow_start(self, camera_id: str, x: float, y: float,
                     actor: str) -> S.FollowView:
        """Demo mode follows a fixture body, and audits it like the real one.

        No geometry is consulted, because there are no real bodies here to
        consult. That is the demo being a demo; the live store picks the body
        the click actually landed on.
        """
        if self._follow is not None and not self._follow.ended_reason:
            raise AlreadyBusy(
                f"Already following {self._follow.name or self._follow.stable_id}. "
                f"Stop that one first."
            )

        entry = self._log(actor, "track.follow", "Layla Ahmed",
                          f"{camera_id} at {x:.2f},{y:.2f}")
        self._follow_audit = entry.id
        self._follow = S.FollowView(
            stable_id="p7",
            camera_id="c-main",
            camera_name="Main entrance",
            place="Main entrance",
            since=now(),
            person_id="p-layla",
            name="Layla Ahmed",
            match=S.MatchKind.FACE,
            trail=[S.TrailHop(camera_id="c-main", camera_name="Main entrance",
                              place="Main entrance", at=now())],
        )
        return self._follow

    def follow_view(self) -> S.FollowView | None:
        return self._follow

    def follow_end(self, actor: str) -> S.FollowView | None:
        if self._follow is None or self._follow.ended_reason:
            return self._follow
        self._log(actor, "track.follow.end", self._follow.name, "manual")
        self._follow = self._follow.model_copy(update={"ended_reason": "manual"})
        return self._follow

    def follow_record_start(self, timer_seconds: float | None,
                            actor: str) -> S.FollowView:
        # The same refusal every other recording call gives in demo mode. A
        # fabricated segment with no file behind it is the fake save rule 4
        # forbids, and it would be fabricated exactly where an operator would
        # go looking for evidence.
        raise SubsystemUnavailable(self.NO_CAMERAS)

    def follow_record_stop(self, actor: str) -> S.FollowView:
        raise SubsystemUnavailable(self.NO_CAMERAS)

    # -- system -------------------------------------------------------------

    def _build_sources(self) -> list[S.CameraSource]:
        spec = [
            ("src-1", "NVR 1-2 - Main building", S.SourceType.NVR, "192.168.1.41", 32, "ok"),
            ("src-2", "NVR 3 - Building A", S.SourceType.NVR, "192.168.1.42", 32, "ok"),
            ("src-3", "DVR 4-6 - Building B", S.SourceType.DVR, "192.168.1.45", 48, "ok"),
            ("src-4", "DVR 7 - Building C", S.SourceType.DVR, "192.168.1.47", 16, "down"),
            ("src-5", "NVR 8 - Sports hall", S.SourceType.NVR, "192.168.1.51", 24, "ok"),
            ("src-6", "DVR 9-10 - Yards", S.SourceType.DVR, "192.168.1.55", 32, "ok"),
            ("src-7", "IP - Library", S.SourceType.IP_CAMERA, "192.168.1.80", 8, "ok"),
            ("src-8", "IP - Labs", S.SourceType.IP_CAMERA, "192.168.1.88", 15, "ok"),
            ("src-9", "Playground PTZ", S.SourceType.RTSP,
             "rtsp://192.168.1.130/main", 1, "auth"),
        ]
        return [
            S.CameraSource(id=i, name=n, type=t, ip=ip, channels=c,
                           status=S.SourceStatus(s),
                           last_error=("Recorder unreachable" if s == "down"
                                       else "Credentials rejected" if s == "auth"
                                       else None))
            for i, n, t, ip, c, s in spec
        ]

    #: Every capability the console can render, in the operator's words. One
    #: entry per thing a page can show, keyed by the store method that serves
    #: it. `LiveStore` answers the same list with real states; keeping the
    #: catalogue here means a new capability cannot be added to one and
    #: forgotten in the other.
    CAPABILITIES: tuple[tuple[str, str], ...] = (
        ("cameras", "Camera streams"),
        ("recording", "Video recording"),
        ("attendance", "Attendance register"),
        ("people", "People directory"),
        ("groups", "Groups"),
        ("count", "People counting"),
        ("track", "Track a person"),
        ("breaches", "Restricted zones"),
        ("stations", "Work stations"),
        ("weapons", "Weapon detection"),
        ("search_lost", "Bag detection"),
        ("vehicles", "Vehicle gate"),
        ("users", "Users and roles"),
        ("audit", "Audit trail"),
        ("attention", "Alerts"),
        ("incidents", "Incidents"),
        ("insights", "Insights and reports"),
        ("ask", "Ask"),
    )

    def capabilities(self) -> list[S.Capability]:
        """Fixtures, and they say so.

        Every number this store returns was invented to exercise the UI. That
        is legitimate — it is how the console gets built without cameras — but
        only while the screen admits it, so there is no branch here that could
        report LIVE by accident.
        """
        return [
            S.Capability(key=key, name=name, state=S.DataState.DEMO,
                         reason="Demo mode: every number on this page is invented.")
            for key, name in self.CAPABILITIES
        ]

    def health(self) -> S.SystemHealth:
        online = sum(s.channels for s in self._sources
                     if s.status is S.SourceStatus.OK)
        total = sum(s.channels for s in self._sources)
        uptime = (datetime.now(timezone.utc) - self._started).total_seconds()
        return S.SystemHealth(
            engine_host=_machine.engine_host(),
            cameras_online=online, cameras_total=total,
            recorders_online=sum(1 for s in self._sources
                                 if s.status is S.SourceStatus.OK),
            recorders_total=len(self._sources),
            severity=S.Severity.WARN if online < total else S.Severity.INFO,
            gpu_percent=0.61, cpu_percent=0.34, storage_percent=0.47,
            uptime_seconds=uptime,
            metrics=[
                S.Metric(key="gpu", label="GPU", value=0.61, unit="percent"),
                S.Metric(key="cpu", label="CPU", value=0.34, unit="percent"),
                S.Metric(key="storage", label="Storage", value=0.47, unit="percent"),
                S.Metric(key="uptime", label="Uptime 30d", value=0.996,
                         unit="percent"),
            ],
            recorders=[S.Recorder(id=s.id, name=s.name, cameras=s.channels,
                                  online=s.status is S.SourceStatus.OK, ip=s.ip)
                       for s in self._sources],
            pipeline=[
                S.PipelineStage(key="ingest", name="Camera ingest",
                                detail=f"{online} of {total} streams decoding",
                                healthy=online == total,
                                severity=(S.Severity.INFO if online == total
                                          else S.Severity.WARN),
                                restartable=False),
                S.PipelineStage(key="detect", name="Detection engine",
                                detail="Person + weapons running", healthy=True,
                                severity=S.Severity.INFO, restartable=False,
                                model_version="coco-yolov8s"),
                S.PipelineStage(key="storage", name="Clip storage",
                                detail="30 day retention, 47% used", healthy=True,
                                severity=S.Severity.INFO),
            ],
            cameras=[S.CameraView(id="sy-c3", name="Building C - Cam 3",
                                  offline=True, stale=True, captured_at=at(6, 4))],
        )

    def sources(self) -> list[S.CameraSource]:
        return list(self._sources)

    def areas(self) -> list[str]:
        return ["Main building", "Building A", "Building B", "Building C",
                "Sports hall", "Yards", "Library", "Labs"]

    def scan(self) -> S.ScanResult:
        known = {s.ip for s in self._sources}
        return S.ScanResult(available=True, devices=[
            S.FoundDevice(name="HIK-DS7616 (Building D)", ip="192.168.1.60",
                          channels=16, type=S.SourceType.DVR),
            S.FoundDevice(name="Dahua NVR (Annex)", ip="192.168.1.63", channels=8,
                          type=S.SourceType.NVR),
            S.FoundDevice(name="IP cam - Gate 2", ip="192.168.1.80", channels=1,
                          type=S.SourceType.IP_CAMERA,
                          duplicate="192.168.1.80" in known),
        ])

    def connect_dvr(self, req: S.DvrConnectRequest) -> S.DvrConnectResult:
        """Demo mode: the channels the caller asked about, all answering.

        This IS a fixture, and in demo mode that is honest - the whole store is
        fixtures and `capabilities()` says so. What it must not do any more is
        invent a channel *list*: it answers about exactly the channels it was
        asked about, so the shape it returns is one the live store could also
        produce. Inheriting this into `LiveStore` is what made a switched-off
        recorder report sixteen cameras, and `LiveStore` now overrides it.
        """
        return S.DvrConnectResult(
            reachable=True,
            checked=len(req.channels),
            status=S.SourceStatus.OK,
            source_id=f"src-{len(self._sources) + 1}",
            channels=[
                S.DvrChannel(
                    channel=channel,
                    name=f"{req.name or req.host} - Cam {channel}",
                    enabled=True, checked=True, status=S.SourceStatus.OK,
                    resolution="704x576", latency_ms=142.0,
                    source=f"rtsp://{req.host}:{req.port}/ch{channel}",
                )
                for channel in req.channels
            ],
        )

    # -- recording ----------------------------------------------------------
    #
    # Demo mode has no cameras, so there is nothing to record. Returning a
    # plausible-looking recording here would be a fake save: the operator
    # presses stop, is told a file was written, and goes looking for it.

    NO_CAMERAS = "There are no real cameras in demo mode, so nothing can be recorded."

    def recording(self, camera_id: str) -> S.RecordingResult:
        return S.RecordingResult(ok=False, reason=self.NO_CAMERAS)

    def start_recording(self, camera_id: str, actor: str) -> S.RecordingResult:
        return S.RecordingResult(ok=False, reason=self.NO_CAMERAS)

    def stop_recording(self, camera_id: str, actor: str) -> S.RecordingResult:
        return S.RecordingResult(ok=False, reason=self.NO_CAMERAS)

    def test_connection(self, req: S.TestConnectionRequest) -> S.TestConnectionResult:
        return S.TestConnectionResult(
            ok=True, status=S.SourceStatus.OK, latency_ms=142.0,
            camera=S.CameraView(id="test", name="Test connection",
                                captured_at=now(), people_count=0,
                                snapshot_url="/cameras/test/snapshot"),
        )

    # -- directory ----------------------------------------------------------

    def _build_people(self) -> list[S.DirectoryPerson]:
        spec = [
            ("p-layla", "Layla Ahmed", S.PersonType.STUDENT, "Grade 8", "Grade 8 - B",
             "Rana Ahmed", "mother", "+20 100 555 0143", True,
             S.AttendanceStatus.ON_TIME),
            ("p-omar", "Omar Khaled", S.PersonType.STUDENT, "Grade 8", "Grade 8 - A",
             "Khaled Fahmy", "father", "+20 100 555 0177", True,
             S.AttendanceStatus.LATE),
            ("p-youssef", "Youssef Ali", S.PersonType.STUDENT, "Grade 9", "Grade 9 - C",
             "Mona Ali", "mother", "+20 100 555 0192", False,
             S.AttendanceStatus.ABSENT),
            ("p-nassar", "Tarek Nassar", S.PersonType.STAFF, "All staff", "IT lead",
             None, None, None, True, S.AttendanceStatus.ON_TIME),
            ("p-samia", "Samia Farouk", S.PersonType.STAFF, "All staff", "Deputy head",
             None, None, None, True, S.AttendanceStatus.ON_TIME),
            ("p-dhl", "DHL courier", S.PersonType.VISITOR, None,
             "Registered Jul 28, one day", None, None, None, False, None),
        ]
        return [
            S.DirectoryPerson(id=i, name=n, type=t, group=g, detail=d,
                              guardian_name=gn, guardian_relation=gr,
                              guardian_phone=gp, photo_on_file=ph,
                              attendance_today=a)
            for i, n, t, g, d, gn, gr, gp, ph, a in spec
        ]

    def people(self) -> list[S.DirectoryPerson]:
        return list(self._people)

    def remove_person(self, person_id: str, actor: str) -> bool:
        """Take somebody out of the demo directory, and mean it.

        The demo is a working demo: a Remove button that visibly did nothing
        here would teach an evaluator that the feature does not work. The row
        goes for the life of the process, and the audit entry is written first
        exactly as the live store writes it.
        """
        person = next((p for p in self._people if p.id == person_id), None)
        if person is None:
            return False

        self._log(actor, "person.remove", person.name,
                  "removed from the directory and the face gallery")
        self._people = [p for p in self._people if p.id != person_id]
        return True

    def excuse(self, person_id: str, on: str, actor: str,
               reason: str | None = None) -> S.AttendanceRecord:
        # Demo mode keeps no ledger. Saying so beats a fake save (rule 4).
        raise SubsystemUnavailable(
            "demo mode keeps no attendance records, so nobody can be excused")

    def timesheet(self, start: str, end: str, type: str | None = None,
                  group: str | None = None) -> S.Timesheet:
        # Demo mode keeps no days to add up. An empty sheet, not an invented one.
        return S.Timesheet(from_=start, to=end)

    def week(self, person_id: str, on: str) -> list[S.AttendanceDay]:
        return []

    def note_enrolment(self, actor: str, name: str, group: str | None,
                       photos: int) -> None:
        self._log(actor, "person.enrol", name,
                  f"{photos} photos" + (f", group {group}" if group else ""))

    def groups(self) -> list[S.GroupSummary]:
        # Everyone first and holding all of them, exactly as the live store
        # builds it — a demo that groups people differently from the product
        # teaches an evaluator the wrong thing about the product.
        #
        # 507 is Grades 7-9 plus staff. Bus riders overlaps those, which is
        # the point: the specific groups are not slices of a pie.
        return [
            S.GroupSummary(name="Everyone", people=507, classes=None, here=480),
            S.GroupSummary(name="All staff", people=96, classes=None, here=91),
            S.GroupSummary(name="Bus riders", people=214, classes=None, here=203),
            S.GroupSummary(name="Grade 7", people=138, classes=5, here=130),
            S.GroupSummary(name="Grade 8", people=142, classes=5, here=133),
            S.GroupSummary(name="Grade 9", people=131, classes=5, here=126),
        ]

    def group(self, name: str) -> S.GroupDetail | None:
        summary = next((g for g in self.groups() if g.name == name), None)
        if summary is None:
            return None
        return S.GroupDetail(
            summary=summary,
            roster=self.attendance("group", name, str(TODAY)).records,
        )

    def history(self, person: str) -> S.PersonHistory | None:
        who = next((p for p in self._people
                    if p.id == person or p.name == person), None)
        if who is None:
            return None
        trend = [
            S.AttendanceTrend(date=str(TODAY - timedelta(days=i)),
                              label=["Mon", "Tue", "Wed", "Thu", "Fri"][4 - i],
                              present_ratio=r, status=s)
            for i, (r, s) in enumerate([
                (1.0, S.AttendanceStatus.ON_TIME),
                (1.0, S.AttendanceStatus.LATE),
                (0.0, S.AttendanceStatus.ABSENT),
                (1.0, S.AttendanceStatus.ON_TIME),
                (1.0, S.AttendanceStatus.ON_TIME),
            ])
        ]
        return S.PersonHistory(
            person=who, period_label="Last 30 school days",
            present_days=27, total_days=30,
            metrics=[
                S.Metric(key="present", label="Days present", value=27, total=30),
                S.Metric(key="late", label="Times late", value=2),
                S.Metric(key="rate", label="Attendance", value=0.9, unit="percent"),
            ],
            trend=trend,
            flags=[S.AttendanceFlag(date=str(TODAY - timedelta(days=2)),
                                    detail="Absent, no guardian contact",
                                    kind="absence", severity=S.Severity.WARN)],
        )

    def push_key(self) -> S.PushKey:
        return S.PushKey(available=False,
                         reason="Phone notifications need the live engine, not this demo store.")

    def register_push_device(self, user, body):
        raise SubsystemUnavailable("Phones cannot be registered in this demo store.")

    def push_devices(self, user) -> list[S.PushDevice]:
        return []

    def remove_push_device(self, user, device_id: str) -> None:
        raise SubsystemUnavailable("Phones cannot be removed in this demo store.")

    def users(self) -> list[S.User]:
        return [
            S.User(id="u1", name="Mohamed Fouad", email="mohamed61fouad@gmail.com",
                   role=S.Role.ADMIN, last_active=now()),
            S.User(id="u2", name="Tarek Nassar", email="t.nassar@example.com",
                   role=S.Role.IT, last_active=at(8, 12)),
        ]

    def set_user_role(self, actor: str, user_id: str, role: str) -> S.User:
        raise SubsystemUnavailable("Accounts are not available in demo mode.")

    def create_user(self, actor: str, *, name: str, email: str, role: str,
                    password: str) -> S.User:
        raise SubsystemUnavailable("Accounts are not available in demo mode.")

    # -- attention / settings / audit ---------------------------------------

    def _build_attention(self) -> list[S.AttentionItem]:
        return [
            S.AttentionItem(id="breach-chem", kind="intrusion", at=at(6, 12),
                            severity=S.Severity.CRITICAL,
                            title="Chemistry lab entered out of hours",
                            detail="Unidentified person, 41 seconds",
                            target="intrusion", target_id="b1"),
            S.AttentionItem(id="cam-c3-down", kind="camera", at=at(6, 4),
                            severity=S.Severity.WARN,
                            title="Building C - Cam 3 offline",
                            detail="No signal since 6:04am", target="system",
                            target_id="sy-c3"),
        ]

    def attention(self) -> list[S.AttentionItem]:
        return list(self._attention)

    def acknowledge(self, item_id: str, actor: str) -> S.AttentionItem | None:
        for i, item in enumerate(self._attention):
            if item.id == item_id:
                self._attention[i] = item.model_copy(update={"acknowledged": True})
                self._log(actor, "attention.ack", item_id, None)
                return self._attention[i]
        return None

    def school_profile(self) -> S.SchoolProfile:
        hours = overlay(self._seed_hours, self._site)
        pacing = site_store.delivery(self._site)
        return S.SchoolProfile(
            name=self._site.get("name", SCHOOL_NAME),
            hours_from=hours.start.strftime("%H:%M"),
            hours_to=hours.end.strftime("%H:%M"),
            term_from=hours.term_from, term_to=hours.term_to,
            late_cutoff=hours.late_cutoff.strftime("%H:%M"),
            timezone=site_store.timezone_name("Africa/Cairo", self._site),
            working_days=sorted(hours.working_days),
            timezone_choices=list(site_store.TIMEZONES),
            clip_retention_days=site_store.clip_retention_days(30, self._site),
            clip_retention_choices=list(site_store.CLIP_DAYS),
            # The demo store has no disk of its own to report: absent, never 0.
            quiet_on=pacing.quiet_on, quiet_from=pacing.quiet_from,
            quiet_to=pacing.quiet_to, repeat_minutes=pacing.repeat_minutes,
            repeat_choices=list(site_store.REPEAT_MINUTES),
            daily_report_time=site_store.report_times(self._site)[0],
            weekly_report_time=site_store.report_times(self._site)[1],
        )

    def save_site_settings(self, actor: str,
                           update: S.SiteSettingsUpdate) -> S.SchoolProfile:
        """Held in memory, like everything else the demo store does."""
        changes = checked_changes(
            self._seed_hours, self._site,
            update.model_dump(exclude_unset=True, exclude_none=True))
        self._log(actor, "settings.site", "site settings",
                  ", ".join(f"{k} -> {v}" for k, v in sorted(changes.items())))
        self._site.update(changes)
        return self.school_profile()

    # -- licence (spec 028) ---------------------------------------------------
    #
    # The demo store has no box, no serial and no key. It must never answer
    # Pro (rule 4): it says Free and why, and refuses to activate anything.

    def licence(self) -> S.Licence:
        from vg.config import FEATURES
        from vg.licence import FREE_FEATURES, FREE_PLACES

        return S.Licence(
            plan="free", places_allowed=FREE_PLACES,
            ask_on=self._developer_mode("ask") != "off",
            features=[S.LicenceFeature(feature=f, status="included" if f in FREE_FEATURES
                                       else "not_in_plan", free=f in FREE_FEATURES)
                      for f in sorted(FEATURES)],
            problem="This is the demo console: there is no box and no licence here.")

    def activate_licence(self, actor: str,
                         body: S.ActivateLicenceRequest) -> S.LicenceActivation:
        raise SubsystemUnavailable(
            "This is the demo console: keys can only be activated on a real box.")

    def _feature_included(self, feature: str) -> bool:
        """Whether the licence lets `feature` run now. The demo store has no
        licence to narrow anything; LiveStore asks its own."""
        return True

    # -- alert delivery (spec 013) --------------------------------------------
    #
    # Demo state, mutated in memory so the Settings page's state machines can
    # be exercised with `-Mock`. It never pretends to send: the demo store has
    # no courier, so a test send is logged as skipped for want of keys - the
    # same answer a real engine with no .env gives. Contacts are placeholders.

    def _alert_demo(self) -> dict:
        demo = getattr(self, "_alerts_state", None)
        if demo is None:
            demo = self._alerts_state = {
                "rules": {
                    "weapon": S.AlertRule(kind="weapon", in_app=True, email=True),
                    "intrusion": S.AlertRule(kind="intrusion", in_app=True, email=True),
                    "vehicles": S.AlertRule(kind="vehicles", in_app=True,
                                            vehicle_blacklist=True,
                                            vehicle_unknown=False,
                                            vehicle_expired=True),
                    "camera": S.AlertRule(kind="camera", in_app=True, email=True),
                    "attendance": S.AlertRule(kind="attendance", in_app=None,
                                              email=True),
                },
                "recipients": [
                    S.Recipient(id="demo-r1", channel="email",
                                destination="head.security@school.example",
                                name="Head of security",
                                language="ar", enabled=True, created_at=at(7, 0)),
                    S.Recipient(id="demo-r2", channel="email",
                                destination="security@school.example",
                                name="Security office", language="en", enabled=True,
                                created_at=at(7, 0)),
                ],
                "deliveries": [
                    S.DeliveryRow(id="demo-d1", at=at(6, 12), kind="intrusion",
                                  channel="email", recipient_id="demo-r2",
                                  recipient_name="Security office",
                                  outcome="skipped", reason="provider_missing"),
                ],
            }
        return demo

    def alert_settings(self) -> S.AlertSettings:
        from vg.alerts.events import CHANNELS
        from vg.alerts.providers import REQUIRED_ENV

        demo = self._alert_demo()
        rules, people = demo["rules"], demo["recipients"]
        unreached = [
            S.Unreached(kind=kind, channel=channel)
            for kind, rule in rules.items() for channel in CHANNELS
            if getattr(rule, channel)
            and not any(p.channel == channel and p.enabled for p in people)
        ]
        return S.AlertSettings(
            sending="off", rules=list(rules.values()), recipients=list(people),
            channels=[S.ChannelStatus(channel=c, configured=False,
                                      missing=list(REQUIRED_ENV[c])) for c in CHANNELS],
            unreached=unreached,
            report=S.ReportStatus(time="12:00", state="scheduled",
                                  term_from="2025-09-01", term_to="2026-06-20"),
        )

    def update_rule(self, kind: str, update: S.AlertRuleUpdate,
                    actor: str) -> S.AlertRule:
        rules = self._alert_demo()["rules"]
        if kind not in rules:
            raise KeyError(kind)
        changes = update.model_dump(exclude_unset=True, exclude_none=True)
        current = rules[kind]
        if "in_app" in changes and current.in_app is None:
            raise ValueError(f"in_app is not offered for {kind}")
        if kind != "vehicles" and any(k.startswith("vehicle_") for k in changes):
            raise ValueError("the gate switches belong to the vehicles rule only")
        self._log(actor, "alerts.rule", kind,
                  ", ".join(f"{k} {'on' if v else 'off'}" for k, v in sorted(changes.items()))
                  or "no change")
        rules[kind] = current.model_copy(update=changes)
        return rules[kind]

    def add_recipient(self, body: S.RecipientCreate, actor: str) -> S.Recipient:
        from vg.alerts.store import (DuplicateRecipient, mask_destination,
                                     normalise_destination)

        people = self._alert_demo()["recipients"]
        destination = normalise_destination(body.channel, body.destination)
        if any(p.channel == body.channel and p.destination == destination for p in people):
            raise DuplicateRecipient(f"{destination} is already listed for {body.channel}")
        self._log(actor, "alerts.recipient.add", body.name,
                  f"{body.channel} {mask_destination(destination)}")
        person = S.Recipient(
            id=f"demo-r{len(people) + 1}-{random.randint(1000, 9999)}",
            channel=body.channel, destination=destination, name=body.name.strip(),
            language=body.language, enabled=body.enabled, created_at=now())
        people.append(person)
        return person

    def edit_recipient(self, recipient_id: str, body: S.RecipientUpdate,
                       actor: str) -> S.Recipient:
        from vg.alerts.store import normalise_destination

        people = self._alert_demo()["recipients"]
        for index, person in enumerate(people):
            if person.id == recipient_id:
                changes = body.model_dump(exclude_unset=True, exclude_none=True)
                if "destination" in changes:
                    changes["destination"] = normalise_destination(
                        person.channel, changes["destination"])
                self._log(actor, "alerts.recipient.edit", person.name,
                          ", ".join(sorted(changes)) or "no change")
                people[index] = person.model_copy(update=changes)
                return people[index]
        raise KeyError(recipient_id)

    def remove_recipient(self, recipient_id: str, actor: str) -> None:
        people = self._alert_demo()["recipients"]
        for person in people:
            if person.id == recipient_id:
                self._log(actor, "alerts.recipient.remove", person.name, person.channel)
                people.remove(person)
                return
        raise KeyError(recipient_id)

    def test_send(self, recipient_id: str, actor: str) -> S.DeliveryRow:
        demo = self._alert_demo()
        person = next((p for p in demo["recipients"] if p.id == recipient_id), None)
        if person is None:
            raise KeyError(recipient_id)
        self._log(actor, "alerts.test", person.name, person.channel)
        row = S.DeliveryRow(
            id=f"demo-d{len(demo['deliveries']) + 1}", at=now(), kind="test",
            channel=person.channel, recipient_id=person.id,
            recipient_name=person.name,
            outcome="skipped", reason="provider_missing")
        demo["deliveries"].insert(0, row)
        return row

    def _visible_deliveries(self) -> list[S.DeliveryRow]:
        demo = self._alert_demo()
        hidden = demo.setdefault("hidden", set())
        return [r for r in demo["deliveries"] if r.id not in hidden]

    def deliveries(self, limit: int, offset: int = 0, outcome: str | None = None,
                   recipient: str | None = None) -> S.DeliveryLog:
        def who(row) -> str:
            return row.recipient_id or "-"

        visible = self._visible_deliveries()
        by_who = [r for r in visible if not recipient or who(r) == recipient]
        by_outcome = [r for r in visible if not outcome or r.outcome == outcome]
        both = [r for r in by_who if not outcome or r.outcome == outcome]
        outcomes: dict[str, int] = {}
        for row in by_who:
            outcomes[row.outcome] = outcomes.get(row.outcome, 0) + 1
        people: dict[str | None, S.DeliveryRecipientCount] = {}
        for row in by_outcome:
            entry = people.setdefault(row.recipient_id, S.DeliveryRecipientCount(
                id=row.recipient_id, name=row.recipient_name, count=0))
            entry.count += 1
        start = max(0, offset)
        return S.DeliveryLog(
            available=True, rows=both[start:start + limit],
            total=len(both), outcomes=outcomes,
            recipients=sorted(people.values(), key=lambda c: -c.count),
            keep_days=90)

    def delete_deliveries(self, ids: list[str], actor: str) -> S.DeliveriesDeleted:
        demo = self._alert_demo()
        wanted = {r.id for r in self._visible_deliveries()
                  if r.id in ids and r.outcome != "queued"}
        self._log(actor, "alerts.deliveries.delete", None, f"{len(ids)} message(s)")
        demo.setdefault("hidden", set()).update(wanted)
        return S.DeliveriesDeleted(deleted=[i for i in dict.fromkeys(ids) if i in wanted])

    def clear_deliveries(self, actor: str) -> S.DeliveriesDeleted:
        demo = self._alert_demo()
        ids = [r.id for r in self._visible_deliveries() if r.outcome != "queued"]
        self._log(actor, "alerts.deliveries.clear", None, f"{len(ids)} message(s)")
        demo.setdefault("hidden", set()).update(ids)
        return S.DeliveriesDeleted(deleted=ids)

    def restore_deliveries(self, ids: list[str], actor: str) -> S.DeliveriesRestored:
        hidden = self._alert_demo().setdefault("hidden", set())
        back = [i for i in dict.fromkeys(ids) if i in hidden]
        self._log(actor, "alerts.deliveries.restore", None, f"{len(ids)} message(s)")
        hidden.difference_update(back)
        return S.DeliveriesRestored(restored=back)

    def audit(self, limit: int) -> list[S.AuditEntry]:
        return list(reversed(self._audit))[:limit]

    #: Spec 032: the box's `DeveloperStore`, attached by the lifespan, or None.
    #: What the developer console applied (feature switches, Ask allowance).
    developer = None

    def _developer_setting(self, key: str, default=None):
        developer = self.developer
        if developer is None:
            return default
        try:
            return developer.get(key, default)
        except Exception:  # noqa: BLE001 - a broken read never changes a feature
            log.exception("developer settings could not be read")
            return default

    def _developer_mode(self, feature: str) -> str:
        """"plan", "on" or "off" for one of the developer console's features."""
        modes = self._developer_setting("feature_modes") or {}
        return str(modes.get(feature, "plan"))

    def log_access(self, actor: str, action: str, subject: str | None,
                   detail: str) -> S.AuditEntry:
        """Sign-in, lockout and sign-up entries, written by the API layer
        (spec 020). `detail` says where the attempt came from. Written
        before the answer, like every audit entry."""
        return self._log(actor, action, subject, detail)

    def _log(self, actor: str, action: str, subject: str | None,
             detail: str | None) -> S.AuditEntry:
        entry = S.AuditEntry(id=f"a{len(self._audit) + 1}", at=now(), actor=actor,
                             action=action, subject=subject, detail=detail)
        self._audit.append(entry)
        return entry

    # -----------------------------------------------------------------------
    # Ask — the natural-language query console (P12)
    #
    # Implemented HERE, on MockStore, and deliberately not overridden on
    # LiveStore. It looks like fixture code serving a production path, which is
    # the bug P0-01 killed, and it is the opposite: `ask` holds no data. It
    # masks, parses, then calls `self.attendance(...)` / `self.breaches(...)` /
    # whichever the menu names, and Python resolves `self` to whichever store
    # is mounted. One orchestration answers from fixtures in demo mode and from
    # live data in production, and the result carries whatever honesty
    # labelling that store already attaches.
    #
    # Writing it twice would be two orchestrations to keep in step, and the
    # mock one would rot silently because the tests would use it.
    # `test_ask.py` asserts `LiveStore.ask is MockStore.ask`, so the day
    # somebody overrides it that is a decision rather than an accident.
    # -----------------------------------------------------------------------

    def ask(self, question: str, actor: str,
            parser: object | None = None, role: str = "admin",
            history: list[S.AskTurn] | None = None) -> S.AskAnswer:
        """Answer one question from one existing query, or say why not.

        `history` is the chat's memory of the last exchanges, oldest first
        (owner, 18 Nov 2026): what was asked and Ask's own closing question,
        never a result. Nothing is stored here; it is masked with the
        question and shown to the parser, so a reply like "yes" is read in
        context.

        `role` is the asker's. A query whose `reads` path is admin-only under
        `auth/deps.py` is refused to anyone else with `ask.adminsOnly`, so
        the role rule stays decided in one place - the path table - and Ask
        is not a way around it. The route always passes the session's role.
        """
        from vg.api import notes
        from vg.ask import Dictionary, find, mask, unmask, unrecognised
        from vg.ask.mask import AMBIGUOUS
        from vg.ask.menu import TODAY
        from vg.ask.greeting import is_greeting
        from vg.ask.parser import ParserUnavailable

        # 1. Mask, locally, before anything can leave. The dictionary is built
        #    per question and never cached: a stale one is a name that leaves.
        dictionary = Dictionary.build(self._ask_names(), self._ask_plates())
        masked, used = mask(question, dictionary)
        # The earlier exchanges are masked with the SAME dictionary, one text
        # at a time. A placeholder is fixed by the dictionary (the person's
        # number is decided when it is built), not by position in the text, so
        # PERSON_1 in an earlier turn is PERSON_1 in this question - no joined
        # text and no separator needed. `used` gathers every placeholder from
        # every text, so `unmask` works on the model's answer wherever the name
        # was first written. `said` is Ask's own sentence, already unmasked on
        # its way to the guard's screen, so it is masked again here.
        turns: list[tuple[str, str | None]] = []
        history_texts: list[str] = []
        for turn in history or []:
            asked_masked, asked_used = mask(turn.asked, dictionary)
            used.update(asked_used)
            said_masked = None
            if turn.said:
                said_masked, said_used = mask(turn.said, dictionary)
                used.update(said_used)
            turns.append((asked_masked, said_masked))
            # Only what the guard typed is checked for stray words. `said` is
            # Ask's own sentence (names in it are masked above), and checking
            # it made every Arabic or Franco reply warn about Ask's own words.
            history_texts.append(turn.asked)
        # Words the site does not know — minus the ones it plainly does. An
        # area or a group is not a person, and warning that "Library" left the
        # site is noise. Noise is how a warning stops being read, and this one
        # has a real job: it is the only sign that a visitor's name went.
        site_words = {
            w.casefold()
            for name in [*self._ask_places(), *self._ask_groups()]
            for w in str(name).split()
        }
        # The history goes where the question goes, so a word the site does
        # not know in an earlier turn is reported too.
        stray: list[str] = []
        for text in [question, *history_texts]:
            for w in unrecognised(text, dictionary):
                if (w.casefold() not in site_words
                        and w.casefold() not in {s.casefold() for s in stray}):
                    stray.append(w)

        # 2. Audit BEFORE the send, not after. The row records the question as
        #    typed and the exact text about to leave, so a question asked
        #    during an outage is still a question asked. `detail` gains the
        #    resolved query below — the row's identity and timestamp are fixed
        #    here and never rewritten.
        # 2a. The limited plan's allowance, checked before anything is sent.
        #     A question after the day's tokens are used is still recorded
        #     (the audit row is written next), but nothing leaves and nothing
        #     is spent.
        usage = self.ask_usage()
        spent = (usage.allowance is not None and usage.used >= usage.allowance)
        # A model on this machine sends nothing anywhere. Saying "sent" — in
        # the audit trail or on screen — would be untrue (rule 4).
        if parser is None:
            parser = self._ask_parser()
        leaves = getattr(parser, "leaves_site", True)
        # The earlier exchanges went (or were read on site) with the question,
        # masked: the row says how many, so it never understates what the model
        # saw. `AskAnswer.sent_off_site` still shows the question alone. They
        # also cost tokens from the Free plan's daily allowance - the parser
        # reports what it used, prompt included, so nothing is changed there.
        earlier = f" (+{len(turns)} earlier exchanges)" if turns else ""
        entry = self._log(actor, "ask", question,
                          "refused: allowance used" if spent
                          else f"sent: {masked}{earlier}" if leaves
                          else f"answered on site: {masked}{earlier}")

        # How full Ask's memory of this chat is (spec 031 part 3), from the
        # same cut the model is shown, so the ring never disagrees with it.
        from vg.ask.parser import HISTORY_EXCHANGES, memory_of

        percent, forgetting = memory_of(turns)
        memory = S.AskMemory(percent=percent, forgetting=forgetting)

        # The model's closing question, set once the parser has answered.
        say: str | None = None
        # The parser's label ("lookup", "chat", "weapons", "action", ...),
        # set once it has answered: the writer is told why there is no
        # lookup, not only that there is none.
        kind: str | None = None

        def answer(outcome: S.AskOutcome, *, write: bool = True,
                   facts: list[str] | None = None, summary: str | None = None,
                   anything: bool | None = None, chart=None,
                   live: bool = False, **kw) -> S.AskAnswer:
            kw.setdefault("say", say)
            note = kw.pop("note", None)
            # The words that left are worth saying whatever else happened, but
            # never in place of the real reason for a failure.
            if (note is None and stray and leaves
                    and outcome is S.AskOutcome.ANSWERED):
                note = notes.note("ask.words_left_site", words=", ".join(stray))
            result = S.AskAnswer(outcome=outcome, note=note,
                                 sent_off_site="" if spent or not leaves else masked,
                                 audit_id=entry.id, usage=self.ask_usage(),
                                 memory=memory, **kw)
            # Spec 031: the model words the reply from the real result. Only
            # a parser that can write does (the local one); `write=False`
            # where no model call may happen (allowance used, model down).
            writer = getattr(parser, "write", None) if write else None
            if writer is None:
                return with_memory(result)
            from vg.ask import blocks as B

            extra = list(facts or [])
            if B.can_chart(chart):
                extra.append("A chart is available: SHOW: chart puts it under your reply.")
            reply, verdict, pieces = self._ask_reply(
                writer, result, question, masked, turns, dictionary, used,
                kind=kind, extra=extra, summary=summary, anything=anything)
            entry.detail = f"{entry.detail} -> {verdict}"
            if reply:
                result = result.model_copy(update={
                    "reply": reply, "say": None,
                    "blocks": _ask_blocks(result, pieces, reply, chart, live,
                                          question)})
            return with_memory(result)

        def with_memory(result: S.AskAnswer) -> S.AskAnswer:
            """The memory as it will be for the NEXT question: this exchange
            included. Reported before it, the ring would warn one exchange
            late. Ask's words are masked like the history the chat sends."""
            said = result.reply or result.say
            nxt = [*turns, (masked, mask(said, dictionary)[0] if said else None)]
            percent, forgetting = memory_of(nxt[-HISTORY_EXCHANGES:])
            return result.model_copy(update={"memory": S.AskMemory(
                percent=percent, forgetting=forgetting or len(nxt) > HISTORY_EXCHANGES)})

        if self._developer_mode("ask") == "off":
            # Switched off for this box in the developer console (spec 032).
            return answer(S.AskOutcome.UNAVAILABLE, write=False,
                          note=notes.note("ask.cloud_unavailable",
                                          reason="Ask is switched off on this box"))

        if spent:
            return answer(S.AskOutcome.UNAVAILABLE, write=False,
                          note=notes.note("ask.quota_spent",
                                          allowance=usage.allowance))

        # 3. Parse. Every failure is a payload, never a 5xx. Whatever the
        #    parser reports it used is counted, answered or not: a question
        #    the model read and could not place still cost what it cost —
        #    with one exception, below.
        def charge(tokens) -> None:
            if tokens:
                self._ask_ledger().spend(self._ask_today(), tokens)

        tokens = None
        try:
            try:
                # History only when there is some, so a parser written before
                # it existed (one argument) still works for a first question.
                parsed = (parser.parse(masked, history=turns) if turns
                          else parser.parse(masked))
            finally:
                tokens = getattr(parser, "last_tokens", None)
        except ParserUnavailable as exc:
            # "Hello" while the model is down (loading, crashed, being
            # tried again) is answered kindly, not with an outage notice
            # that reads like the system is broken. Never charged, like
            # every greeting (owner, 17 Nov 2026).
            if is_greeting(question):
                entry.detail = f"{entry.detail} -> greeting, model down"
                return answer(S.AskOutcome.UNAVAILABLE, write=False,
                              note=notes.note("ask.greeting_offline"))
            charge(tokens)
            return answer(S.AskOutcome.UNAVAILABLE, write=False,
                          note=notes.note("ask.cloud_unavailable",
                                          reason=exc.reason))
        except Exception:
            charge(tokens)
            raise

        # 3a. A question about a feature this box's plan does not include
        #     (spec 028, P14-FR-744). The model has to read the question to
        #     know it is about car plates, so the check comes after the parse
        #     — but that one refusal costs nothing: the site did not get an
        #     answer it could have had. Every other outcome is charged.
        say = _closing_question(parsed.say, used)
        kind = parsed.kind
        routed = None if (parsed.kind == "unclear" and say) else find(parsed.query)
        not_in_plan = (routed is not None and routed.feature is not None
                       and not self._feature_included(routed.feature))
        # Small talk is answered like a person would, and never taken from
        # the day's allowance — saying hello must not cost a question. The
        # console never says so either (owner, 16 Nov 2026).
        chat = parsed.kind == "chat" and bool(say)
        if not (not_in_plan or chat):
            charge(tokens)

        if chat:
            entry.detail = f"{entry.detail} -> chat"
            return answer(S.AskOutcome.CHAT)

        # The question could mean two things — "who entered from gate 1":
        # cars, or people? The model asks, in its own words, rather than
        # picking one. The guard's reply is joined to this question by the
        # chat and asked again.
        if parsed.kind == "unclear" and say:
            entry.detail = f"{entry.detail} -> unclear"
            return answer(S.AskOutcome.NEEDS_DETAIL)

        query = find(parsed.query)
        if query is None:
            entry.detail = f"{entry.detail} -> unsupported"
            # Not about the site (weather, maths): the model's one friendly
            # line declines it — kinder than the long list of what Ask knows.
            # Every other refusal keeps the engine's own reason.
            if parsed.kind == "off_topic" and say:
                return answer(S.AskOutcome.UNSUPPORTED)
            return answer(S.AskOutcome.UNSUPPORTED,
                          note=notes.note("ask.unsupported"))

        if not_in_plan:
            entry.detail = f"{entry.detail} -> {query.id} refused: not in the plan"
            # An administrator can change the plan; IT can only be told the
            # feature is not set up here — never sold to. Two literal calls:
            # test_notes finds every emitted code by reading the source.
            if role == "admin":
                return answer(S.AskOutcome.UNSUPPORTED,
                              note=notes.note("ask.notInPlan", feature=query.feature))
            return answer(S.AskOutcome.UNSUPPORTED,
                          note=notes.note("ask.notSetUp", feature=query.feature))

        # 3b. The same path rule the rest of the API obeys. Refused before any
        #     parameter is resolved or any store method runs, and the audit
        #     row above already records that it was asked.
        if role != "admin" and requires_admin("GET", query.reads):
            entry.detail = f"{entry.detail} -> {query.id} refused: admins only"
            return answer(S.AskOutcome.UNSUPPORTED,
                          note=notes.note("ask.adminsOnly"))

        # 4. Resolve placeholders back to real values, locally.
        params = unmask(dict(parsed.params), used)
        assumed: list[str] = []
        for spec in query.params:
            if params.get(spec.name):
                continue
            if spec.default == TODAY:
                params[spec.name] = self._ask_today()
                assumed.append(spec.name)
            elif spec.default:
                params[spec.name] = spec.default
                assumed.append(spec.name)

        understood = S.AskUnderstanding(query=query.id, params=params,
                                        assumed=assumed)
        entry.detail = f"{entry.detail} -> {query.id} {params}"

        # A name two enrolled people share was masked — to nobody. The name
        # did not leave the site, and Ask must not now pick one of them.
        unclear = next(
            (spec.name for spec in query.params
             if AMBIGUOUS in str(parsed.params.get(spec.name, ""))), None)

        missing = unclear or parsed.missing or next(
            (name for name in query.required if not params.get(name)), None) or (
            query.needs(params) if query.needs else None)
        if missing:
            return answer(S.AskOutcome.NEEDS_DETAIL, understood=understood,
                          note=notes.note("ask.needs_detail", parameter=missing))

        # 5. A feature that records nothing has no answer to give in any
        #    shape. Saying "nothing found" would describe a search that never
        #    ran, so it says what is actually true and offers the page.
        if query.stores_nothing:
            return answer(S.AskOutcome.UNAVAILABLE, understood=understood,
                          deep_link=query.route(params),
                          note=notes.note("ask.not_recorded", subject=query.id))

        # 6. A value the site cannot resolve must never reach a query.
        #
        #    This is the most dangerous step in `ask`, because the failure is
        #    silent and confident. `count()` answers a place it does not know
        #    by falling back to a default one: asked for "the population of
        #    people" it returned "Cafeteria, 372". Ask would then have shown a
        #    real figure, from a real query, about somewhere nobody asked
        #    about — the exact shape of untruth the constitution forbids, with
        #    every honesty label intact.
        bad_param, bad_value = self._ask_unresolvable(query, params)
        if bad_param == "person":
            # A name nobody knows is not an absence. An empty register row for
            # somebody never enrolled reads as "they did not come".
            return answer(S.AskOutcome.UNSUPPORTED, understood=understood,
                          note=notes.note("ask.unknown_person", name=bad_value))
        if bad_param:
            return answer(S.AskOutcome.NEEDS_DETAIL, understood=understood,
                          note=notes.note("ask.needs_detail",
                                          parameter=bad_param))

        # 7. Run the one trusted query. A subsystem that is off answers for
        #    itself — Ask forwards its reason rather than paraphrasing it.
        try:
            result = query.run(self, params)
        except SubsystemUnavailable as exc:
            return answer(S.AskOutcome.UNAVAILABLE, understood=understood,
                          deep_link=query.route(params),
                          note=notes.note("ask.cloud_unavailable",
                                          reason=str(exc)))
        except (ValueError, TypeError, KeyError) as exc:
            # The model handed over a value the query cannot use — "days":
            # "next week", a gate that is not a number. That is a routing
            # failure, not a server fault, and it must not become a 500 on an
            # endpoint whose contract says it always answers.
            log.warning("ask: %s rejected its parameters %s (%s)",
                        query.id, params, exc)
            return answer(S.AskOutcome.NEEDS_DETAIL, understood=understood,
                          note=notes.note("ask.needs_detail",
                                          parameter=_bad_parameter(query, params)))

        return answer(S.AskOutcome.ANSWERED, understood=understood,
                      headline=result.headline, rows=result.rows,
                      deep_link=query.route(params),
                      spans=self._ask_spans(query.id, params),
                      facts=result.facts, summary=result.summary,
                      anything=result.anything, chart=result.chart,
                      live=query.live)

    def _ask_reply(self, write, result: S.AskAnswer, question: str,
                   masked: str, turns: list[tuple[str, str | None]],
                   dictionary, asked_used: dict[str, str], *,
                   kind: str | None = None, extra: list[str] | None = None,
                   summary: str | None = None, anything: bool | None = None,
                   ) -> tuple:
        """The model's reply to `result`, checked, or None and why not.

        The writer is handed the masked question, the masked conversation and
        the result as masked facts - text only, never the store. Its reply
        may state only what those contain (`vg.ask.truth`).
        """
        from vg.ask.local import language_of
        from vg.ask.writer import facts_for, language_line, reply_for

        understood = result.understood
        facts, used = facts_for(
            result.outcome.value,
            understood.query if understood else None,
            dict(understood.params) if understood else {},
            result.headline, result.rows, result.note, dictionary,
            self._ask_today(), kind=kind, extra=extra or [], summary=summary)
        language_text = question
        if turns and len(question.split()) <= 3:
            language_text = f"{turns[-1][0]} {question}"
        # The writer sees what the person asked before, NOT Ask's earlier
        # replies word for word: shown those, the small model copied them -
        # four replies running opened "I'm doing well, thanks for asking"
        # (Mohamed, 22 Nov 2026). Only Ask's last closing question is kept,
        # so "yes" can be read as yes to that.
        # The conversation goes with it (Mohamed: "chat should have context
        # to understand conversation, not question by question") - their
        # messages, and of Ask's own replies only the closing question.
        # Shown without a label it answered old questions again ("hi" ->
        # "My name is Ask"), so it is marked as already answered and the
        # new message comes last. Repeats are still cut by `_prune`.
        earlier_lines = [f"They: {asked}" + (
            f"\nYou asked them: {q}" if (q := next(
                (s for s in reversed(_sentences_of(said)) if s.endswith(("?", "؟"))),
                None)) else "") for asked, said in turns[-6:]]
        context = ("The conversation so far, oldest first. ALREADY ANSWERED: use "
                   "it only to understand the new message (what 'he', 'that', "
                   "'yes' or 'and yesterday?' refer to). Do not answer these "
                   "again.\n" + "\n".join(earlier_lines) + "\n") if earlier_lines else ""
        last_offer = next((s for s in reversed(_sentences_of(turns[-1][1]))
                           if s.endswith(("?", "؟"))), None) if turns else None
        language = language_of(language_text)
        user_text = (f"{language_line(language)}\n"
                     + context
                     + (f"Your last question to them was: {last_offer}\n"
                        if last_offer else "")
                     + "Reply to the NEW message only, in new words.\n"
                     + f"New message: {masked}\nFacts:\n{facts}")
        allowed = "\n".join([facts, masked,
                             *(t for turn in turns for t in turn if t)])
        # Placeholders from the question and the conversation go back too.
        used = {**asked_used, **used}
        return reply_for(write, user_text=user_text, allowed=allowed,
                         used=used, site_names=self._ask_site_names(),
                         language=language,
                         earlier=[said for _, said in turns if said],
                         small_talk=result.outcome is S.AskOutcome.CHAT,
                         answered=result.outcome is S.AskOutcome.ANSWERED,
                         anything=anything,
                         # Small talk and refusals ran nothing either, but
                         # "nobody" is ordinary there ("nobody can predict
                         # the weather"). Guarded where a lookup was meant.
                         looked_up=(result.outcome is S.AskOutcome.ANSWERED
                                    or understood is None))

    def _ask_site_names(self) -> list[str]:
        """Every place, group, zone, station and camera name, for the truth
        check: a reply naming one the result did not is dropped."""
        names: list[str] = [*self._ask_places(), *self._ask_groups()]
        for read in (lambda: [z.name for z in self.zones()],
                     lambda: [s.name for s in self.stations()],
                     lambda: [c.name for c in self.sources()]):
            try:
                names.extend(n for n in read() if n)
            except Exception:                       # noqa: BLE001 - a list, not a fault
                continue
        return names

    # -- the small things `ask` needs from the store it is running on -------

    def ask_refresh(self, req: S.AskRefreshRequest, role: str = "admin") -> S.AskRefresh:
        """One live answer's figures, read again (spec 031 part 2).

        No model, no new question, no audit row: it is the same read the
        matching page polls every few seconds. The same two gates as `ask`
        hold - the path rule for the role, and the licence - and only a
        lookup marked `live` may be re-read, so this can never become a way
        to run person_path (which audits every read) on a timer.

        Raises `PermissionError` (403) or `ValueError` (400); a subsystem
        that is down raises `SubsystemUnavailable` (503) as everywhere else.
        """
        from datetime import datetime, timezone

        from vg.ask import blocks as B
        from vg.ask import find

        query = find(req.query)
        if query is None or not query.live:
            raise ValueError(f"{req.query!r} is not a live Ask lookup")
        if role != "admin" and requires_admin("GET", query.reads):
            raise PermissionError("only an administrator can read this")
        if query.feature is not None and not self._feature_included(query.feature):
            raise PermissionError(f"{query.feature} is not in this site's plan")
        result = query.run(self, dict(req.params))
        try:
            offset = self.site().tz_offset_minutes
        except Exception:                           # noqa: BLE001 - a clock, not a fault
            offset = 0
        return S.AskRefresh(
            headline=result.headline, rows=result.rows,
            blocks=B.rebuild(req.kinds, query.id, result),
            at=S.Instant(utc=datetime.now(timezone.utc), tz_offset_minutes=offset))

    def _ask_spans(self, query_id: str, params: dict[str, str]) -> list[S.AskSpan]:
        """The asked time range as long clips. None in demo mode: there is no
        recorded video behind invented rows, and offering it would be a lie."""
        return []

    def seen_at(self, place: str, day: str) -> list[S.AskRow]:
        """People recognised at `place` on `day` — in demo mode, the demo
        register's own arrivals at that place, so the two never disagree.
        Like every number in this store, they are invented and labelled so."""
        wanted = (place or "").strip().casefold()
        return [
            S.AskRow(label=r.person.name or "", at=r.seen_at, camera=r.location,
                     confidence=r.person.confidence)
            for r in self.attendance("group", "", day).records
            if r.seen_at is not None and (r.location or "").casefold() == wanted
        ]

    NO_RECORDED_VIDEO = ("Demo mode has no recorded video: there is no "
                         "recorder behind invented answers.")

    def ask_clip(self, req: S.AskClipRequest, actor: str) -> S.LegJob:
        raise SubsystemUnavailable(self.NO_RECORDED_VIDEO)

    def ask_clip_job(self, job_id: str) -> S.LegJob:
        raise SubsystemUnavailable(self.NO_RECORDED_VIDEO)

    def ask_clip_chunk(self, job_id: str, index: int):
        raise SubsystemUnavailable(self.NO_RECORDED_VIDEO)

    def _ask_names(self) -> list[str]:
        """Every enrolled name, for masking. Read fresh on every question."""
        try:
            return [p.name for p in self.people() if p.name]
        except SubsystemUnavailable:
            # The directory being down must not stop Ask masking what it can,
            # and must certainly not send an unmasked question instead.
            return []

    def _ask_plates(self) -> list[str]:
        try:
            return [v.plate_display for v in self.vehicle_register("", "")]
        except SubsystemUnavailable:
            return []

    def _ask_places(self) -> list[str]:
        """The site's areas. Not personal data — a room in a building."""
        try:
            return [str(a) for a in self.areas()]
        except SubsystemUnavailable:
            return []

    def _ask_groups(self) -> list[str]:
        """The site's groups. Not personal data — a class, not a child."""
        try:
            return [g.name for g in self.groups()]
        except SubsystemUnavailable:
            return []

    def _ask_today(self) -> str:
        """The site's today. Overridden on LiveStore, which holds the clock."""
        return str(TODAY)

    def ask_usage(self) -> S.AskUsage:
        """The site's Ask plan and the tokens it has used today.

        The day is the site's own, so the allowance comes back at the site's
        midnight, not the server's.
        """
        cfg = self._ask_config()
        ledger = self._ask_ledger()
        used = ledger.used(self._ask_today())
        memory = not ledger.persistent
        if cfg.plan == "limited":
            return S.AskUsage(plan="limited", allowance=cfg.daily_tokens,
                              used=used, counted_in_memory=memory)
        return S.AskUsage(plan="unlimited", used=used, counted_in_memory=memory)

    def _ask_config(self):
        """Ask's settings. LiveStore reads its own config; this reads the file
        and falls back to the defaults (unlimited) when there is none."""
        from vg import config as vgconfig

        try:
            return vgconfig.load().ask
        except Exception:                          # noqa: BLE001
            return vgconfig.AskConfig()

    # -- past chats (spec 031 part 3) ----------------------------------------
    #
    # `account` is always the signed-in user's id, passed by the route from the
    # session: a chat id alone never reaches another account's chat.

    def _ask_chats(self):
        chats = getattr(self, "ask_chat_store", None)
        if chats is None:
            from vg.ask.chats import AskChats

            chats = AskChats()
            self.ask_chat_store = chats
        return chats

    def ask_chats(self, account: str) -> list[S.AskChatSummary]:
        return [S.AskChatSummary(**r) for r in self._ask_chats().list(account)]

    def ask_chat(self, account: str, chat_id: str) -> S.AskChat | None:
        row = self._ask_chats().get(account, chat_id)
        return S.AskChat(**row) if row else None

    def save_ask_chat(self, account: str, chat_id: str,
                      body: S.AskChatSave) -> S.AskChatSummary:
        return S.AskChatSummary(**self._ask_chats().save(account, chat_id, body.messages))

    def delete_ask_chat(self, account: str, chat_id: str) -> bool:
        return self._ask_chats().delete(account, chat_id)

    def _ask_ledger(self):
        """Today's token count. In memory unless the app attached one backed
        by the database (`ask_ledger`)."""
        ledger = getattr(self, "ask_ledger", None)
        if ledger is None:
            from vg.ask.usage import AskUsageLedger

            ledger = AskUsageLedger()
            self.ask_ledger = ledger
        return ledger

    def _ask_parser(self):
        """Whatever can read a question today, or something that says it cannot.

        Built per question rather than cached, because the honest answer
        changes when the key or the config does and a cached parser would go
        on claiming to work after somebody switched Ask off.
        """
        from vg.ask import build_parser

        # The site's own vocabulary goes with the menu: a model cannot choose
        # a place it does not know exists. Places and groups only — never a
        # person, which is what the placeholders are for.
        return build_parser({"areas": self._ask_places(),
                             "groups": self._ask_groups()})

    def _ask_unresolvable(self, query,
                          params: dict[str, str]) -> tuple[str | None, str]:
        """The first parameter naming something the site does not have.

        Returns `(parameter, value)`, or `(None, "")` when everything resolves.

        Only parameters that name a **thing the site knows** are checked — a
        person, a place, a group. A date or a plate is not on this list: a
        plate the register has never seen is a real and useful answer ("that
        car is not registered"), and refusing to look it up would be worse
        than looking.
        """
        def known(values) -> set[str]:
            return {str(v).casefold() for v in values}

        checks: list[tuple[str, str, set[str]]] = []

        person = params.get("person") or (
            params.get("subject") if params.get("mode") == "person" else "")
        if person:
            checks.append(("person", person, known(self._ask_names())))

        # "All" is every area added up (spec 031: "how many are on site?"),
        # which both stores' `count` understand; it is not an area's name.
        if params.get("place") and params["place"].casefold() != "all":
            checks.append(("place", params["place"], known(self.areas())))

        group = params.get("group") or (
            params.get("subject") if params.get("mode") == "group" else "")
        if group:
            checks.append(("group", group, known(g.name for g in self.groups())))

        for name, value, allowed in checks:
            # An empty allow-list means the subsystem behind it is not running.
            # Refusing every value then would turn "recognition is off" into
            # "I have never heard of her", which is a different and wrong
            # answer. Let the query itself report its own unavailability.
            if allowed and value.casefold() not in allowed:
                return name, value
        return None, ""


#: A question that asks for a chart in so many words. Then the chart is shown
#: whenever there is data for one, whatever the model picked (live, 23 Nov
#: 2026: "...show a chart" got a table).
_WANTS_CHART = re.compile(
    r"\b(?:chart|graph|plot|bar ?chart|visuali[sz]e|sha?rt|grafe?)\b"
    r"|رسم(?:ه| بياني)?|شارت|جراف|منحنى",
    re.IGNORECASE)


def _ask_blocks(result: S.AskAnswer, pieces, reply: str, chart=None,
                live: bool = False, question: str = "") -> list[S.AskBlock]:
    """The pieces the model asked for, filled by code (spec 031, part 2).

    A table only when the lookup has rows for one; a chart only when the
    lookup has figures for one; choice buttons only under a reply that asks
    something; next questions always allowed. A live lookup adds a `live`
    piece on its own - it is a property of the figures, not a choice. Anything
    else the model wrote on its SHOW line is ignored.
    """
    from vg.ask import blocks as B

    out: list[S.AskBlock] = []
    query = result.understood.query if result.understood else None
    if ("chart" in pieces.show or _WANTS_CHART.search(question or "")) and B.can_chart(chart):
        out.append(B.chart(chart))
    if "table" in pieces.show and B.can_table(query, result.rows):
        out.append(B.table(query, result.rows))
    if live and query and result.outcome is S.AskOutcome.ANSWERED:
        out.append(B.live(query, result.understood.params))
    if pieces.choices and reply.rstrip().endswith(("?", "؟")):
        if (block := B.options("choices", pieces.choices)) is not None:
            out.append(block)
    if (block := B.options("suggestions", pieces.next)) is not None:
        out.append(block)
    return out


def _sentences_of(text: str | None) -> list[str]:
    from vg.ask.writer import _sentences

    return _sentences(text or "")


def _closing_question(text: str | None, used: dict[str, str]) -> str | None:
    """The model's closing question with real names put back, or None.

    Dropped rather than shown when a placeholder is left over after the names
    go back in: "PERSON_3" on a guard's screen is a model that invented
    somebody, and a sentence about nobody is worse than no sentence.
    """
    import re

    from vg.ask import unmask

    if not text or not text.strip():
        return None
    real = unmask({"say": text.strip()}, used)["say"]
    if re.search(r"PERSON_|PLATE_", real):
        return None
    return real[:300]


def _bad_parameter(query, params: dict[str, str]) -> str:
    """Which parameter a query most likely choked on.

    A best guess for one word on screen, not a diagnosis: the operator is
    being asked to say the thing again more clearly, and naming the wrong
    field is a small cost against saying nothing at all.
    """
    for spec in query.params:
        value = params.get(spec.name, "")
        if spec.name in {"days", "gate"} and value and not value.isdigit():
            return spec.name
    return query.required[0] if query.required else (
        query.params[0].name if query.params else "detail")
