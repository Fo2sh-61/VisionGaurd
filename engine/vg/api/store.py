"""The data source behind the API.

`Store` is the seam inside the seam: routes only ever call this protocol.
`LiveStore` (api/live.py) is the one real implementation. `StoreBase` here holds
the little they share (audit, the capability catalogue, Ask). The fixture double
The fixture double is test data and lives under `engine/tests`; no
fixture is served by VG.
"""

from __future__ import annotations

import logging
import re
from datetime import date, datetime, timezone
from typing import Protocol

from vg.api import schemas as S
from vg.auth.deps import requires_admin

log = logging.getLogger(__name__)

# Cairo. The default site offset; the fixture double is written in this too.
TZ_OFFSET_MINUTES = 180
# Today, read once at import. Ask uses it for date words when a store has no
# clock of its own (`LiveStore` overrides `_ask_today` with the site's clock).
TODAY = date.today()


def now() -> S.Instant:
    return S.Instant(
        utc=datetime.now(timezone.utc), tz_offset_minutes=TZ_OFFSET_MINUTES
    )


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
    def parents(self) -> S.ParentList: ...
    def update_parent(self, person_id: str, change: S.ParentPatch,
                      actor: str) -> S.Parent | None: ...
    def set_parent_number(self, person_id: str, body: S.ParentNumber,
                          actor: str) -> S.Parent | None: ...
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
    def pause_recording(self, camera_id: str, actor: str, paused: bool) -> S.RecordingResult: ...
    def recordings(self) -> S.RecordingList: ...
    def recording_file(self, name: str): ...
    def edit_recording(self, name: str, edit: S.RecordingEdit, actor: str) -> S.SavedRecording: ...
    def delete_recording(self, name: str, actor: str) -> None: ...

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
    def account_notifications(self, user) -> S.AccountNotifications: ...
    def set_account_notification(self, user, kind: str, muted: bool) -> None: ...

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
                   recipient: str | None = None,
                   channel: str | None = None) -> S.DeliveryLog: ...
    def delete_deliveries(self, ids: list[str], actor: str) -> S.DeliveriesDeleted: ...
    def clear_deliveries(self, actor: str) -> S.DeliveriesDeleted: ...
    def restore_deliveries(self, ids: list[str], actor: str) -> S.DeliveriesRestored: ...

    def audit(self, limit: int) -> list[S.AuditEntry]: ...
    def log_access(self, actor: str, action: str, subject: str | None,
                   detail: str) -> S.AuditEntry: ...
    def capabilities(self) -> list[S.Capability]: ...

    # -- ask (P12) --
    #
    # Implemented once, on StoreBase, and inherited by LiveStore. It holds no
    # data of its own: it calls `self.attendance(...)` and the rest, which
    # resolve to whichever store is mounted. See `StoreBase.ask`.
    def ask(self, question: str, actor: str,
            parser: object | None = None, role: str = "admin",
            history: list[S.AskTurn] | None = None) -> S.AskAnswer: ...
    def ask_usage(self) -> S.AskUsage: ...


# ===========================================================================
# StoreBase
# ===========================================================================

class StoreBase:
    """What every store shares, and no fixtures.

    The audit list, the developer-settings reader, the capability catalogue,
    and Ask (which holds no data: it calls whichever store it is mounted on).
    `LiveStore` is built on this. The fixture double lives in the tests.
    """

    def __init__(self) -> None:
        self._audit: list[S.AuditEntry] = []

    #: The audit trail's database, attached by the lifespan; None keeps the
    #: trail in memory only, and `audit_error` says why (rule 8).
    audit_store = None
    audit_error: str | None = None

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

    def note_enrolment(self, actor: str, name: str, group: str | None,
                       photos: int) -> None:
        self._log(actor, "person.enrol", name,
                  f"{photos} photos" + (f", group {group}" if group else ""))

    def audit(self, limit: int) -> list[S.AuditEntry]:
        if self.audit_store is not None:
            try:
                return [S.AuditEntry(
                    id=f"a{r['id']}",
                    at=S.Instant(utc=datetime.fromisoformat(r["at"]),
                                 tz_offset_minutes=r["tz_offset"]),
                    actor=r["actor"], action=r["action"], subject=r["subject"],
                    detail=r["detail"])
                    for r in self.audit_store.latest(limit)]
            except Exception as exc:                   # noqa: BLE001
                self._audit_failed(exc)
        return list(reversed(self._audit))[:limit]

    def _audit_failed(self, exc: Exception) -> None:
        """The audit database stopped answering: say so, keep the trail in
        memory from here on. Never a 5xx; the capability turns unavailable."""
        log.exception("audit trail: the database failed, keeping it in memory")
        self.audit_error = f"{type(exc).__name__}: {exc}"
        self.audit_store = None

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
        when = now()
        entry_id = f"a{len(self._audit) + 1}"
        if self.audit_store is not None:
            # Written before the thing it records, and to disk: this is what
            # lets the trail survive a restart.
            try:
                entry_id = f"a{self.audit_store.append(when.utc, when.tz_offset_minutes, actor, action, subject, detail)}"
            except Exception as exc:                   # noqa: BLE001
                self._audit_failed(exc)
        entry = S.AuditEntry(id=entry_id, at=when, actor=actor,
                             action=action, subject=subject, detail=detail)
        self._audit.append(entry)
        return entry

    # -----------------------------------------------------------------------
    # Ask — the natural-language query console (P12)
    #
    # Implemented HERE, on StoreBase, and deliberately not overridden on
    # LiveStore. It looks like shared code serving a production path, and that
    # is the point: `ask` holds no data. It
    # masks, parses, then calls `self.attendance(...)` / `self.breaches(...)` /
    # whichever the menu names, and Python resolves `self` to whichever store
    # is mounted. One orchestration answers from live data (and, in tests, from
    # the fixture double), and the result carries whatever honesty labelling
    # that store already attaches.
    #
    # Writing it twice would be two orchestrations to keep in step.
    # `test_ask.py` asserts `LiveStore.ask is StoreBase.ask`, so the day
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
        """The asked time range as long clips. None here: a store with no
        recorded video offers none. `LiveStore` overrides this."""
        return []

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
