"""The API server.

Every endpoint maps one-to-one onto a function in web/src/services/api.ts.
No endpoint returns a shape the UI has to reassemble from several calls.

Run it:
    python -m uvicorn vg.api.app:app --reload --port 8000     (from engine/)
    python engine/tools/serve.py                              (from the repo root)

Then http://127.0.0.1:8000/docs for the generated OpenAPI page — that page IS
the frozen contract, and it is what the front end is written against.
"""

from __future__ import annotations

import json
import logging
import os
import threading
import time
from pathlib import Path
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta, timezone
from typing import Annotated, Literal, NoReturn
from urllib.parse import quote

from fastapi import Depends, FastAPI, File, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from starlette.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse

from vg import config as vgconfig
from vg.areas import AreaError
from vg.auth import deps as auth_deps
from vg.auth import dev_signin  # DEV-SIGNIN: temporary, development only
from vg.api import remote  # spec 020: is_remote()
from vg.api import developer as developer_api  # spec 032: developer commands
from vg.remote import box_account  # spec 049: website accounts, used at the box
from vg.remote import box_mail  # spec 046: password emails through the website
from vg.remote import box_signin  # spec 047: Google / GitHub from the sign-in page
from vg.remote import channel as remote_channel  # spec 020: the site key
from vg.remote import report as website_report  # spec 033: the website link
from vg.remote import ticket as website_ticket
from vg.remote import jwt_check as website_jwt  # spec 035: Supabase access tokens
from vg.auth import hidden as hidden_sessions  # spec 035: the owner's rowless sessions
from vg.api import schemas as S
from vg.clock import clock_for
from vg.identity.gallery import STAFF_ONLY
from vg.settings_store import clip_days
from vg.api.store import (
    TZ_OFFSET_MINUTES,
    AlreadyBusy,
    IncidentRefused,
    NotAffordable,
    NothingThere,
    PickupRefused,
    RoomRefused,
    Store,
    SubsystemUnavailable,
    TodayOnly,
)
from vg.identity.links import LinkError
from vg.auth.passwords import WeakPassword, hash_password
from vg.auth.store import (RECOVERY_GAP_S, RECOVERY_MINUTES, REMEMBER_HOURS, EmailTaken,
                           LastAdmin, SetupDone, WrongPassword, email_key)

log = logging.getLogger(__name__)

# Windows for the three history endpoints, mapped to days. The UI sends its
# own label strings; translating them here keeps that vocabulary out of the store.
#: A window token to a rolling number of days.
#:
#: Tokens, not the words on the button. Until 28 Aug 2026 these keys were the
#: English labels themselves - `?window=Last 30 days` - which meant the console
#: could not reword a button without breaking the API, and an Arabic console
#: would have had to send English behind the user's back. The wording now lives
#: in `web/src/i18n/`, where changing it costs nothing.
WINDOW_DAYS = {
    "today": 1,
    "last7": 7,
    "last30": 30,
    "last90": 90,
    "schoolYear": 365,
}

WindowToken = Literal["today", "last7", "last30", "last90", "schoolYear"]

#: The knife page's periods. Seven, not the five in `WINDOW_DAYS`, and three
#: of them are not "N days ago" at all: Today and Yesterday are calendar days
#: at the site, and All has no bound. Kept separate from `WINDOW_DAYS` rather
#: than widening it, because every other page's window genuinely is a rolling
#: number of days and would have to grow a clock to use this.
WEAPON_WINDOWS: tuple[str, ...] = (
    "today",
    "yesterday",
    "last7",
    "last30",
    "last90",
    "schoolYear",
    "all",
)

WeaponWindowToken = Literal[
    "today", "yesterday", "last7", "last30", "last90", "schoolYear", "all",
]


def weapon_window(label: str, clock, term_from: str | None) -> tuple:
    """A period label to `(since, until)`. Either bound may be None.

    Today and Yesterday are the **site's** calendar days, not the server's: a
    school in Cairo at 00:30 local is still on the previous UTC day, and a
    server-midnight boundary would file last night's entries under this
    morning.

    `term_from` is a string out of `hours.term_from` — possibly empty, and
    possibly not a date anybody typed correctly. An unusable one falls back to
    a rolling year rather than to the epoch: a label reading "this school year"
    must not quietly become "everything ever".
    """
    if label not in WEAPON_WINDOWS:
        raise HTTPException(
            status_code=422,
            detail=f"unknown window {label!r}; expected one of {list(WEAPON_WINDOWS)}",
        )

    now = datetime.now(timezone.utc)
    if label == "all":
        return None, None

    midnight = _local_midnight(now, clock)
    if label == "today":
        return midnight, None
    if label == "yesterday":
        # The day containing the last minute before today, not a rigid 24
        # hours back: on a changeover day the previous local day is 23 or 25
        # hours long, and subtracting a fixed day would start Yesterday at
        # 23:00 or 01:00. `y_until == since` either way, so no entry can fall
        # in both periods or in neither.
        return _local_midnight(midnight - timedelta(minutes=1), clock), midnight
    if label == "schoolYear":
        start = _term_start(term_from, clock)
        return (start if start is not None else now - timedelta(days=365)), None

    days = {"last7": 7, "last30": 30, "last90": 90}[label]
    return now - timedelta(days=days), None


def _local_midnight(when: datetime, clock) -> datetime:
    """The start of the site's day containing `when`, as an instant.

    Solved, not assumed. Turning a local wall-clock time back into an
    instant needs the offset **at that instant**, which on the two days a
    year the clocks change is not the offset now. Using today's offset put
    the start of Today an hour out on those days — and Yesterday's bounds
    moved with it, so an hour of entries appeared in both periods at once or
    in neither.

    One guess, then one correction. The guess uses the current offset; the
    correction re-asks the clock what the offset is at the guessed instant
    and tries again. A second iteration converges because offsets move by
    whole hours and a day is much longer than the jump.

    **Unless there is nothing to converge on.** Egypt moves its clocks at
    midnight, so on the spring change local midnight does not happen at all —
    the site goes from 23:59 to 01:00. Neither candidate instant is then
    self-consistent and the two swap places for ever. Returning the last one
    tried put the start of Today at 23:00 *the previous evening*, which is the
    double-count the paragraph above warns about, still there in the one case
    that matters most. When there is no midnight, the day starts at the
    transition, and the transition is found rather than guessed.
    """
    local = clock.local(when).replace(hour=0, minute=0, second=0, microsecond=0)
    naive_midnight = local.replace(tzinfo=timezone.utc)

    def instant(offset: int) -> datetime:
        return naive_midnight - timedelta(minutes=offset)

    # Every offset the site might be on around that boundary. The probes have
    # to straddle midnight: asking only about now finds only the offset we are
    # on, and in autumn the hour before the change is a different one — miss it
    # and the repeated hour is dropped from Today. Fourteen hours is past any
    # real offset, so no candidate is out of reach.
    probes = (when, naive_midnight - timedelta(hours=14),
              naive_midnight, naive_midnight + timedelta(hours=14))
    offsets = {clock.offset_minutes(p) for p in probes}
    for _ in range(2):
        offsets |= {clock.offset_minutes(instant(o)) for o in offsets}

    # An offset is the answer when the clock still reports it at the instant
    # it produces. Usually exactly one does.
    consistent = [instant(o) for o in offsets
                  if clock.offset_minutes(instant(o)) == o]
    if consistent:
        # Autumn repeats an hour, so midnight can happen twice. The day starts
        # the first time.
        return min(consistent)

    # None consistent: local midnight was skipped, so the day starts at the
    # transition. It lies between the earliest and latest candidate — halve
    # that span until it is a minute wide, the site's own clock deciding
    # every step.
    low, high = min(instant(o) for o in offsets), max(instant(o) for o in offsets)
    after = clock.offset_minutes(high)
    while high - low > timedelta(minutes=1):
        middle = low + (high - low) / 2
        if clock.offset_minutes(middle) == after:
            high = middle
        else:
            low = middle
    return high


def _term_start(term_from: str | None, clock) -> datetime | None:
    """`hours.term_from` as local midnight, or None if it is not a date."""
    if not term_from:
        return None
    try:
        day = date.fromisoformat(term_from.strip())
    except (TypeError, ValueError):
        log.warning("hours.term_from is not a date: %r", term_from)
        return None
    local = datetime(day.year, day.month, day.day, tzinfo=timezone.utc)
    return local - timedelta(minutes=clock.offset_minutes(local))


#: The store the routes read. Until the lifespan sets the real one this is a
#: bare `LiveStore`: nothing connected, so every page says "nothing yet" or
#: why it cannot. Never fixtures. Built on first use (see `get_store`).
_store: Store | None = None

# Set the instant shutdown begins, before anything else is torn down.
#
# An MJPEG stream is an HTTP connection that never completes by design, and
# uvicorn's graceful shutdown waits for open connections to finish. With a
# camera view open in a browser tab, the server waits for the browser and the
# browser waits for the server — forever. This event is how the stream
# generator learns to stop on its own. See `stream()` below.
SHUTTING_DOWN = threading.Event()

#: The picture widths a grid tile can be sent. A requested width rounds UP to
#: the next of these, so every tile of one size shares one encode per frame
#: and the per-size cache stays a handful of entries. 1280 is the full picture.
TILE_WIDTHS = (320, 480, 640, 960, 1280)

#: JPEG quality for a tile-sized picture: the quality the enlarged view's
#: stream already uses. A full-size snapshot keeps its 80.
TILE_QUALITY = 70


def _tile_width(requested: int) -> int:
    """The smallest allowed tile width that is at least `requested`."""
    return next((w for w in TILE_WIDTHS if w >= requested), TILE_WIDTHS[-1])


def _bare_store() -> Store:
    """A `LiveStore` with no cameras and no subsystems: empty and honest."""
    from vg.api.live import LiveStore
    from vg.ingest.registry import CameraRegistry

    return LiveStore(config=vgconfig.load(), registry=CameraRegistry([]))


def get_store() -> Store:
    global _store
    if _store is None:
        _store = _bare_store()
    return _store


def set_store(store: Store | None) -> None:
    """Put the engine's own store in place. `None` goes back to the bare one."""
    global _store
    _store = store


StoreDep = Annotated[Store, Depends(get_store)]


def window_days(label: str) -> int:
    if label not in WINDOW_DAYS:
        raise HTTPException(
            status_code=422,
            detail=f"unknown window {label!r}; expected one of {sorted(WINDOW_DAYS)}",
        )
    return WINDOW_DAYS[label]


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Open the cameras, serve, then shut them down cleanly.

    A box with nothing connected starts empty and says so on every page.
    """
    app.state.registry = None
    try:
        cfg = _with_saved_settings(vgconfig.load())
        app.state.config = cfg
        log.info("loaded config for %s (%d cameras)", cfg.site_name, len(cfg.cameras))
    except vgconfig.ConfigError as exc:
        # No config, no engine: nothing says what is connected, where the data
        # lives or who may sign in, and there are no fixtures to fall back on.
        # Stop with the reason; the launchers show start errors.
        log.error("config failed to load: %s", exc)
        raise RuntimeError(f"VisionGuard cannot start - the configuration is not valid: {exc}") from exc

    app.state.recogniser = None
    app.state.gallery = None

    # Auth comes up before anything else and independently of every feature.
    # A camera that will not open, a model that will not load, a database that
    # will not migrate - none of them may leave the engine serving requests to
    # people it cannot identify. If this fails, the middleware refuses every
    # request rather than guessing.
    app.state.users = None
    app.state.users_error = None
    try:

        from vg.auth.store import UserStore

        users_db = vgconfig.database_path(cfg)
        app.state.users = UserStore(users_db)
        if app.state.users.count() == 0:
            # Not a failure - a fresh install. But it is worth saying loudly,
            # because nobody can sign in and the console will look broken.
            log.warning(
                "no accounts exist yet - nobody can sign in. Open the "
                "console: its first-start page creates the first "
                "administrator (fallback: python engine/tools/create_user.py)"
            )
    except Exception as exc:
        log.exception("authentication failed to start")
        app.state.users_error = _reason(exc)
        _reraise_if_strict(exc, "authentication")

    app.state.cameras = None

    # Why a subsystem is not running, in the operator's words. Empty means it
    # is running. These are read by /system/health so a degraded engine says so
    # on the page built to answer that question, rather than only in a log file
    # nobody has open.
    app.state.recognition_error: str | None = None
    app.state.people_error: str | None = None
    app.state.enrolment_error: str | None = None
    app.state.enrolment = None
    app.state.tracking_error: str | None = None
    app.state.tracking = None
    app.state.counts_error: str | None = None
    app.state.counts = None
    app.state.counts_stop = None
    app.state.zones_error: str | None = None
    app.state.zones = None
    app.state.scenes = None
    app.state.areas = None
    app.state.stations_error: str | None = None
    app.state.stations = None
    app.state.stations_store = None
    app.state.rooms_error: str | None = None
    app.state.rooms = None
    app.state.rooms_store = None
    app.state.links = None
    app.state.links_error: str | None = None
    app.state.pickup_error: str | None = None
    app.state.pickup = None
    app.state.pickup_store = None
    app.state.pickup_stop = None
    app.state.outage_writer = None
    app.state.outage_error: str | None = None
    app.state.rollcall_store = None
    app.state.rollcall_error: str | None = None
    app.state.weapons_error: str | None = None
    app.state.weapons = None
    app.state.weapon_scenes = None
    app.state.lost_error: str | None = None
    app.state.lost = None
    app.state.vehicles_error: str | None = None
    app.state.vehicles = None
    app.state.vehicle_store = None
    app.state.alerts_error: str | None = None
    app.state.alerts_store = None
    app.state.alerts = None
    app.state.licence = None
    app.state.licence_stop = None
    app.state.developer = None
    app.state.developer_error = "the engine runs without its database"

    if cfg is not None:

        from vg.api.live import LiveStore
        from vg.ingest.registry import CameraRegistry
        from vg.ingest.store import CameraStore, merge_cameras

        database = vgconfig.database_path(cfg)

        # The roster is engine.yaml plus whatever the console has added since.
        # Stored cameras win a clash so an edit made in the UI is not silently
        # reverted by the config file on the next restart.
        cameras = CameraStore(database)
        # engine.yaml cameras removed in the console stay removed (the
        # database is the source of truth, the yaml only the seed). Applied
        # to the config itself, so nothing that reads the yaml list sees them.
        removed = cameras.removed_configured()
        if removed & {c.id for c in cfg.cameras}:
            import dataclasses as _dc
            cfg = _dc.replace(cfg, cameras=tuple(c for c in cfg.cameras if c.id not in removed))
            app.state.config = cfg
            log.info("left out %d camera(s) removed in the console: %s",
                     len(removed), ", ".join(sorted(removed)))
        roster = merge_cameras(cfg.cameras, cameras.all())
        # Free or Pro (spec 028). Always built: a box with no key, an unread
        # serial or a broken file is Free, and says why — never ungated.
        app.state.licence = _open_licence(cfg, database)
        # Developer commands (spec 032): their log, nonces and settings.
        try:
            from vg.developer.store import DeveloperStore

            app.state.developer = DeveloperStore(database)
            app.state.developer_error = None
            # Before any worker is trimmed to the plan, so the plan the
            # developer set is the one the first start already follows.
            app.state.licence.overrides = app.state.developer.all_settings
            # And before any worker is built: the person and plate thresholds
            # and the Ask settings the developer chose (spec 032, US7).
            cfg = _developer_tuned(cfg, app.state.developer)
            app.state.config = cfg
        except Exception as exc:  # noqa: BLE001 - the site must still start
            log.exception("developer access: its tables could not be opened")
            app.state.developer_error = f"its tables could not be opened ({exc})"
        log.info(
            "%d camera(s): %d from engine.yaml, %d added since",
            len(roster), len(cfg.cameras), len(cameras.all()),
        )
        # What each feature will actually watch, named at startup.
        #
        # `weapons`, `intrusion` and `lostitems` used to run on every enabled
        # camera regardless of the feature list. Now they follow it, which is
        # a real change in coverage on an upgraded site - so it is printed
        # rather than left to be discovered. Zero is a legitimate answer and
        # says so; it is never silence.
        for feature, chosen in (
            ("knife detection", _weapons_cameras(roster)),
            ("restricted areas", _zone_cameras(roster)),
            ("lost items", _lost_cameras(roster)),
        ):
            log.info("%s: %d camera(s)%s", feature, len(chosen),
                     f" - {', '.join(chosen)}" if chosen else " - none configured")

        registry = CameraRegistry(roster)
        registry.start()
        ready = registry.wait_for_first_frame(timeout=8.0)
        log.info("%d of %d camera(s) delivering frames", ready, len(registry.workers))
        app.state.registry = registry
        app.state.cameras = cameras

        # The face model and gallery come up first and are shared. Enrolment
        # must work on a machine with no camera and no attendance feature —
        # people are enrolled before cameras are configured, not after.
        (
            face_pipeline,
            face_gallery,
            app.state.enrolment,
            app.state.enrolment_error,
        ) = _start_enrolment(cfg)
        # Who belongs to whom (spec 038, slice 3): profiles and the links from
        # an authorised adult to the children they may collect. After the
        # gallery, because its tables point at the gallery's people.
        app.state.links, app.state.links_error = _start_links(cfg, face_gallery)

        # Two independent workers. Neither requires the other, so a camera set
        # to counting alone is fully served without loading a face model, and
        # an attendance camera never runs the person detector it does not use.
        people, app.state.people_error = _start_people(cfg, registry, roster)
        # The licence (spec 028), the moment each worker exists: a Free or
        # expired box must not run a Pro feature, or detection beyond its
        # camera places, for the seconds until the store applies it in full.
        _licence_trim(app.state.licence, roster, people, None)

        # Before tracking, because a follow records through it. It needs only
        # the frame bus and a folder, both of which exist by now, and it costs
        # nothing until somebody presses record — no model, no thread.
        from vg.ingest.recorder import Recorder

        app.state.recorder = Recorder(
            registry.bus, cfg.storage.clips_dir, clock=cfg.timezone)

        tracking, app.state.tracking_error = _start_tracking(
            cfg, registry, roster,
            getattr(people, "detector", None),
            recorder=app.state.recorder,
        )
        app.state.tracking = tracking
        _licence_trim(app.state.licence, roster, tracking, "track")
        (
            counts_store,
            app.state.counts_stop,
            app.state.counts_error,
        ) = _start_counts(cfg, registry, roster, people)
        app.state.counts = counts_store
        # Alert delivery (spec 013). Built BEFORE the knife, zone and gate
        # workers start, so each of their stores can be given its hook the
        # moment it exists - no scene can open unheard in between. The sender
        # thread itself starts after LiveStore, which names cameras for it;
        # until then events simply wait on its queue.
        (
            app.state.alerts_store,
            app.state.alerts,
            app.state.alerts_error,
        ) = _start_alerts(cfg, registry)
        site_settings, site_settings_error = _start_site_settings(cfg)
        app.state.site_settings = site_settings
        # Restricted zones. Shares the person detector; needs no other feature
        # switched on, and a camera nobody restricted costs it nothing.
        # The drawn areas come first: the worker is handed them, and a site's
        # old whole-camera zones are imported into them once, before anything
        # watches (spec 025).
        app.state.areas, areas_error = _start_areas(
            cfg, roster, cameras, app.state.alerts_store)
        (
            app.state.zones,
            app.state.scenes,
            app.state.zones_error,
        ) = _start_zones(
            cfg, registry, roster, getattr(people, "detector", None), cameras,
            app.state.areas,
        )
        _licence_trim(app.state.licence, roster, app.state.zones, "intrusion")
        if areas_error and not app.state.zones_error:
            # Rule 8: the page says so, not only the log.
            app.state.zones_error = areas_error
        # The breach message - spec 013. Attached the moment the store exists.
        if app.state.alerts is not None and app.state.scenes is not None:
            app.state.scenes.on_open = app.state.alerts.on_zone_open
        # Work stations (spec 025). After the zones, on the same person
        # detector, with the one face pipeline and gallery.
        (
            app.state.stations,
            app.state.stations_store,
            app.state.stations_error,
        ) = _start_stations(
            cfg, registry, roster, getattr(people, "detector", None),
            app.state.areas, (face_pipeline, face_gallery),
        )
        _licence_trim(app.state.licence, roster, app.state.stations, "stations")
        if (app.state.alerts is not None
                and app.state.stations_store is not None):
            app.state.stations_store.on_alert = app.state.alerts.on_station_absent
        # Rooms (spec 038). On the same person detector and the same face
        # pipeline; only staff are ever recognised there.
        (
            app.state.rooms,
            app.state.rooms_store,
            app.state.rooms_error,
        ) = _start_rooms(
            cfg, registry, roster, getattr(people, "detector", None),
            (face_pipeline, face_gallery),
        )
        _licence_trim(app.state.licence, roster, app.state.rooms, "rooms")
        # Pickup and arrival doors (spec 038, slice 3). Faces only: the same
        # face pipeline and gallery, no person detector, no other feature.
        (
            app.state.pickup,
            app.state.pickup_store,
            app.state.pickup_error,
            app.state.pickup_stop,
        ) = _start_pickup(
            cfg, registry, roster, (face_pipeline, face_gallery),
            app.state.links,
        )
        _licence_trim(app.state.licence, roster, app.state.pickup, "pickup")
        # Emergency roll calls (slice 4): every call, its list and its events.
        app.state.rollcall_store, app.state.rollcall_error = _start_rollcalls(cfg)
        # Knife detection. Shares the same person detector, needs no other
        # feature switched on, and every enabled camera is checked.
        (
            app.state.weapons,
            app.state.weapon_scenes,
            app.state.weapons_error,
        ) = _start_weapons(
            cfg, registry, roster, getattr(people, "detector", None),
        )
        _licence_trim(app.state.licence, roster, app.state.weapons, "weapons")
        # The knife message, marked "awaiting review" - spec 013. On the line
        # after the store exists, so no entry can open unheard.
        if app.state.alerts is not None and app.state.weapon_scenes is not None:
            app.state.weapon_scenes.on_open = app.state.alerts.on_weapon_open
        # Bag detection. The thread starts but sleeps: work happens only
        # for cameras somebody is actually looking at.
        app.state.lost, app.state.lost_error = _start_lost(cfg, registry, roster)
        _licence_trim(app.state.licence, roster, app.state.lost, "lostitems")
        # Vehicle gate. Its own two models, shared with nothing - a plate is
        # not a person, so there is no person pass to reuse. The register
        # comes up even when the cameras do not, because a school fills the
        # vehicle list before the gate is wired.
        vehicles_started = datetime.now(timezone.utc)
        (
            app.state.vehicles,
            app.state.vehicle_store,
            app.state.vehicles_error,
        ) = _start_vehicles(cfg, registry, roster)
        _licence_trim(app.state.licence, roster, app.state.vehicles, "vehicles")
        # Cars the last run recorded but never saw leave - it was stopped with
        # them in view - are closed now, alerts on or off, so none is left
        # waiting for a reader that has gone (spec 013).
        unfinished = (
            app.state.vehicle_store.close_unfinished(before=vehicles_started)
            if app.state.vehicle_store is not None else [])
        # The gate message - spec 013. Attached the moment the register exists;
        # sent once the reader is done with a pass. The last run's unfinished
        # ones are logged as not sent, never sent late.
        if app.state.alerts is not None and app.state.vehicle_store is not None:
            app.state.vehicle_store.on_pass = app.state.alerts.on_pass
            app.state.alerts.not_sent(unfinished, "engine_stopped")
        # Where somebody has been. Written by whichever recognition tier saw
        # them, read by the Track page as one indexed query — which is the
        # whole reason the past-path question is instant.
        from vg.events.anchors import AnchorStore

        anchors = AnchorStore(_database(cfg), cfg.timezone)
        app.state.anchors = anchors

        (
            gallery,
            sightings,
            recogniser,
            app.state.recognition_error,
        ) = _start_recognition(
            cfg, registry, roster, face=(face_pipeline, face_gallery),
            tracking=tracking, anchors=anchors,
            # The person pass the people worker already built. Sharing the
            # MODEL, not the worker: `people` being None (counting switched
            # off, or its model missing) simply means recognition looks at
            # whole frames, which is what it did before this change.
            detector=getattr(people, "detector", None),
        )
        _licence_trim(app.state.licence, roster, recogniser, None)

        # The second tier. Same class, same gallery, same pipeline — a lower
        # rate and an easier bar, on every camera the first one did not take.
        patrol, app.state.patrol_error = _start_patrol(
            cfg, registry, roster,
            identity_cameras=recogniser.cameras if recogniser else [],
            shared=(face_pipeline, gallery, sightings),
            anchors=anchors,
        )
        app.state.patrol = patrol
        _licence_trim(app.state.licence, roster, patrol, None)

        app.state.people = people
        app.state.gallery = gallery
        # Spec 032: the face match threshold the developer set, if any.
        face_match = ((app.state.developer.get("tuning") or {}).get("face")
                      if app.state.developer is not None else None)
        if gallery is not None and isinstance(face_match, (int, float)) and 0 < face_match < 1:
            gallery.threshold = float(face_match)
        app.state.recogniser = recogniser

        # The archive runner. Its threads exist from here, but they do nothing
        # at all until somebody asks to watch a stop — an idle engine spends
        # nothing on this.
        app.state.archive, app.state.archive_error = _start_archive(
            cfg, people, face=(face_pipeline, gallery),
            # The roster, not engine.yaml: a console-added door camera keeps
            # its identity bar when a sweep reads its recorded video.
            camera_of=lambda cid: next(
                (c for c in registry.configs() if c.id == cid), None))

        store = LiveStore(
            cfg, registry, gallery, sightings, recogniser, cameras, people,
            tracking=tracking,
            anchors=anchors,
            archive=app.state.archive,
            counts=counts_store,
            recorder=app.state.recorder,
            users=app.state.users,
            scenes=app.state.scenes,
            zones=app.state.zones,
            weapons=app.state.weapons,
            weapon_scenes=app.state.weapon_scenes,
            lost=app.state.lost,
            vehicles=app.state.vehicles,
            vehicle_store=app.state.vehicle_store,
            patrol=patrol,
            alerts_store=app.state.alerts_store,
            alerts=app.state.alerts,
            site_settings=site_settings,
            area_store=app.state.areas,
            stations=app.state.stations,
            station_store=app.state.stations_store,
            rooms=app.state.rooms,
            room_store=app.state.rooms_store,
            pickup=app.state.pickup,
            pickup_store=app.state.pickup_store,
            rollcall_store=app.state.rollcall_store,
            links=app.state.links,
            licence=app.state.licence,
        )
        if app.state.zones is not None:
            # The site's hours as Settings holds them, not engine.yaml's seed.
            app.state.zones.set_hours(store.hours)
        if app.state.stations is not None:
            app.state.stations.set_hours(store.hours)
        store.stations_error = app.state.stations_error
        store.rooms_error = app.state.rooms_error
        store.pickup_error = app.state.pickup_error
        store.links_error = app.state.links_error
        store.rollcall_error = app.state.rollcall_error
        if app.state.rollcall_store is not None:
            # A face mark or an unknown-face count from a door is a write by
            # no signed-in person: the audit entry comes first, ids only.
            app.state.rollcall_store.audit = store._log
        # Camera outages are written down for Incidents (slice 4). Its own
        # thread, never the alert sender's: sending can be off (rule 9). It
        # takes the engine start Home uses, so a camera dark since boot has
        # the same id in Home and in Incidents.
        (
            app.state.outage_writer, app.state.outage_error,
        ) = _start_outages(
            cfg, registry, app.state.alerts_store, store._started_at)
        store.outage_writer = app.state.outage_writer
        store.outage_error = app.state.outage_error
        if app.state.pickup is not None:
            # The windows are Settings', read per check through the store.
            app.state.pickup.window_of = store.pickup_window
            if app.state.rollcall_store is not None:
                # The door cameras read faces for a running roll call, outside
                # their windows too. In-memory flag: nothing per frame is read
                # from disk, and with no call running no exit door does any work.
                app.state.pickup.rollcall_on = app.state.rollcall_store.is_running
                app.state.pickup.on_exit_seen = app.state.rollcall_store.mark_face_current
                app.state.pickup.on_unknown_seen = app.state.rollcall_store.count_unknown_current
        if app.state.rooms is not None:
            app.state.rooms.set_hours(store.hours)
            app.state.rooms.teacher_said = store._teacher_number
            store._push_rooms()
        if app.state.rooms_store is not None and app.state.alerts is not None:
            app.state.rooms_store.on_alert = _room_alert_hook(
                app.state.rooms_store, app.state.alerts, store)
        if app.state.pickup_store is not None and app.state.alerts is not None:
            app.state.pickup_store.on_alert = _pickup_alert_hook(
                app.state.alerts)
        store.site_settings_error = site_settings_error
        # The audit trail, in the database so a restart keeps it. Entries made
        # before this point (none by design) stay in memory only. If the file
        # will not open the trail is in memory and the capability says why.
        try:
            from vg.audit_store import AuditStore

            app.state.audit_store = AuditStore(_database(cfg))
            store.audit_store = app.state.audit_store
        except Exception as exc:                       # noqa: BLE001
            log.exception("audit trail failed to open; keeping it in memory")
            store.audit_error = _reason(exc)
        # Ask's daily token count, in the database so a restart does not hand
        # the day's allowance back. In memory if the file will not open:
        # answering matters more than the meter surviving a restart.
        try:
            from vg.ask.usage import AskUsageLedger

            store.ask_ledger = AskUsageLedger(_database(cfg))
            app.state.ask_ledger = store.ask_ledger
        except Exception:                              # noqa: BLE001
            log.exception("ask usage ledger failed to open; counting in memory")
        # Past Ask chats, per account, on the box (spec 031 part 3). In memory
        # if the file will not open: they then last until the engine restarts.
        try:
            from vg.ask.chats import AskChats

            store.ask_chat_store = AskChats(_database(cfg))
            app.state.ask_chat_store = store.ask_chat_store
        except Exception:                              # noqa: BLE001
            log.exception("ask chats failed to open; keeping them in memory")
        store.recognition_error = app.state.recognition_error
        store.people_error = app.state.people_error
        store.zones_error = app.state.zones_error
        store.weapons_error = app.state.weapons_error
        store.lost_error = app.state.lost_error
        store.vehicles_error = app.state.vehicles_error
        store.alerts_error = app.state.alerts_error
        if app.state.alerts is not None:
            # The roster's names - the ones every page shows, runtime cameras
            # included - so a message names a camera the way the console does.
            # And the noon report's counts, from the same register the
            # Attendance page reads.
            users_store = app.state.users

            def user_active(user_id: str) -> bool:
                # A disabled account's phones are not sent to.
                return users_store is not None and any(
                    u.id == user_id and not u.disabled for u in users_store.users())

            app.state.alerts.bind(camera_name=store._roster_name,
                                  attendance_counts=store._attendance_counts,
                                  hours=store.hours,
                                  zone_channels=store.zone_channels,
                                  delivery=store.delivery_settings,
                                  report_times=store.report_times,
                                  push={"allowed_hosts": cfg.push.allowed_hosts,
                                        "user_active": user_active})
            try:
                app.state.alerts.start()
            except Exception as exc:
                # Rule 8: said on System Health and Settings, not only here.
                log.exception("alert sender failed to start")
                store.alerts_error = f"the alert sender failed to start: {exc}"
                app.state.alerts = store.alerts = None
        set_store(store)
        # Spec 033: report to the website once a link code is saved. Needs
        # nothing else switched on (rule 9); a failure here is shown by the
        # Website link row, not only logged (rule 8).
        try:
            app.state.website = website_report.WebsiteLink(
                store.site_settings,
                lambda: website_report.build_report(store, cfg),
                cfg.website.report_every_s)
            app.state.website.start()
        except Exception:                              # noqa: BLE001
            log.exception("website link failed to start")
            app.state.website = None
        # Spec 032: what the developer console applied to this box reaches the
        # licence (plan, camera limit, feature switches), Ask and the alerts.
        developer = app.state.developer
        if developer is not None:
            store.developer = developer
            if app.state.users is not None:
                app.state.users.default_language = (
                    lambda: developer.get("default_language", "en"))
            if app.state.alerts is not None:
                app.state.alerts.switched_off = (
                    lambda: (developer.get("feature_modes") or {}).get("alerts") == "off")
        # Every worker was built from the whole roster, so a later Pro key can
        # start it; the licence now takes away what it does not allow, before
        # the first request is served.
        store.reconcile_all()
        app.state.licence_stop = _start_licence_clock(store)

        # Ask's local model, loaded now so the first question does not wait
        # for it. Returns at once; the load runs on its own thread, and a
        # failure is shown on System Health by `_ask_state` (rule 8).
        if cfg.ask.enabled and cfg.ask.provider == "local":
            try:
                from vg.ask.local import hold_until_cameras_settle, model_for

                # The feature workers are loading their own models onto the
                # graphics card right now; started alongside them, llama.cpp
                # stalled and never loaded (23 Nov 2026). It starts after.
                hold_until_cameras_settle()
                model_for(cfg.ask.local)
            except Exception:
                log.exception("ask: the local model failed to start")

        # The banner. A console showing invented attendance next to real camera
        # feeds is worse than one that shows nothing, because there is no way to
        # tell from the screen which it is. If recognition did not come up, say
        # so once, loudly, at the top of the log.
        if not store.recognition_live:
            log.critical(
                "FACE RECOGNITION IS NOT RUNNING - attendance, the people "
                "directory and the live boxes are empty, not real data. "
                "Reason: %s",
                app.state.recognition_error or "no camera has the 'attendance' feature",
            )

    # A box that serves its console keeps it current from the website by
    # itself (owner, 7 Dec 2026). Signed, checked, swapped whole; never the
    # engine's own code. Off with VG_CONSOLE_UPDATES=0.
    app.state.console_updater = None
    console_folder = _console_dir()
    if console_folder is not None and os.getenv("VG_CONSOLE_UPDATES", "1").strip() != "0":
        from vg.developer import console_update

        updater = console_update.ConsoleUpdater(
            console_folder,
            os.getenv("VG_CONSOLE_UPDATE_URL", "").strip() or console_update.DEFAULT_URL)
        updater.start()
        console_update.current = updater
        app.state.console_updater = updater

    try:
        yield
    finally:
        # FIRST, before any worker is touched. Open MJPEG streams check this
        # every iteration; releasing them is what lets uvicorn's graceful
        # shutdown actually complete instead of waiting on a browser tab.
        SHUTTING_DOWN.set()

        updater = getattr(app.state, "console_updater", None)
        if updater is not None:
            updater.stop()
        stop_counts = getattr(app.state, "counts_stop", None)
        if stop_counts is not None:
            stop_counts.set()
        stop_licence = getattr(app.state, "licence_stop", None)
        if stop_licence is not None:
            stop_licence.set()
        website = getattr(app.state, "website", None)
        if website is not None:
            website.stop()

        # Before the cameras go: an mp4 whose writer was never released is an
        # unplayable one, and it would be the file somebody went looking for.
        recorder = getattr(app.state, "recorder", None)
        if recorder is not None:
            recorder.stop_all()

        outage_writer = getattr(app.state, "outage_writer", None)
        if outage_writer is not None:
            outage_writer.stop()
        # Not a worker: it has no `stop(actor)` signature. Ended here so its
        # thread is joined before the cameras it reads go away underneath it.
        watch = getattr(app.state, "lost", None)
        if watch is not None:
            watch.stop()
        for worker in (
            # Plate reading before the cameras go: a settled plate mid-write
            # would otherwise lose the row the voting already decided to keep.
            getattr(app.state, "vehicles", None),
            # Knife detection first, then zones: stopping either closes any
            # running scene and releases its clip, so the log has no row
            # saying a knife is still in view and no half-written mp4 nobody
            # can play. Knives lead because that is the row an operator is
            # most likely to be looking at when the engine goes down.
            getattr(app.state, "weapons", None),
            # Stations, then zones: each closes what it holds on stopping.
            getattr(app.state, "stations", None),
            getattr(app.state, "rooms", None),
            getattr(app.state, "pickup", None),
            getattr(app.state, "zones", None),
            getattr(app.state, "people", None),
            getattr(app.state, "recogniser", None),
            getattr(app.state, "patrol", None),
            getattr(app.state, "tracking", None),
        ):
            if worker is not None:
                worker.stop()
        if app.state.registry is not None:
            app.state.registry.stop()
        # After the workers and cameras, so nothing is still handing it events;
        # before the stores close, so whatever it still held reaches the log.
        # False while a courier is still talking past the wait.
        alerts = getattr(app.state, "alerts", None)
        alerts_done = alerts.stop() if alerts is not None else True
        # After the workers, never before: a store closed under a running
        # writer is the one way this loses a row it already decided to keep.
        runner = getattr(app.state, "archive", None)
        if runner is not None:
            runner.stop()
        anchor_store = getattr(app.state, "anchors", None)
        if anchor_store is not None:
            anchor_store.close()
        rooms_store = getattr(app.state, "rooms_store", None)
        if rooms_store is not None:
            rooms_store.close_db()
        # After the pickup worker that writes into them: a store closed under
        # a running writer is the one way a decided row is lost.
        sweeper = getattr(app.state, "pickup_stop", None)
        if sweeper is not None:
            sweeper.set()
        for name in ("pickup_store", "rollcall_store", "links"):
            held = getattr(app.state, name, None)
            if held is not None:
                held.close()
        # After the worker that writes into it, for the same reason.
        vehicle_store = getattr(app.state, "vehicle_store", None)
        if vehicle_store is not None:
            vehicle_store.close_db()
        # Never under a courier still talking: its answer is that row's truth.
        # The process is ending, and the connection goes with it.
        alerts_store = getattr(app.state, "alerts_store", None)
        if alerts_store is not None and alerts_done:
            alerts_store.close_db()
        site_settings = getattr(app.state, "site_settings", None)
        if site_settings is not None:
            site_settings.close_db()
        # Ask's token count shares the file; an open handle stops Windows
        # removing it (and a test's temporary database with it).
        ask_ledger = getattr(app.state, "ask_ledger", None)
        if ask_ledger is not None:
            ask_ledger.close_db()
        audit_store = getattr(app.state, "audit_store", None)
        if audit_store is not None:
            audit_store.close_db()
        ask_chat_store = getattr(app.state, "ask_chat_store", None)
        if ask_chat_store is not None:
            ask_chat_store.close_db()
        licence = getattr(app.state, "licence", None)
        if licence is not None:
            licence.store.close_db()
        developer = getattr(app.state, "developer", None)
        if developer is not None:
            developer.close_db()
        # Ask's local model server, if one was started. Last: nothing else
        # depends on it, and it holds no data.
        from vg.ask.local import stop_all as stop_ask_model

        stop_ask_model()


# Features that need to know where bodies are. Face recognition is
# deliberately absent: it identifies people, it does not locate or count them.
BODY_FEATURES = {"counting", "intrusion", "track", "rooms"}


# Which cameras each feature runs on.
#
# Named functions rather than three copies of a comprehension, because for
# three of the seven features this was the bug: `weapons`, `intrusion` and
# `lostitems` ignored the camera's feature list entirely and ran on every
# enabled camera, so ticking or unticking them in the console changed
# nothing. A named selector is also what `LiveStore._apply_features` has to
# agree with at runtime, and what a test can call directly.

def _feature_cameras(roster, feature: str) -> list[str]:
    return [c.id for c in roster if c.enabled and feature in c.features]


def _weapons_cameras(roster) -> list[str]:
    return _feature_cameras(roster, "weapons")


def _zone_cameras(roster) -> list[str]:
    return _feature_cameras(roster, "intrusion")


def _lost_cameras(roster) -> list[str]:
    return _feature_cameras(roster, "lostitems")


def _start_people(cfg, registry, roster):
    """The shared person detector, and the counting worker that uses it.

    Returns `(worker, error)`. The worker carries `.detector` — the one
    `SharedDetection` every body feature is handed — so bringing it up is
    what makes counting, intrusion, tracking AND knife detection possible.

    **Two different questions, and conflating them broke rule 9.** Whether
    the *detector* is needed is not the same as which cameras the
    *PeopleWorker* watches. This used to load the model only when some
    camera asked for counting, intrusion or track — the set that existed
    before knife detection did. Knife detection consumes the same detector
    on every enabled camera, so a school whose cameras were all `attendance`
    got no knife detection at all, and switching People Counting off
    anywhere turned knives off across the whole site. A feature must never
    require another feature to be switched on.

    So: any enabled camera means the detector is needed. The worker still
    watches only the cameras that asked for a body feature, and watches
    nothing — starting no threads — when none did.

    **An empty roster still builds it** (spec 038, empty start). A new box
    ships with no camera; the first one is added in the console, and its
    counting, zones, tracking and knife checks need this detector without a
    restart. The worker watches nothing and starts no thread until then.
    """
    # Zones here are vg.config.ZoneConfig - polygons in frame fractions.

    cameras = [
        c.id for c in roster
        if c.enabled and BODY_FEATURES.intersection(c.features)
    ]

    try:
        from vg.features.people import PeopleWorker
        from vg.infer.persons import PersonDetector
        from vg.infer.shared import SharedDetection

        spec = cfg.models.get("person")
        # Wrapped immediately and never unwrapped. Every body feature is handed
        # the SharedDetection, so counting and tracking on one camera cost one
        # detection pass rather than two, and no two threads can be inside the
        # model at the same time. See vg/infer/shared.py - this is finding F2.
        # Kept on one line deliberately - `test_app_wraps_the_detector_before_
        # any_worker_sees_it` greps this file for `SharedDetection(PersonDetector(`
        # to prove the raw detector is never handed to a worker.
        detector = SharedDetection(PersonDetector(
            weights=spec.weights if spec else None,
            device=spec.device if spec else "auto",
            imgsz=spec.imgsz if spec else 640,
            conf=spec.conf if spec else 0.35,
        ),
            # `models.person.batch`. Off by default: it is a throughput change
            # and a single-camera machine has nothing to batch.
            batch=spec.batch if spec else False,
        )

        zones = {cid: cfg.zones_for(cid) for cid in cameras}
        rate = min((c.fps for c in roster if c.id in cameras), default=2.0)

        worker = PeopleWorker(
            registry.bus, detector, cameras, zones, rate_hz=rate, boost_hz=12.0
        )
        # A worker with no cameras starts no threads (see FeatureWorker.start)
        # and exists only to carry the shared detector to whoever needs it.
        worker.start()
        if cameras:
            log.info(
                "people on %s - %d zone(s), %.0f Hz idle / 12 Hz watched",
                cameras, sum(len(z) for z in zones.values()), rate,
            )
        else:
            log.info(
                "person model loaded and waiting; no camera asks for "
                "counting, intrusion, track or knife detection yet"
            )
        return worker, None
    except Exception as exc:
        # Counting degrades to unavailable; everything else keeps working.
        log.exception("person detection failed to start")
        _reraise_if_strict(exc, "person detection")
        return None, _reason(exc)


def _start_recognition(cfg, registry, roster=None, face=None, tracking=None,
                       anchors=None, detector=None):
    """Bring up face recognition on the cameras that ask for it.

    Returns `(gallery, sightings, recogniser, error)`; the first three may be
    None. An operational failure here is not fatal — a missing model file or an
    unreadable database degrades the console to cameras-only rather than taking
    the whole API down with it — but it is never silent: the reason travels back
    to /system/health and to a CRITICAL line in the log.

    Set `VG_STRICT=1` to make any failure fatal instead. Use it in CI and on the
    deployment machine, where a console that quietly serves fixtures is worse
    than one that refuses to start.
    """
    all_cameras = roster if roster is not None else list(cfg.cameras)
    # The identity tier: cameras somebody marked `faces: true`, plus the ones
    # asking for attendance. Attendance is included whatever the flag says,
    # because a register built at the patrol rate would miss arrivals.
    cameras = [
        c.id for c in all_cameras
        if c.enabled and (c.faces or "attendance" in c.features)
    ]
    if not cameras and (face is None or face[0] is None):
        log.info("no camera has the 'attendance' feature or `faces: true`, "
                 "and the face model is not loaded; identity recognition is off")
        return None, None, None, None
    if not cameras:
        # The face model is up (enrolment needs it), so the tier is built
        # idle: the first camera added with attendance or faces is handed to
        # it by `LiveStore._apply_features` with no restart (empty start).
        log.info("no camera asks for identity recognition yet; the worker "
                 "waits for one")

    try:

        from vg.events.sightings import SightingStore
        from vg.features.recognition import RecognitionWorker
        from vg.identity.gallery import FaceGallery
        from vg.infer.faces import FacePipeline

        database = vgconfig.database_path(cfg)

        # Share the pipeline and gallery that enrolment already built. Two
        # FaceGallery objects over the same SQLite file would each keep their
        # own in-memory index, so a person enrolled through the browser would
        # not become recognisable until the next restart.
        if face is not None and face[0] is not None:
            pipeline, gallery = face
        else:
            pipeline = FacePipeline()
            gallery = FaceGallery(
                database, model=pipeline.model_name, threshold=pipeline.threshold
            )

        sightings = SightingStore(database, cfg.timezone)

        if gallery.size == 0:
            # Still start: the console should show that recognition is running
            # with nobody enrolled, which is a different and fixable problem
            # from recognition being broken.
            log.warning(
                "recognition is on but the gallery is empty - nobody can be "
                "recognised. Enrol someone: python engine/tools/enroll.py --name ..."
            )

        # Background rate comes from each camera's configured analytics fps.
        # The boost rate is what a camera runs at while somebody has it open.
        background = min(
            (c.fps for c in all_cameras if c.id in cameras), default=2.0
        )

        # The worker itself. Without this line `recogniser` is undefined, the
        # NameError below is swallowed by the except, and the whole console
        # silently leaves attendance empty — real cameras, nothing
        # recognised. Recognition is the one thing a face model cannot do from
        # the API layer, so it has to be constructed here.
        recogniser = RecognitionWorker(
            registry.bus,
            gallery,
            sightings,
            pipeline=pipeline,
            cameras=cameras,
            rate_hz=background,
            boost_hz=12.0,
            tracking=tracking,
            # The identity tier's bar: these are the cameras people look at
            # from close range. The patrol instance beside this one runs the
            # same class with the easier `tracking.patrol` numbers.
            gates=cfg.tracking.identity,
            anchors=anchors,
            # The shared person pass, so faces are looked for inside people
            # rather than across the whole picture. A MODEL, not a worker -
            # see RecognitionWorker's comment. None here is a normal state:
            # recognition falls back to whole-frame detection and nothing
            # about attendance depends on counting being switched on.
            shared=detector,
            gated=[c.id for c in all_cameras
                   if c.id in cameras and c.gates_faces],
            # Cameras that run the face models only while something moves.
            wake=[c.id for c in all_cameras
                  if c.id in cameras and c.face_wake == "motion"],
        )
        recogniser.start()
        log.info(
            "recognition on %s - %d enrolled, %d faces, %.0f Hz idle / 12 Hz watched",
            cameras, gallery.size, gallery.embedding_count, background,
        )
        return gallery, sightings, recogniser, None

    except Exception as exc:
        log.exception("recognition failed to start; serving cameras only")
        _reraise_if_strict(exc, "face recognition")
        return None, None, None, _reason(exc)


#: How often the licence looks at the calendar with nobody asking (spec 028,
#: P14-FR-705: a state change shows within the hour).
LICENCE_CHECK_SECONDS = 3600


def _developer_tuned(cfg, developer):
    """`cfg` with what the developer console set for this box (spec 032):
    person and plate thresholds, Ask's device and Free allowance. Never raises."""
    import dataclasses

    try:
        from vg.developer.models import tuned_config

        cfg = tuned_config(cfg, developer.get("tuning"))
        ask = developer.get("ask") or {}
        local = cfg.ask.local
        if ask.get("device") in ("gpu", "cpu"):
            local = dataclasses.replace(local, device=ask["device"])
        tokens = ask.get("daily_tokens")
        tokens = tokens if isinstance(tokens, int) and tokens > 0 else cfg.ask.daily_tokens
        return dataclasses.replace(cfg, ask=dataclasses.replace(
            cfg.ask, local=local, daily_tokens=tokens))
    except Exception:  # noqa: BLE001 - a bad setting must not stop the box
        log.exception("developer tuning could not be applied; using engine.yaml as shipped")
        return cfg


def _open_licence(cfg, database):
    """The box's licence. Never raises and never returns None: whatever goes
    wrong (no serial, a broken file, a clock) becomes Free with a reason."""
    from vg.clock import clock_for
    from vg.licence import open_licence

    site_clock = clock_for(cfg.timezone)
    try:
        return open_licence(database, site_clock.today)
    except Exception:  # noqa: BLE001 - the box must still start, as Free
        log.exception("licence: could not be opened; running as Free in memory")
        return open_licence(None, site_clock.today)


def _licence_trim(licence, roster, worker, feature) -> None:
    """Stop, on a worker that has just started, what the licence does not
    allow: `feature` when the plan does not include it, and every camera
    beyond the plan's places (roster order = the order cameras were added).
    `LiveStore.reconcile_all` does the same job completely once the store
    exists; this only closes the seconds before it. Never raises."""
    if worker is None or licence is None:
        return
    try:
        snap = licence.snapshot()
        on = [c.id for c in roster if c.enabled]
        over = set(on[snap.places_allowed:]) if snap.places_allowed is not None else set()
        blocked = feature is not None and not snap.included(feature)
        for camera_id in list(getattr(worker, "cameras", None) or []):
            if blocked or camera_id in over:
                worker.unwatch(camera_id)
    except Exception:  # noqa: BLE001 - reconcile_all will still apply it
        log.exception("licence: could not narrow a starting worker")


def _start_licence_clock(store):
    """A daemon thread that re-reads the calendar hourly and, when the licence
    changed state (expiring → grace → expired), re-applies it to every camera.
    Copy of `_start_counts`: a failed check must never kill the thread."""
    import threading

    licence = getattr(store, "licence_service", None)
    if licence is None:
        return None
    stop = threading.Event()
    try:
        licence.tick()  # the starting state, so the first change is a real one
    except Exception as exc:  # noqa: BLE001 - nothing licence-related stops the box
        log.exception("licence: the first check failed")
        _reraise_if_strict(exc, "licence")

    def check() -> None:
        while not stop.wait(LICENCE_CHECK_SECONDS):
            try:
                if licence.tick():
                    log.info("licence: now %s", licence.snapshot().state or "free")
                    store.reconcile_all()
            except Exception:
                log.exception("licence check failed")

    threading.Thread(target=check, name="licence-clock", daemon=True).start()
    return stop


def _start_counts(cfg, registry, roster, people):
    """Headcount history: a background sampler writing one row per area.

    A thread rather than a FeatureWorker, because it consumes no frames — it
    only reads the numbers the people worker has already computed. Daemon, so
    it dies with the process and never holds shutdown open.
    """
    if people is None:
        return None, None, "person detection is not running, so nothing can be counted"

    try:
        import threading

        from vg.events.counts import SAMPLE_SECONDS, AreaCountStore

        database = vgconfig.database_path(cfg)

        store = AreaCountStore(database, cfg.timezone)
        stop = threading.Event()

        def sample() -> None:
            while not stop.wait(SAMPLE_SECONDS):
                try:
                    totals: dict[str, int] = {}
                    for camera in roster:
                        if not camera.enabled or not camera.area:
                            continue
                        seen = people.count_on(camera.id)
                        if seen is None:
                            continue
                        totals[camera.area] = totals.get(camera.area, 0) + seen
                    if totals:
                        store.record(totals)
                except Exception:
                    # A failed sample loses one row. It must never kill the
                    # thread, or history silently stops being recorded.
                    log.exception("headcount sample failed")

        thread = threading.Thread(target=sample, name="area-counts", daemon=True)
        thread.start()
        log.info("headcount history recording every %.0fs", SAMPLE_SECONDS)
        return store, stop, None
    except Exception as exc:
        log.exception("headcount history failed to start")
        _reraise_if_strict(exc, "headcount history")
        return None, None, _reason(exc)



def _database(cfg) -> Path:
    """Where the SQLite file actually is.

    The same three lines were written out at seven call sites; this is them,
    once. A relative `database_url` is relative to the repository, not to
    whatever directory the engine happened to be started from.
    """
    return vgconfig.database_path(cfg)


def _start_alerts(cfg, registry):
    """The alert database and, when sending is on, the sender - not yet started.

    Returns `(store, service, error)`. The store is what Settings and Home's
    list need; it is built whether or not sending is switched on, because
    switching sending off must not empty Home. A failure here costs alerts
    and nothing else: every feature starts as it would have without it
    (constitution rule 9), and the reason reaches System Health (rule 8).
    """
    try:
        from vg.alerts.service import AlertService
        from vg.alerts.store import AlertStore

        store = AlertStore(_database(cfg))
        if not cfg.alerts.enabled:
            log.info("alert sending is switched off in engine.yaml - the Home "
                     "list still works, nothing goes out by email")
            return store, None, None
        service = AlertService(cfg.alerts, store, registry,
                               clock_for(cfg.timezone), hours=lambda: cfg.hours)
        return store, service, None
    except Exception as exc:
        log.exception("alert delivery failed to start")
        _reraise_if_strict(exc, "alert delivery")
        return None, None, f"the alert database could not be opened: {_reason(exc)}"


def _with_saved_settings(cfg):
    """engine.yaml with the time zone and clip retention saved in Settings
    laid over it, before anything that reads either starts.

    The database is the source of truth and engine.yaml only the seed. A save
    while running reaches the clocks and sweeps directly (`LiveStore`); this is
    what makes the same choice hold after a restart. Nothing here can stop the
    engine: rows that cannot be read leave the file's values in force.
    """
    import dataclasses

    from vg import settings_store as site_store

    try:
        store = site_store.SiteSettingsStore(_database(cfg))
        try:
            saved = store.get_all()
        finally:
            store.close_db()
    except Exception:
        log.exception("saved settings could not be read at start; using engine.yaml")
        return cfg
    zone = site_store.timezone_name(cfg.timezone, saved)
    days = site_store.clip_retention_days(cfg.storage.clip_retention_days, saved)
    site_store.set_clip_days(days)
    site_store.set_picture_days(site_store.picture_retention_days(saved))
    if zone == cfg.timezone and days == cfg.storage.clip_retention_days:
        return cfg
    log.info("settings saved in the console: time zone %s, clips kept %d days", zone, days)
    return dataclasses.replace(
        cfg, timezone=zone,
        storage=dataclasses.replace(cfg.storage, clip_retention_days=days))


def _start_site_settings(cfg):
    """What Settings saves over engine.yaml. Returns `(store, error)`.

    A failure costs saving and nothing else: hours and the school name keep
    coming from the file, and the reason reaches the person who tries to save
    (rule 8).
    """
    try:
        from vg.settings_store import SiteSettingsStore

        return SiteSettingsStore(_database(cfg)), None
    except Exception as exc:
        log.exception("site settings failed to open")
        _reraise_if_strict(exc, "site settings")
        return None, f"the site settings database could not be opened: {_reason(exc)}"


def _face_finder(cfg, pipeline, gallery, camera_of=None):
    """What a sweep looks for in a fetched segment: a face, at the same bar.

    The same `AnchorAccumulator` the live tiers use, applied to recorded
    frames instead of a camera. That is the whole design: one bar for one
    claim, so a hit found by sweeping a Tuesday means exactly what a stop on
    a live path means, and the two can sit in the same list without one of
    them being weaker than it looks.

    Returns None when there is nothing to search with, so the runner can
    refuse the sweep honestly rather than finding nobody and calling it an
    answer.
    """
    if pipeline is None or gallery is None:
        return None

    import cv2

    from vg.events.anchors import AnchorAccumulator, FaceMatch

    def find(clip, camera_id, at, person_id):
        camera = (camera_of or cfg.camera)(camera_id)
        gates = cfg.tracking.gates_for(camera) if camera else cfg.tracking.patrol
        accumulator = AnchorAccumulator(gates)

        capture = cv2.VideoCapture(str(clip))
        if not capture.isOpened():
            return []

        fps = capture.get(cv2.CAP_PROP_FPS) or 15.0
        found: dict[tuple, object] = {}
        index = 0
        try:
            while True:
                ok, frame = capture.read()
                if not ok:
                    break
                # Every few frames, not every one. A sweep is looking for
                # somebody being somewhere, and the gate already asks for
                # looks spread over seconds — reading every frame would cost
                # several times as much to answer the same question.
                if index % max(1, int(fps / 2)) == 0:
                    when = at + timedelta(seconds=index / fps)
                    for observation in pipeline.observe(frame):
                        match = gallery.match(observation.embedding, observation.model,
                                              kinds=STAFF_ONLY)
                        if match.person is None:
                            continue
                        if person_id and match.person.id != person_id:
                            continue
                        anchor = accumulator.offer(camera_id, FaceMatch(
                            person_id=match.person.id,
                            score=match.score,
                            runner_up=match.runner_up,
                            face_px=int(min(observation.face.w, observation.face.h)),
                            at=when,
                            model=observation.model,
                        ))
                        if anchor is not None:
                            # Keyed by run, so a person standing in front of
                            # one camera is one hit that grows rather than a
                            # column of near-identical rows.
                            found[(anchor.person_id, anchor.started_at)] = anchor
                index += 1
        finally:
            capture.release()

        return list(found.values())

    return find


def _start_archive(cfg, people, face=None, camera_of=None):
    """The recorded-video runner. Absent is a normal, sayable state.

    A site with no DVR and no footage folder simply cannot play back a stop,
    and the Track page says so. That is a different thing from the feature
    being broken, and much better than a button that spins for ever.

    The person detector is shared, not a second one: outlines burnt into a
    chunk come from the same model the live features use.

    `camera_of(camera_id)` finds a camera in the running roster (engine.yaml
    plus the console's); without it only engine.yaml's cameras are known.
    """
    try:
        from vg.ingest.archive import ArchiveRunner, backend_for

        # The clock so that "there is no video from then" can name the
        # time the operator actually typed, not its UTC equivalent.
        source = backend_for(
            cfg.archive, cfg.storage.footage_dir, clock_for(cfg.timezone),
            # Operator recordings are recorded video of that camera at that
            # time, which is exactly what the archive is for. Leaving them out
            # meant recording a camera through the console and then being told
            # there was no video of it.
            recordings_dir=cfg.storage.clips_dir)
        runner = ArchiveRunner(
            source,
            clips_dir=cfg.storage.clips_dir,
            chunk_seconds=cfg.archive.chunk_seconds,
            keep_legs=cfg.archive.keep_legs,
            detector=getattr(getattr(people, "detector", None), "detector", None),
            finder=_face_finder(cfg, *(face or (None, None)), camera_of=camera_of),
        )
        log.info("archive ready - %s backend, %.0fs chunks",
                 cfg.archive.backend, cfg.archive.chunk_seconds)
        return runner, None

    except Exception as exc:
        log.warning("archive is not available: %s", exc)
        _reraise_if_strict(exc, "the recorded-video archive")
        return None, _reason(exc)


def _start_patrol(cfg, registry, roster, identity_cameras, shared, anchors):
    """The patrol tier: the same recogniser, slowly, on every other camera.

    Not a new class and not a new kind of worker — a second `RecognitionWorker`
    instance with a lower rate and the easier `tracking.patrol` gates. Per-
    camera rates inside one worker would have meant changing `FeatureWorker`,
    which every feature inherits, for the benefit of one consumer.

    It exists so that "where did they go" has an answer at all. The identity
    tier only watches the doorways somebody thought to mark `faces: true`; a
    person crossing a corridor between two of them would otherwise leave no
    trace to read back later.

    Shares the pipeline, gallery and sighting store with the identity tier.
    That is allowed and deliberate: the pipeline is already used concurrently
    by one thread per camera inside a single worker, so a second instance adds
    no new kind of sharing — only more of it.

    `tracking.patrol_hz: 0` switches the whole tier off.
    """
    pipeline, gallery, sightings = shared
    if pipeline is None or gallery is None or sightings is None:
        return None, None

    rate = cfg.tracking.patrol_hz
    if rate <= 0:
        log.info("patrol recognition is switched off (tracking.patrol_hz: 0)")
        return None, None

    all_cameras = roster if roster is not None else list(cfg.cameras)
    cameras = [
        c.id for c in all_cameras
        if c.enabled and c.id not in set(identity_cameras)
    ]
    if not cameras:
        # Built idle, not skipped: a camera added later that is not in the
        # identity tier is handed to this worker, and with none here it would
        # silently get no path anchors (empty start).
        log.info("no camera needs patrol recognition yet; the worker waits")

    try:
        from vg.features.recognition import RecognitionWorker

        patrol = RecognitionWorker(
            registry.bus,
            gallery,
            sightings,
            pipeline=pipeline,
            cameras=cameras,
            rate_hz=rate,
            # No boost. Nobody watches a patrol camera *through* this tier —
            # if they open one it is the identity work that speeds up, and a
            # boost here would only spend the CPU twice.
            boost_hz=rate,
            gates=cfg.tracking.patrol,
            anchors=anchors,
            name="patrol",
        )
        patrol.start()
        log.info("patrol recognition on %s - %.2f Hz", cameras, rate)
        return patrol, None

    except Exception as exc:
        # Degrades to "no path anchors on those cameras", which the Track page
        # says out loud. It never takes the identity tier down with it.
        log.exception("patrol recognition failed to start")
        _reraise_if_strict(exc, "patrol recognition")
        return None, _reason(exc)

def _start_tracking(cfg, registry, roster, detector, recorder=None):
    """Track-a-person: ByteTrack plus appearance identity, on `track` cameras.

    Takes the person detector that `_start_people` already built rather than
    loading a second copy — one YOLO pass per frame, fanned out (DEV_PLAN
    §3.4). Returns `(worker, error)`. With no `track` camera yet the worker is
    still built, idle, so a camera given `track` later needs no restart.
    """
    cameras = [c.id for c in roster if c.enabled and "track" in c.features]
    if not cameras:
        # Built idle: the first camera given `track` is handed to it with no
        # restart (empty start).
        log.info("no camera has the 'track' feature yet; tracking waits")

    if detector is None:
        return None, "person detection is not running, so tracking cannot start"

    try:

        from vg.events.appearance import AppearanceStore
        from vg.features.tracking import TrackingWorker
        from vg.identity.appearance import AppearanceTracker
        from vg.infer.tracking import TrackerPool

        database = vgconfig.database_path(cfg)

        rate = min((c.fps for c in roster if c.id in cameras), default=2.0)
        worker = TrackingWorker(
            registry.bus,
            detector,
            TrackerPool(frame_rate=rate),
            AppearanceTracker(),
            AppearanceStore(database, cfg.timezone),
            cameras=cameras,
            rate_hz=rate,
            boost_hz=12.0,
            # Without this a follow can be watched but never recorded, and the
            # page correctly-but-uselessly says recording is unavailable on an
            # engine whose recorder is running perfectly well.
            recorder=recorder,
        )
        worker.start()
        log.info("tracking on %s - %.0f Hz idle / 12 Hz watched", cameras, rate)
        return worker, None
    except Exception as exc:
        log.exception("tracking failed to start")
        _reraise_if_strict(exc, "person tracking")
        return None, _reason(exc)


def _start_areas(cfg, roster, cameras_store, alerts_store):
    """The drawn zones and stations, with the old zone settings imported once.

    Returns `(store, error)`. Imports whole-camera zones (a `camera_restricted`
    row, or scenes in the log) and the polygons in engine.yaml; a second start
    adds nothing, and a deleted zone does not return (`import_key`).
    """
    try:
        from vg.areas import AreaStore, import_legacy
        from vg.events.zones import SceneStore

        database = _database(cfg)
        store = AreaStore(database)
        scene_cameras: list[str] = []
        history = SceneStore(database)
        try:
            scene_cameras = history.camera_ids()
        finally:
            history.close_db()

        # What a new zone ticks under Notify is what the Settings row said,
        # so an imported zone behaves exactly as it did.
        notify = (True, False)
        try:
            rule = alerts_store.rules().get("intrusion") if alerts_store else None
            if rule is not None:
                notify = (bool(rule.in_app), bool(rule.email))
        except Exception:
            log.exception("could not read the restricted-area alert rule")

        import_legacy(
            store,
            cameras_restricted=(cameras_store.restriction_rows()
                                if cameras_store else {}),
            scene_camera_ids=scene_cameras,
            camera_names={c.id: c.name for c in roster},
            yaml_zones=cfg.zones, hours=cfg.hours, notify=notify)
        return store, None
    except Exception as exc:
        log.exception("the list of drawn areas failed to start")
        _reraise_if_strict(exc, "drawn areas")
        return None, f"the list of zones could not be opened ({_reason(exc)})"


def _start_stations(cfg, registry, roster, detector, areas, face):
    """Work stations: how long each drawn station was staffed.

    Serves the cameras with `stations` in their features, on the person
    detector `_start_people` built (never a second one). Needs no other feature
    switched on. `face` is `(pipeline, gallery)` from `_start_enrolment`: the
    one copy of the face models, used only to ask whether an assigned person
    is at their station.

    Returns `(worker, store, error)`.
    """
    watched = _feature_cameras(roster, "stations")
    if detector is None:
        return None, None, (
            "person detection is not running, so nothing can watch the "
            "work stations"
        )
    try:
        from vg.events.stations import StationStore
        from vg.features.stations import StationsWorker

        store = StationStore(_database(cfg))
        # An open segment left by a killed process would otherwise show
        # somebody at their desk for the whole of the outage.
        store.close_orphans()
        pipeline, gallery = face if face else (None, None)
        rate = min((c.fps for c in roster if c.id in watched), default=2.0)
        worker = StationsWorker(
            registry.bus, detector, watched, store,
            areas=areas.list(kind="station") if areas is not None else (),
            config=cfg.stations, pipeline=pipeline, gallery=gallery,
            rate_hz=rate, boost_hz=12.0,
            clock=clock_for(cfg.timezone), hours=lambda: cfg.hours,
        )
        worker.start()
        log.info("work stations on %d camera(s) - %.0f Hz idle",
                 len(watched), rate)
        return worker, store, None
    except Exception as exc:
        log.exception("work stations failed to start")
        _reraise_if_strict(exc, "work stations")
        return None, None, _reason(exc)


def _start_rooms(cfg, registry, roster, detector, face):
    """Rooms: is a teacher with the children, room by room.

    Serves the cameras with `rooms` in their features, on the person detector
    `_start_people` built (never a second one), and the one face pipeline and
    gallery, used only to find *staff*. Needs no other feature switched on.
    The rooms themselves come from the store; `LiveStore` hands them over once
    it exists.

    Returns `(worker, store, error)`.
    """
    watched = _feature_cameras(roster, "rooms")
    store = None
    try:
        from vg.events.rooms import RoomStore
        from vg.features.rooms import RoomsWorker, spec_from_row

        store = RoomStore(_database(cfg))
        # An open state left by a killed process would otherwise show a
        # teacher in the room for the whole of the outage.
        store.close_orphans()
        if detector is None:
            # The drawn rooms and their history still read; each shows as not
            # watched (detector stopped) rather than vanishing (rule 4).
            return None, store, (
                "person detection is not running, so nothing can watch the rooms"
            )
        pipeline, gallery = face if face else (None, None)
        rate = min((c.fps for c in roster if c.id in watched), default=2.0)

        def on_state(room_id, old, new, at):
            row = store.get(room_id)
            if row is None or row.deleted or new is None:
                # Deleted, or outside its watched hours: no segment.
                store.close_open(room_id, at)
            else:
                store.change_state(room_id, new, at)

        reader, reader_error = _start_child_adult(cfg)
        worker = RoomsWorker(
            registry.bus, detector, watched,
            rooms=[spec_from_row(r) for r in store.list()],
            pipeline=pipeline, gallery=gallery, rate_hz=rate, boost_hz=12.0,
            clock=clock_for(cfg.timezone), hours=lambda: cfg.hours,
            on_state=on_state, on_beat=store.touch,
            on_sample=lambda room_id, lo, hi, staff, low, at:
                store.add_sample(room_id, at, lo, hi, staff, low),
            on_alert=lambda room_id, kind, started, at:
                store.raise_alert(room_id, kind, started, at),
            on_alert_end=store.end_alert,
            reader=reader,
        )
        worker.reader_error = reader_error
        worker.start()
        log.info("rooms on %d camera(s) - %.0f Hz idle", len(watched), rate)
        return worker, store, None
    except Exception as exc:
        log.exception("rooms failed to start")
        _reraise_if_strict(exc, "rooms")
        return None, store, _reason(exc)


def _start_child_adult(cfg):
    """The child/adult reader for Rooms, building in the background.

    Returns `(reader, error)`. Started idle for every box that has the model
    entry, so a room drawn later works without a restart. It needs the GPU:
    when it cannot run, `reader.reason` says why and Rooms falls back to staff
    faces alone, telling the room and System health. Never raises.
    """
    entry = cfg.models.get("child_adult")
    if entry is None:
        return None, "no child/adult model is set up"
    try:
        from vg.infer.child_adult import ChildAdultReader

        reader = ChildAdultReader(entry)
        reader.start()
        return reader, None
    except Exception as exc:                               # noqa: BLE001
        log.exception("the child/adult reader failed to start")
        _reraise_if_strict(exc, "child/adult reader")
        return None, _reason(exc)


def _start_links(cfg, gallery):
    """The profile and link tables, beside the gallery. Returns `(links, error)`.
    No gallery means there is nobody to link, and the page says why."""
    if gallery is None:
        return None, "face recognition is not running, so nobody can be linked"
    try:
        from vg.identity.links import PersonLinks

        return PersonLinks(_database(cfg)), None
    except Exception as exc:
        log.exception("people links failed to start")
        _reraise_if_strict(exc, "people links")
        return None, _reason(exc)


def _start_rollcalls(cfg):
    """The roll call record. Returns `(store, error)`; a failure says why."""
    try:
        from vg.events.rollcalls import RollCallStore

        return RollCallStore(_database(cfg)), None
    except Exception as exc:                               # noqa: BLE001
        log.exception("the roll call record failed to start")
        _reraise_if_strict(exc, "roll call")
        return None, _reason(exc)


def _start_outages(cfg, registry, alerts_store, started_at=None):
    """The camera outage writer. Returns `(writer, error)`; a failure says why.

    `started_at` is the engine start Home uses (`LiveStore._started_at`).
    """
    if alerts_store is None or registry is None:
        return None, ("the alert database is not open"
                      if alerts_store is None else "no cameras are open")
    try:
        from vg.alerts.outages import OutageWriter

        writer = OutageWriter(
            alerts_store, lambda: registry.workers,
            cfg.alerts.camera_offline_minutes, started_at=started_at)
        writer.start()
        return writer, None
    except Exception as exc:                               # noqa: BLE001
        _reraise_if_strict(exc, "camera outage history")
        log.exception("the camera outage writer failed to start")
        return None, _reason(exc)


def _start_pickup(cfg, registry, roster, face, links):
    """Pickup and arrival doors: who comes in, and who takes a child home.

    Serves the cameras with `pickup` in their features, on the one face
    pipeline and gallery. A camera does pickup work only with a door kind and
    only inside its window (both read per check, from the store), so a camera
    nobody marked costs nothing. Needs no other feature (rule 9).

    The log, and the doors' kinds, come up even when the worker cannot: a
    manager marks the doors before the faces are enrolled. Pictures kept
    past their retention are deleted now and then every hour; the rows stay.

    Returns `(worker, store, error, stop_event)`.
    """
    watched = _feature_cameras(roster, "pickup")
    store = None
    try:
        import threading

        from vg import settings_store as site_store
        from vg.events.pickups import PickupStore

        store = PickupStore(_database(cfg), cfg.storage.pickup_images_dir)

        def sweep() -> None:
            store.expire(datetime.now(timezone.utc)
                         - timedelta(days=site_store.picture_days()))

        sweep()
        stop = threading.Event()

        def hourly() -> None:
            while not stop.wait(3600.0):
                try:
                    sweep()
                except Exception:                          # noqa: BLE001
                    log.exception("the pickup picture sweep failed")

        threading.Thread(target=hourly, name="pickup-sweep", daemon=True).start()

        pipeline, gallery = face if face else (None, None)
        if pipeline is None or gallery is None:
            return None, store, (
                "face recognition is not running, so nothing can read the "
                "door cameras"), stop
        # With no links the worker still starts: `_decide` returns early, so
        # no pickup is decided, but a roll call reads faces at exit doors from
        # the pipeline and gallery alone (rule 9). The page is told why
        # pickup decisions are not made.
        links_note = None if links is not None else (
            "the list of who may collect whom is not open, so nothing "
            "can be decided at the door")
        from vg.features.pickup import PickupWorker

        rate = min((c.fps for c in roster if c.id in watched), default=5.0)
        worker = PickupWorker(
            registry.bus, watched, pipeline, gallery, links,
            rate_hz=rate, boost_hz=12.0,
            clock=clock_for(cfg.timezone), gates=cfg.tracking.identity,
            door_of=store.door_kind, window_of=lambda kind: None,
            on_pickup=store.record,
        )
        worker.start()
        log.info("pickup doors on %d camera(s) - %.0f Hz idle", len(watched), rate)
        return worker, store, links_note, stop
    except Exception as exc:
        log.exception("pickup failed to start")
        _reraise_if_strict(exc, "pickup")
        return None, store, _reason(exc), None


def _room_alert_hook(rooms_store, alerts, store):
    """`RoomStore.on_alert`: one message per episode, carrying only the
    room's name. The room's own Notify tick says whether email goes."""
    def hook(room_id, kind, started_at, at):
        row = rooms_store.get(room_id)
        if row is None:
            return
        alerts.on_room_alert(room_id, row.camera_id, at, started_at, kind,
                             row.name, store.room_channels(room_id))
    return hook


def _pickup_alert_hook(alerts):
    """`PickupStore.on_alert`: a row that needs a teacher. The message carries
    the door and the time only: no child and no adult is named."""
    def hook(row):
        kind = "notAllowed" if row.result == "notAuthorised" else "notSure"
        alerts.on_pickup_alert(row.id, row.camera_id, row.at, kind)
    return hook


def _start_zones(cfg, registry, roster, detector, cameras_store, areas=None):
    """Restricted zones: log and record anyone on a camera marked restricted.

    Serves the cameras with `intrusion` in their features.

    It used to serve **every** enabled camera, and the reasoning was that the
    console's restricted toggle was the real switch, so a camera missing
    `intrusion` from engine.yaml would have had a dead toggle on a safety
    feature. That was a fair worry and the wrong fix: it made the feature list
    decorative here, which is its own kind of dead control - ticking or
    unticking `intrusion` changed nothing at all.

    Both halves are now honest. The feature list decides which cameras this
    worker watches, `LiveStore._apply_features` keeps that true at runtime
    without a restart, and a camera whose toggle cannot work says so rather
    than appearing to work.

    Takes the person detector `_start_people` already built. Never a second
    one: `SharedDetection` caches per frame, so counting and zones landing on
    the same frame cost one model pass, not two (P1-01).

    Returns `(worker, scenes, error)`.
    """
    watched = _zone_cameras(roster)
    if not watched:
        # No longer an error. The worker still starts, so the first zone drawn
        # in the console has something to hand the camera to: saving a zone
        # adds `intrusion` to its camera and `watch()` brings the thread up.
        log.info("no camera has 'intrusion' yet; restricted areas wait for a zone")

    if detector is None:
        # The exact sentence the page shows. Not "unavailable" on its own: an
        # operator cannot fix what they cannot name.
        return None, None, (
            "person detection is not running, so nothing can watch the "
            "restricted areas"
        )

    try:

        from vg.events.zones import SceneStore
        from vg.features.zones import ZonesWorker
        from vg.ingest.recorder import Recorder

        database = vgconfig.database_path(cfg)

        scenes = SceneStore(database)
        # A scene left open by a killed process would otherwise show somebody
        # still standing in a restricted area, forever.
        scenes.close_orphans()

        rate = min((c.fps for c in roster if c.id in watched), default=2.0)

        worker = ZonesWorker(
            registry.bus,
            detector,
            watched,
            scenes,
            # Its OWN recorder, into `clips_dir/zones/`, deliberately not the
            # one behind the operator's record button. Sharing that one would
            # make the two features fight for the same camera: an automatic
            # scene in progress would refuse an operator pressing Record, and
            # the retention rule here (a few clips per camera) would be running
            # over a folder somebody else's files are in. Separate recorders
            # each get their own frame subscription, so both can run at once
            # and neither can stop the other's file.
            recorder=Recorder(
                registry.bus, cfg.storage.zone_clips_dir, clock=cfg.timezone),
            areas=areas.list(kind="zone") if areas is not None else (),
            rate_hz=rate,
            boost_hz=12.0,
            # Engine.yaml's hours until the store that owns Settings exists;
            # the lifespan then points the worker at `LiveStore.hours`.
            clock=clock_for(cfg.timezone),
            hours=lambda: cfg.hours,
        )
        worker.start()
        log.info(
            "restricted zones on %d camera(s), %d zone(s) - %.0f Hz idle",
            len(watched), len(worker.restricted()), rate,
        )
        return worker, scenes, None
    except Exception as exc:
        log.exception("restricted zones failed to start")
        _reraise_if_strict(exc, "restricted zones")
        return None, None, _reason(exc)


def _start_weapons(cfg, registry, roster, detector):
    """Knife detection: look for a knife on the people in view, on every camera.

    Serves the cameras with `weapons` in their features.

    It used to serve **every** enabled camera, on the argument that a school
    which thinks a corridor is checked when it is not is worse off than one
    that knows it is not. That danger is real and is the reason this change
    ships loudly rather than quietly: when no camera carries `weapons`, this
    returns a sentence saying so, System Health shows it, and the startup log
    names the count. Nobody has to infer coverage from silence.

    What the old behaviour cost was worse than an idle thread. Unlike zones -
    which return from `analyse` before touching the detector - this worker
    runs the shared person pass on **every frame it processes**, and the knife
    model wherever a person is found. At 208 cameras that is the largest
    unasked-for cost in the engine, and it also meant a camera nobody chose
    raised knife entries that a human then had to review.

    Takes the person detector `_start_people` already built. Never a second
    one: `SharedDetection` caches per frame, so counting, zones and knives
    landing on the same frame cost one model pass, not three (P1-01).

    Returns `(worker, scenes, error)`. Every failure comes back as a sentence
    for the page rather than an exception — a missing weights file on a fresh
    machine must not take the whole engine down, and it must not be silent
    either (rule 8).
    """
    watched = _weapons_cameras(roster)
    if not watched:
        # No longer an error. On an empty install the first camera with
        # 'weapons' is added at runtime, so the worker starts idle and
        # `LiveStore._apply_features` hands the camera to `watch()`.
        log.info("no camera has 'weapons' yet; knives wait for a camera")

    if detector is None:
        # The exact sentence the page shows. Knives are looked for *on people*,
        # so without person detection there is nothing to look at.
        return None, None, (
            "Person detection is not running, so knives cannot be checked - "
            "knives are looked for on people."
        )

    try:
        from vg.events.weapons import WeaponSceneStore
        from vg.features.weapons import WeaponsWorker
        from vg.infer.weapons import WeaponDetector
        from vg.ingest.recorder import Recorder

        spec = cfg.models.get("weapons")
        if spec is None:
            return None, None, "No 'weapons' model is configured in engine.yaml."

        knives = WeaponDetector(
            weights=spec.weights,
            device=spec.device,
            imgsz=spec.imgsz,
            conf=spec.conf,
            iou=spec.iou,
            half=spec.half,
        )

        scenes = WeaponSceneStore(_database(cfg))
        # A scene left open by a killed process would otherwise show a knife
        # still in view, forever, and its half-written file would be offered
        # as a clip.
        scenes.close_orphans()
        # Videos past their retention go now rather than waiting for the
        # first page load, so an engine nobody opens the console on still
        # keeps the promise the page makes.
        scenes.expire(
            datetime.now(timezone.utc)
            - timedelta(days=cfg.storage.clip_retention_days)
        )

        rate = min((c.fps for c in roster if c.id in watched), default=2.0)

        worker = WeaponsWorker(
            registry.bus,
            detector,
            knives,
            watched,
            scenes,
            # Its OWN recorder, into `clips_dir/weapons/`, deliberately not the
            # one behind the operator's record button and not the zones one
            # either. Sharing would make the features fight for the same
            # camera, and a knife clip must never lose to a zone clip.
            recorder=Recorder(
                registry.bus, cfg.storage.weapon_clips_dir, clock=cfg.timezone),
            retention_days=cfg.storage.clip_retention_days,
            rate_hz=rate,
            boost_hz=12.0,
        )
        worker.start()
        log.info(
            "knife detection on %d camera(s) - %s on %s, %.0f Hz idle",
            len(watched), knives.version, knives.device, rate,
        )
        return worker, scenes, None
    except FileNotFoundError as exc:
        # The commonest case by far, and not a bug: a machine without the
        # owner's weights. Say which file, and keep every other feature up.
        log.warning("knife detection is off: %s", exc)
        _reraise_if_strict(exc, "knife detection")
        return None, None, f"Knife detection failed to start ({exc})"
    except Exception as exc:
        log.exception("knife detection failed to start")
        _reraise_if_strict(exc, "knife detection")
        return None, None, f"Knife detection failed to start ({_reason(exc)})"


def _start_vehicles(cfg, registry, roster):
    """Plate reading at the gate cameras, if any are configured.

    Returns `(worker, store, reason)`. A missing weights file or an unset gate
    is payload for the page, never an exception - a fresh machine without the
    owner's plate models must not take the engine down, and must not be silent
    about it either (rule 8).

    **The register comes up even when the cameras do not.** Somebody fills the
    vehicle list before the gate is wired, not after, so the store is opened
    whatever the worker does.
    """
    from vg.events.vehicles import VehicleStore, save_pass_images

    store = VehicleStore(_database(cfg))
    # Plate images past their retention go now rather than waiting for a page
    # load, so an engine nobody opens the console on still keeps the promise.
    store.expire(datetime.now(timezone.utc)
                 - timedelta(days=cfg.storage.clip_retention_days))

    gates = [c for c in roster if c.enabled and c.is_gate]
    if not gates:
        # No longer an error: the worker starts idle so the first gate camera
        # added at runtime has something to hand it to (empty start).
        log.info("no gate camera yet; plate reading waits for one")

    try:
        from vg.features.vehicles import VehiclesWorker
        from vg.infer.plates import PlateReader

        plates = cfg.models.get("plates")
        chars = cfg.models.get("plate_chars")
        if plates is None or chars is None:
            return None, store, (
                "The plate models are not configured in engine.yaml, so no "
                "plate can be read.")

        # Plates are read at full precision from the shipped `.pt`, always.
        # Half precision changes 6.7% of readings and a compiled plan 26.6%
        # (docs/PLAN.md), and a plate is evidence. The yaml cannot turn either
        # on - and `config.py` defaults both to true, so a site file that
        # merely omits the lines would have done so silently (spec 024).
        if plates.half or plates.accelerate or chars.accelerate:
            log.warning(
                "plates: half/accelerate in engine.yaml are ignored; plate "
                "reading always runs at full precision from the .pt weights")
        reader = PlateReader(
            plate_weights=plates.weights,
            char_weights=chars.weights,
            device=plates.device,
            imgsz=plates.imgsz,
            conf=plates.conf,
            iou=plates.iou,
            half=False,
            accelerate=False,
        )

        def gate_of(camera_id: str):
            # Looked up when a plate is read, not captured at start: a gate
            # added from the console after boot must still be recorded.
            for c in registry.configs():
                if c.id == camera_id and c.is_gate:
                    return c
            return None
        clock = clock_for(cfg.timezone)

        # The last time old plate images were swept, so a machine nobody
        # opens the console on still keeps the thirty-day promise. Hourly is
        # far more often than needed to be correct and far too rare to cost
        # anything; a list rather than a nonlocal because this is a closure
        # over a camera thread.
        last_sweep = [datetime.now(timezone.utc)]

        def record(camera_id: str, read) -> str | None:
            """One settled plate becomes one row. Called on a camera thread.

            Returns the row id, which the worker keeps so that the SAME car
            reading better a few frames later corrects that row instead of
            adding a second one.
            """
            camera = gate_of(camera_id)
            if camera is None:
                return None
            # The photograph first, so its path goes onto the row rather than
            # being attached afterwards. It returns None on any failure - a
            # picture that could not be written must not cost the pass.
            snapshot, crop = save_pass_images(
                cfg.storage.gate_images_dir, camera_id, read.first_seen,
                read.plate, read.image, read.image_box)

            # How wide the plate was in the photograph: the reader's own
            # measure of how good a look it had. A plain pixel count.
            width_box = read.image_box or read.box
            plate_width = width_box.w if width_box is not None else None

            if read.amends:
                # The car is still in front of the camera and the vote has
                # improved. One arrival, one row - corrected, not duplicated.
                store.amend_pass(
                    read.amends, plate=read.plate, confidence=read.confidence,
                    votes=read.votes, needs_review=read.needs_review,
                    today=date.fromisoformat(clock.today()),
                    snapshot=snapshot, plate_crop=crop,
                    plate_width=plate_width,
                )
                return read.amends

            written = store.record_pass(
                at=read.first_seen,
                camera_id=camera_id,
                gate=camera.gate,
                direction=camera.direction,
                plate=read.plate,
                confidence=read.confidence,
                votes=read.votes,
                needs_review=read.needs_review,
                today=date.fromisoformat(clock.today()),
                snapshot=snapshot,
                plate_crop=crop,
                plate_width=plate_width,
            )

            now = datetime.now(timezone.utc)
            if now - last_sweep[0] >= timedelta(hours=1):
                last_sweep[0] = now
                try:
                    store.expire(now - timedelta(
                        days=clip_days(cfg.storage.clip_retention_days)))
                except Exception:  # noqa: BLE001 - reported, never raised
                    log.exception("could not expire old gate images")

            return written.id if written else None

        def final(camera_id: str, pass_id: str) -> None:
            """The car has left the camera, so its row is the final reading -
            the moment a gate alert may go out (spec 013)."""
            store.finish_pass(pass_id)

        rate = min((c.fps for c in gates), default=4.0)
        worker = VehiclesWorker(
            registry.bus, reader, [c.id for c in gates],
            on_pass=record, on_final=final, rate_hz=rate, boost_hz=12.0,
            dedupe_seconds=cfg.vehicles.dedupe_seconds,
            near_dedupe_seconds=cfg.vehicles.near_dedupe_seconds,
            # Gates that read plates only while something moves.
            wake=[c.id for c in gates if c.plate_wake == "motion"],
        )
        worker.start()
        log.info(
            "plate reading on %d gate camera(s) - %s on %s (%s), %.0f Hz idle, "
            "%.0fs repeat window",
            len(gates), reader.version, reader.device, reader.form, rate,
            cfg.vehicles.dedupe_seconds,
        )
        return worker, store, None
    except FileNotFoundError as exc:
        # The commonest case, and not a bug: a machine without the owner's
        # plate weights. Say which file, and keep every other feature up.
        log.warning("plate reading is off: %s", exc)
        _reraise_if_strict(exc, "plate reading")
        return None, store, f"Plate reading failed to start ({exc})"
    except Exception as exc:
        log.exception("plate reading failed to start")
        _reraise_if_strict(exc, "plate reading")
        return None, store, f"Plate reading failed to start ({_reason(exc)})"


def _start_enrolment(cfg):
    """The face model and gallery, built once and shared.

    Deliberately independent of cameras. You enrol people *before* the cameras
    are configured, not after, so enrolment must come up on a machine with no
    camera attached and no `attendance` feature switched on anywhere. Face
    detection and embedding run on the GPU through TensorRT when it works
    (infer/faces.py), else on the processor.

    Returns `(pipeline, gallery, service, error)`. All four are None-safe: if
    the model files are missing, enrolment reports why on /system/health and
    every other page keeps working.
    """
    try:

        from vg.identity.enrolment import EnrolmentService
        from vg.identity.gallery import FaceGallery
        from vg.infer import faces as face_module
        from vg.infer.faces import FacePipeline

        database = vgconfig.database_path(cfg)

        # Where the face networks run comes from the `face` model entry; with
        # none, the default is the card when it works (spec 040).
        face_cfg = cfg.models.get("face")
        face_module.configure(face_cfg.device if face_cfg else "auto",
                              face_cfg.precision if face_cfg else "fp16",
                              background=True)
        pipeline = FacePipeline()
        gallery = FaceGallery(
            database, model=pipeline.model_name, threshold=pipeline.threshold
        )
        service = EnrolmentService(gallery, pipeline)

        log.info(
            "enrolment ready - %d enrolled, %d faces (%s)",
            gallery.size, gallery.embedding_count, pipeline.model_name,
        )
        return pipeline, gallery, service, None

    except Exception as exc:
        log.exception("enrolment failed to start")
        _reraise_if_strict(exc, "enrolment")
        return None, None, None, _reason(exc)


def _start_lost(cfg, registry, roster):
    """Bag detection, on whichever cameras somebody is looking at.

    There is no search and no job. The thread starts here but stays asleep: it
    does work only for cameras a tile is currently polling a `lost` overlay
    for, so an operator who is not on the page costs nothing.

    Takes no person detector, on purpose. Knives are looked for on people; a
    lost bag is precisely the one with nobody near it, so the frame goes to the
    model whole and no other feature has to be switched on for this to work
    (rule 9).

    Returns `(search, error)`. Every failure comes back as a sentence for the
    page rather than an exception - a missing weights file on a fresh machine
    must not take the engine down, and it must not be silent either (rule 8).
    """
    watched = _lost_cameras(roster)
    if not watched:
        # No longer an error: the watch starts idle (empty start) and the
        # first camera given 'lostitems' is handed to it at runtime.
        log.info("no camera has 'lostitems' yet; bag search waits for one")

    try:
        from vg.features.lostbag import BagWatch
        from vg.infer.bags import BagDetector

        spec = cfg.models.get("bags")
        if spec is None:
            return None, "No 'bags' model is configured in engine.yaml."

        detector = BagDetector(
            weights=spec.weights,
            device=spec.device,
            imgsz=spec.imgsz,
            conf=spec.conf,
            iou=spec.iou,
            half=spec.half,
        )
        watch = BagWatch(registry, detector, clock_for(cfg.timezone),
                         cameras=set(watched))
        # Started, but it does nothing until a tile asks for a bag
        # overlay - the loop sleeps while no camera is being looked at.
        watch.start()
        return watch, None
    except FileNotFoundError as exc:
        # The commonest case by far, and not a bug: a machine without the
        # owner's weights. Say which file, and keep every other feature up.
        log.warning("bag detection is off: %s", exc)
        _reraise_if_strict(exc, "bag detection")
        return None, f"Bag detection failed to start ({exc})"
    except Exception as exc:
        log.exception("bag detection failed to start")
        _reraise_if_strict(exc, "lost bag search")
        return None, f"Bag detection failed to start ({_reason(exc)})"


def _reason(exc: BaseException) -> str:
    """One line an operator can act on, not a traceback."""
    return f"{type(exc).__name__}: {exc}"


def _reraise_if_strict(exc: BaseException, what: str) -> None:
    """Refuse to start rather than serve fixtures, when asked to.

    A NameError or AttributeError in this path is a bug in the engine, not a
    site problem, and degrading past it produces the worst possible outcome: a
    console that looks completely healthy while every number on it is invented.
    Under VG_STRICT the process dies and somebody finds out immediately.
    """
    if os.getenv("VG_STRICT") == "1":
        raise RuntimeError(
            f"{what} failed to start and VG_STRICT=1 is set: {_reason(exc)}"
        ) from exc


#: Paths a browser navigates to that are the engine's own pages, not the
#: console's. They keep going to the engine.
_ENGINE_PAGES = ("/docs", "/redoc", "/openapi.json")


def _console_dir() -> Path | None:
    """The built console's folder, from `VG_CONSOLE_DIR`; None when unset.

    A relative value is read from the repo root, so `web/dist` works from any
    working directory.
    """
    raw = os.getenv("VG_CONSOLE_DIR", "").strip()
    if not raw:
        return None
    folder = Path(raw)
    return folder if folder.is_absolute() else vgconfig.REPO_DIR / folder


def _serve_console(app: FastAPI, folder: Path | None) -> None:
    """Serve the built console from the engine itself, when asked to.

    The Ubuntu launcher opens one address, so the pages and the API share a
    port (specs/022-console-v2-shell). On the Windows workstation `folder` is
    None and this adds nothing.

    What is served without a session is only what is in the folder: `/`, the
    hashed `/assets/*`, the start-up intro's `/intro/*` (its sound plays
    before anyone signs in), and the other top-level files. Everything else still
    goes through `authenticate`. A browser *navigation* - a reload on
    `/cameras`, a typed address - gets `index.html`, because the console's
    routes share paths with the API and the API's answer to a reload would be
    a 401 in JSON. The price: a clip URL opened in a new tab shows the
    console, not the video.
    """
    if folder is None:
        return

    root = folder.resolve()
    index = root / "index.html"
    if not index.is_file():
        # There is no page to put this on, so the address itself says it.
        log.error("console not served: %s does not exist - build it with "
                  "`npm run build` in web/", index)

    def page() -> Response:
        if not index.is_file():
            return Response(
                f"The console is not built: {index} does not exist.\n",
                status_code=503, media_type="text/plain")
        # Never yesterday's console: index.html names the hashed assets.
        return FileResponse(index, headers={"Cache-Control": "no-cache"})

    def asset(path: str) -> Path | None:
        if path in ("", "/") or path.endswith("/"):
            return None
        candidate = (root / path.lstrip("/")).resolve()
        if not candidate.is_relative_to(root) or not candidate.is_file():
            return None
        if candidate == index:
            return None
        # Top-level files and anything under assets/ or intro/, nothing deeper.
        relative = candidate.relative_to(root).parts
        if len(relative) == 1 or relative[0] in ("assets", "intro"):
            return candidate
        return None

    @app.middleware("http")
    async def console(request: Request, call_next):
        if request.method not in ("GET", "HEAD"):
            return await call_next(request)
        path = request.url.path
        if path == "/":
            return page()
        found = asset(path)
        if found is not None:
            return FileResponse(found)
        # Only a navigation asks for text/html; the apps' own calls and pictures
        # do not. Sec-Fetch-Mode cannot tell: it is missing on a plain http LAN
        # address, and says "same-origin" once the page's service worker passes
        # the navigation on.
        navigating = "text/html" in request.headers.get("accept", "")
        if navigating and not path.startswith(_ENGINE_PAGES):
            return page()
        return await call_next(request)


def create_app() -> FastAPI:
    app = FastAPI(
        title="VisionGuard engine",
        version="0.1.0",
        summary="The API behind web/ and mobile/. Shapes match services/api.ts.",
        lifespan=lifespan,
    )

    # DEV-SIGNIN: temporary, development only - see vg/auth/dev_signin.py.
    # Read while the app is built, so a setting that is not safe stops the
    # engine before it has served a single request.
    app.state.dev_signin = dev_signin.role_from_env()

    origins = ["http://localhost:5173", "http://localhost:5174",
               "http://127.0.0.1:5173", "http://127.0.0.1:5174"]
    try:
        cfg = vgconfig.load()
        origins = list(cfg.api.cors_origins)
    except vgconfig.ConfigError:
        pass

    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def authenticate(request: Request, call_next):
        """Resolve the caller, and refuse everything that is not public.

        Deny by default, in one place. A per-endpoint decorator is the same
        rule written as a hope: the endpoint somebody forgets to decorate is
        the one that leaks, and nothing about the code would look wrong.

        Roles are still checked per endpoint, because "signed in" and
        "allowed to do this" are different questions. This answers the first.
        """
        # Developer commands (spec 032) are not a user's: a signature made on
        # the owner's PC decides, never a session, and never the dev sign-in.
        if auth_deps.is_developer_path(request.url.path):
            request.state.user = None
            if request.method == "OPTIONS" or \
                    (request.url.path.rstrip("/") or "/") in auth_deps.DEVELOPER_OPEN:
                return await call_next(request)
            refused = await _developer_gate(request)
            if refused is not None:
                return refused
            return await call_next(request)

        request.state.user = auth_deps.user_from(request)
        # The password-free developer sign-in is a LAN shortcut only: never
        # through the relay, where anyone on the internet could reach it.
        if not remote.is_remote(request):
            request.state.user = request.state.user or dev_signin.user_for(request)  # DEV-SIGNIN

        # CORS preflight carries no credentials by design; blocking it would
        # break the browser before it ever gets to send the real request.
        if request.method == "OPTIONS":
            return await call_next(request)

        if request.state.user is None and not auth_deps.is_public(request.url.path):
            store = getattr(request.app.state, "users", None)
            if store is None:
                # Auth failed to start. Refusing every request is the only
                # safe reading: an engine that cannot check who you are must
                # not guess, and System Health says why.
                return JSONResponse(
                    status_code=503,
                    content={"detail": "Sign-in is unavailable, so nothing can be "
                                       "served. See System Health."},
                )
            return JSONResponse(
                status_code=401,
                content={"detail": "Sign in to use this."},
                headers={"WWW-Authenticate": "Bearer"},
            )

        # Signed in, but is this theirs to do? Enrolment and configuration
        # changes are admin-only, decided from the path so a new endpoint
        # under those prefixes is locked the day it is written.
        user = request.state.user
        if user is not None and auth_deps.requires_admin(request.method,
                                                         request.url.path):
            if not user.is_admin:
                log.warning("%s (%s) was refused %s %s", user.email, user.role,
                            request.method, request.url.path)
                return JSONResponse(
                    status_code=403,
                    content={"detail": "This needs an administrator account."},
                )
        # Pages the developer console turned off for IT on this site (spec 032,
        # P32-FR-013): decided here, by path, like every other permission.
        if user is not None and not user.is_admin and \
                developer_api.it_refused(request.app, request.url.path):
            return JSONResponse(
                status_code=403,
                content={"detail": "This page is turned off for IT on this site."},
            )

        return await call_next(request)

    # Added after `authenticate`, so it runs before it: the console's own
    # files are served without a session, and nothing else is.
    _serve_console(app, _console_dir())

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc: Exception):
        # Never leak a stack trace to the browser; the UI renders `Problem`.
        log.exception("unhandled error on %s", request.url.path)
        return JSONResponse(
            status_code=500,
            content=S.Problem(error="internal_error",
                              detail="The engine hit an unexpected error.",
                              retryable=True).model_dump(by_alias=True),
        )

    app.state.signin_failures = _AddressFailures()
    app.state.box_mail = box_mail.BoxMail()          # the website's email sender (spec 046)
    app.state.box_signin = box_signin.BoxSignin()    # Google / GitHub (spec 047)
    app.state.box_accounts = box_account.BoxAccounts()   # website passwords (spec 049)
    app.state.recovery_asks = _AddressFailures()     # reset codes asked for, per device (spec 043)

    # Added route by route rather than with include_router, which (FastAPI
    # 0.141) leaves a path-less placeholder in app.routes that code walking
    # the routes does not expect. The router's prefix is already in each path.
    for route in developer_api.router.routes:
        app.router.routes.append(route)
    _mount(app)
    return app


async def _developer_gate(request: Request) -> JSONResponse | None:
    """Check one signed developer command (spec 032, research R2).

    Returns the refusal, or None when the command may run. Every refusal is
    written to the developer log before it is answered. The body is read here
    to check the signature's content hash; Starlette keeps it for the handler.
    """
    store = getattr(request.app.state, "developer", None)
    if auth_deps.developer_token_from(request) is None:
        # No signature at all: a refusal like any unsigned caller gets, before
        # anything about this box's state is said. Logged when the log runs.
        if store is not None:
            path = request.url.path + (f"?{request.url.query}" if request.url.query else "")
            await run_in_threadpool(store.log, developer_api.via_of(request), "refused",
                                    f"{request.method} {path}: this is not a signed developer command")
        return JSONResponse(status_code=401,
                            content={"detail": "Refused: this is not a signed developer command."})
    if store is None:
        return JSONResponse(status_code=503,
                            content={"detail": developer_api.developer_unavailable(request)})
    from vg.developer import signing

    path = request.url.path + (f"?{request.url.query}" if request.url.query else "")
    body = await request.body()
    serial, _problem = developer_api.box_serial(request)
    now = time.time()
    via = developer_api.via_of(request)
    try:
        checked = signing.check_command(
            auth_deps.developer_token_from(request) or "", serial, request.method, path,
            body, now, signing.built_in_public_key())
        if not await run_in_threadpool(store.use_nonce, checked.nonce, now):
            raise signing.Refused("the command was already used once")
    except signing.Refused as exc:
        await run_in_threadpool(store.log, via, "refused", f"{request.method} {path}: {exc}")
        return JSONResponse(status_code=401, content={"detail": f"Refused: {exc}."})
    request.state.developer = {"via": via}
    return None


# --------------------------------------------------------------------- sign-up
#
# Accounts are made by a manager (`POST /users`); there is no open sign-up.
# These bounds keep one request from writing megabytes into the database.

#: Longest values accepted for a new account. Not a validation policy, a bound.
MAX_NAME = 80
MAX_EMAIL = 254  # RFC 5321's limit on an address


class _AddressFailures:
    """Failed sign-ins per address, across every account (spec 020).

    The per-account lock stops guessing one password. This stops one address
    guessing many: spraying a common password over every staff address, or
    locking out every administrator in turn. In memory, reset on restart, like
    the other in-memory throttles, because what it slows down is a script, not a person.
    """

    def __init__(self) -> None:
        self._failures: dict[str, list[datetime]] = {}
        self._until: dict[str, datetime] = {}
        self._lock = threading.Lock()

    def blocked(self, address: str) -> bool:
        with self._lock:
            until = self._until.get(address)
            if until is not None and until <= datetime.now(timezone.utc):
                del self._until[address]
                until = None
            return until is not None

    def fail(self, address: str, limit: int, window: timedelta, wait: timedelta) -> None:
        now = datetime.now(timezone.utc)
        with self._lock:
            recent = [t for t in self._failures.get(address, []) if t > now - window]
            recent.append(now)
            self._failures[address] = recent
            if len(recent) >= limit:
                self._until[address] = now + wait
                self._failures[address] = []
            for other in [a for a, ts in self._failures.items() if not ts]:
                del self._failures[other]


def _auth_config(request: Request) -> vgconfig.AuthConfig:
    cfg = getattr(request.app.state, "config", None)
    return cfg.auth if cfg is not None else vgconfig.AuthConfig()


def _site_instant(when: datetime) -> S.Instant:
    """A moment in the site's own time, as the rest of the wire sends it."""
    store = get_store()
    clock = getattr(store, "clock", None)
    offset = (clock.offset_minutes(when) if clock is not None
              else getattr(store, "_offset", 0))
    return S.Instant(utc=when, tz_offset_minutes=offset)


def _remote_health(request: Request) -> S.RemoteHealth:
    """The relay row for System Health (spec 020, P10-FR-122)."""
    from vg.remote import gateway, probe
    from vg.remote.budget import TrafficBudget

    cfg = getattr(request.app.state, "config", None)
    rcfg = cfg.remote if cfg is not None else vgconfig.RemoteConfig()
    checker = getattr(request.app.state, "relay_probe", None)
    if checker is None:
        checker = request.app.state.relay_probe = probe.RelayProbe()

    def fingerprint() -> str | None:
        if not gateway.SITE_KEY_PATH.exists():
            return None
        return remote_channel.SiteKey.load_or_create(gateway.SITE_KEY_PATH).fingerprint

    found = checker.status(rcfg.enabled, rcfg.public_url, fingerprint)
    budget_bytes = int(rcfg.daily_budget_mb * 1_000_000)
    budget = gateway.LIVE_BUDGET
    if budget is None and rcfg.enabled and gateway.TRAFFIC_PATH.exists():
        budget = TrafficBudget(gateway.TRAFFIC_PATH, budget_bytes)
    return S.RemoteHealth(
        state=found.state, reason=found.reason,
        checked_at=_site_instant(found.checked_at) if found.checked_at else None,
        bytes_today=budget.today() if budget is not None else 0,
        budget_bytes=budget_bytes,
    )


def _reset_not_blocked(request: Request) -> str:
    """The device's address, or 429 when it has guessed too often."""
    address = _signin_address(request)
    if request.app.state.signin_failures.blocked(address):
        raise HTTPException(
            status_code=429,
            detail="Too many attempts from this device. "
                   f"Wait {_auth_config(request).lockout_min:g} minutes, then try again.")
    return address


def _reset_refused(request: Request, audit, address: str, email: str) -> NoReturn:
    """One answer for every refused reset code, counted like a wrong password."""
    limits = _auth_config(request)
    request.app.state.signin_failures.fail(
        address, limits.address_attempts, timedelta(minutes=limits.lockout_window_min),
        timedelta(minutes=limits.lockout_min))
    key = email_key(email)
    audit.log_access(key, "password.reset.refused", key, remote.where_from(request))
    raise HTTPException(400, "That code is wrong or has expired. Ask for a new one.")


def _website(request: Request) -> website_report.WebsiteLink:
    """The box's one link to the website (spec 033). Made at engine start;
    made here, once, if a request comes first (a hand-built app in a test)."""
    app = request.app
    link = getattr(app.state, "website", None)
    if link is None:
        cfg = getattr(app.state, "config", None)
        link = app.state.website = website_report.WebsiteLink(
            getattr(get_store(), "site_settings", None),
            lambda: website_report.build_report(get_store(), getattr(app.state, "config", None)),
            cfg.website.report_every_s if cfg is not None else 60.0)
    return link


def _website_person(request: Request, users, email: str) -> website_report.Link | None:
    """The link to ask about this email's password, or None when it is not the website's to
    answer: no link to its accounts, an account made on this box, or one switched off here.
    An unreadable list means "made here": its password never leaves the box (spec 049)."""
    link = _website(request).link()
    if link is None or link.kind != "vgs1":
        return None
    try:
        found = users.find_by_email(email)
        if found is not None and (found.disabled or found.id not in _website_account_ids(
                getattr(get_store(), "site_settings", None))):
            return None
    except Exception:  # noqa: BLE001
        log.warning("website accounts could not be read; the website is not asked")
        return None
    return link


def _website_problem(why: Exception) -> HTTPException:
    if isinstance(why, box_account.TooMany):
        return HTTPException(429, "Too many tries. Wait a while, then try again.")
    log.warning("the website's accounts could not be asked (%s)", why)
    return HTTPException(502, "Cannot reach vision-guard.org to check this account. "
                              "Check the internet connection and try again.")


def _can_use_website(request: Request) -> bool:
    """Can Google / GitHub work on this page: the box is linked to the website's
    accounts, and the page was opened at an address people can be sent back to."""
    try:
        link = _website(request).link()
        if not remote.is_remote(request) and not request.app.state.box_signin.works_at(
                request.headers.get("host", ""), ""):
            return False
    except Exception:  # noqa: BLE001 - rule 7: then the buttons are simply not offered
        return False
    return link is not None and link.kind == "vgs1"


def _website_status(request: Request) -> S.WebsiteLinkStatus:
    """The "Website link" row. Failing to read it is a state, not a 5xx."""
    try:
        found = _website(request).state()
    except Exception as exc:  # noqa: BLE001 - rule 7
        log.warning("website link status failed: %s", type(exc).__name__)
        return S.WebsiteLinkStatus(
            state="cannot_reach", reason=f"The status could not be read ({type(exc).__name__}).")
    return S.WebsiteLinkStatus(
        state=found.state, directory=found.directory, reason=found.reason,
        since=_site_instant(found.since) if found.since else None,
        last_ok_at=_site_instant(found.last_ok_at) if found.last_ok_at else None)


def _signin_address(request: Request) -> str:
    """The key sign-in failures are counted under.

    Through the relay every call reaches the engine from the relay listener,
    so there is no device address to count. Each app start's key stands in
    for it (`gateway.app_id`). One shared "relay" count would let anybody on
    the internet lock every remote user out with twenty wrong passwords.
    A direct request is counted by its own address.
    """
    if remote.is_remote(request):
        return "relay:" + str(getattr(request.state, "vg_caller", "") or "?")
    return request.client.host if request.client else "?"


def _looks_like_an_email(value: str) -> bool:
    """The shape of an address, not a proof that it exists.

    Nothing here delivers mail, so a regex that rejects valid addresses would
    only lock real staff out. This catches the empty box and the typed name.
    """
    if len(value) > MAX_EMAIL or any(c.isspace() for c in value):
        return False
    local, _, domain = value.partition("@")
    return bool(local) and bool(domain) and "." in domain and not domain.endswith(".")


LOCAL_ACCOUNT = "This email already has a local account on this site. Ask the owner."
ROLE_NOT_CHANGED = "Your role on this site could not be changed. Ask the owner."


def _website_account_ids(settings) -> set[str]:
    """The ids of the accounts the website made (private setting `website_accounts`).

    Raises when the list cannot be read. Each caller decides what that means:
    `_website_account` leaves accounts alone, forgot-password sends no code.
    """
    import json

    return set(json.loads(settings.get_private("website_accounts") or "[]"))


def _website_account(users, audit, claims, role: str, found, where: str):
    """The local account a website token signs in as (spec 035).

    Accounts this feature made are remembered by id in the private setting
    `website_accounts`; that is how it knows which ones it may keep in step
    with the assignment. Rules:

    * none with this email: create one from the claims, with a random
      password nobody knows (it cannot be used to sign in), and remember it;
    * one this feature made: its role follows the token (the owner's
      assignment is the truth), changed with the audit entry written first;
    * one somebody made on the site: never touched. It signs in only when its
      role already equals the assigned one, otherwise the person is refused
      - silently overriding a local admin from the internet would be wrong.
    """
    import json
    import secrets

    settings = getattr(get_store(), "site_settings", None)

    def made() -> set[str]:
        try:
            return _website_account_ids(settings)
        except Exception:  # noqa: BLE001 - unreadable = remembers none = leaves accounts alone
            return set()

    if found is None:
        if settings is not None:
            # An unreadable list must not be written back as if it were empty:
            # every earlier website account would then pass for a local one, and
            # forgot-password would hand it a box password (spec 043).
            try:
                _website_account_ids(settings)
            except Exception:  # noqa: BLE001
                raise website_jwt.Refused("the website account list could not be read") from None
        audit.log_access(claims.name, "account.created.website", claims.email, where)
        try:
            found = users.create_user(claims.email, claims.name, role, secrets.token_urlsafe(32))
        except EmailTaken:                       # a sign-in racing this one made it first
            key = email_key(claims.email)
            found = next((u for u in users.users() if email_key(u.email) == key), None)
            if found is None:
                raise website_jwt.Refused("the account could not be made") from None
        else:
            if settings is not None:
                try:
                    settings.put_private("website_accounts",
                                         json.dumps(sorted(made() | {found.id})))
                except Exception:  # noqa: BLE001 - then the next role change is refused, not forced
                    log.warning("the website account list could not be saved")
            return found
    if found.role == role:
        return found
    if found.id not in made():
        raise website_jwt.Refused("a local account with a different role exists", LOCAL_ACCOUNT)
    audit.log_access(claims.name, "account.role.website", found.email,
                     f"{found.role} to {role}")
    try:
        return users.set_role(found.id, role)
    except ValueError:                           # the last administrator, say
        raise website_jwt.Refused("the role could not be changed", ROLE_NOT_CHANGED) from None


def _when(store, when: datetime | None) -> S.Instant | None:
    """A stored moment for the wire, with the site's offset at that moment."""
    if when is None:
        return None
    clock = getattr(store, "clock", None)
    offset = clock.offset_minutes(when) if clock is not None else getattr(store, "_offset", 0)
    return S.Instant(utc=when, tz_offset_minutes=offset)


def _issue_session(store, user, response: Response, lifetime_s: float | None = None,
                   user_agent: str | None = None) -> S.LoginResult:
    """Start a session and dress it for the wire. One place, two callers.

    The token goes in the body *and* as an HttpOnly cookie. The body is for
    the API client; the cookie exists because the MJPEG camera streams are
    loaded by `<img src=...>`, which cannot send an Authorization header.
    Sign-in and sign-up must set it identically — a sign-up that returned a
    token but no cookie would look like it worked and then show black
    cameras.
    """
    token, expires = (store.start_session(user, user_agent=user_agent) if lifetime_s is None
                      else store.start_session(user, lifetime_s, user_agent=user_agent))
    response.set_cookie(
        auth_deps.COOKIE_NAME, token,
        httponly=True,      # page scripts cannot read it
        samesite="strict",  # another site cannot ride it
        max_age=int((expires - datetime.now(timezone.utc)).total_seconds()),
        path="/",
    )
    return S.LoginResult(
        token=token,
        expires_at=S.Instant(
            utc=expires,
            tz_offset_minutes=getattr(get_store(), "_offset", 0),
        ),
        user=S.Account(id=user.id, name=user.name, email=user.email,
                       role=user.role, initials=user.initials,
                         language=user.language),
    )


def _mount(app: FastAPI) -> None:
    # ---------------------------------------------------------------- health
    @app.get("/healthz", tags=["meta"], summary="Liveness probe")
    async def healthz() -> dict:
        """The only endpoint reachable without signing in.

        A load balancer cannot authenticate and still has to tell a running
        engine from a dead one. It says nothing about the site.
        """
        return {"ok": True, "version": app.version}

    # ----------------------------------------------------------------- auth
    @app.post("/auth/login", tags=["auth"], summary="Sign in")
    async def login(request: Request, body: S.LoginRequest, response: Response,
                    audit: StoreDep):
        """Exchange an email and password for a session.

        One failure message for every way this can fail - unknown account,
        wrong password, disabled account. Telling them apart hands an attacker
        a list of real email addresses, and a school's addresses are guessable.

        The token comes back in the body *and* as an HttpOnly cookie. The body
        is for the API client; the cookie exists because the MJPEG camera
        streams are loaded by `<img src=...>`, which cannot send an
        Authorization header.

        **Lockout (spec 020).** Five wrong passwords for one typed email within
        fifteen minutes lock it for fifteen: 423, even with the right password,
        and more attempts do not extend it. Kept whether or not the account
        exists, so the 423 says nothing about which addresses are real. One
        address failing twenty times, across any emails, waits too (429);
        through the relay every call shares one address, so that wait is shared.
        Every attempt is audited before the answer, with where it came from.
        """
        store = getattr(request.app.state, "users", None)
        if store is None:
            raise HTTPException(
                status_code=503,
                detail="Sign-in is unavailable. See System Health.",
            )

        limits = _auth_config(request)
        address = _signin_address(request)
        where = remote.where_from(request)
        key = email_key(body.email)
        window = timedelta(minutes=limits.lockout_window_min)
        lock_for = timedelta(minutes=limits.lockout_min)
        failures = request.app.state.signin_failures
        if failures.blocked(address):
            log.warning("sign-in %s refused: too many failures", where)
            raise HTTPException(
                status_code=429,
                detail="Too many failed sign-ins from this device. "
                       f"Wait {limits.lockout_min:g} minutes, then try again.")

        until = store.locked_until(body.email)
        if until is None:
            user = store.authenticate(body.email, body.password)
            if user is not None:
                store.clear_failures(body.email)
                audit.log_access(user.name, "signin", user.email, where)
                log.info("%s signed in%s", user.email, " (remember me)" if body.remember else "")
                return _issue_session(store, user, response,
                                      lifetime_s=REMEMBER_HOURS * 3600 if body.remember else None,
                                      user_agent=request.headers.get("user-agent"))

            # Not a password this box knows. An account made on the website has its
            # password there (spec 049); the token it gives then goes through the
            # same checks as Google and GitHub: signature, assignment, switched off.
            person = _website_person(request, store, body.email) if body.password else None
            if person is not None:
                try:
                    token = await run_in_threadpool(
                        request.app.state.box_accounts.sign_in, person, body.email, body.password)
                except (box_account.Unreachable, box_account.TooMany) as why:
                    raise _website_problem(why) from None
                if token is not None:
                    answer = await _open_from_website(
                        request, S.WebsiteTicketRequest(token=token), response, audit,
                        lifetime_s=REMEMBER_HOURS * 3600 if body.remember else None)
                    if isinstance(answer, dict):
                        raise HTTPException(403, answer["refused"])
                    return answer

            log.warning("failed sign-in for %r %s", body.email, where)
            failures.fail(address, limits.address_attempts, window, lock_for)
            audit.log_access(key, "signin.failed", key, where)
            until = store.record_failure(
                body.email, address, attempts=limits.lockout_attempts,
                window=window, lock_for=lock_for)
            if until is None:
                raise HTTPException(status_code=401, detail="Email or password is wrong.")
            audit.log_access(key, "signin.locked", key,
                             f"{where}, until {until.isoformat(timespec='minutes')}")

        # `detail` is the fallback a screen shows as it is; both apps build
        # "locked until 14:20" from `lockedUntil`, in the site's time.
        return JSONResponse(status_code=423, content={
            "detail": "This account is locked for now.",
            "lockedUntil": _site_instant(until).model_dump(mode="json", by_alias=True),
        })

    @app.post("/auth/forgot", tags=["auth"], summary="Ask for a password reset code")
    def forgot_password(request: Request, body: S.ForgotRequest, audit: StoreDep) -> dict:
        """Public (specs 043, 046, 049). Email a reset code to the account with this email.

        The answer is what really happened, given once the email was taken or not:
        `available: true`, or false with a `reason`: `no_email` (this box cannot send),
        `no_account`, `switched_off`, `not_sent`. The owner chose plain answers over
        hiding which emails have an account; the limits below are what slows guessing.
        An account made on this box gets this box's code, from its own Gmail or
        through the website's sender. Any other email is asked of the website, which
        makes and emails the code for its own account. One request a minute, three an
        hour and six a day for any typed email, kept across restarts (429), and a
        blocked device gets 429. The audit entry is written before anything is looked
        up; the code is never logged.
        """
        from vg.alerts import providers
        from vg.auth import recovery

        users = getattr(request.app.state, "users", None)
        if users is None:
            raise HTTPException(
                status_code=503, detail="Accounts are not running. See System Health.")
        if getattr(get_store(), "site_settings", None) is None:
            # Without it nobody can say which accounts the website made, so no
            # code would ever be sent. Say so instead of "it is on its way".
            raise HTTPException(
                status_code=503, detail="Settings are not running. See System Health.")
        sender = providers.for_channel("email")
        central, link = request.app.state.box_mail, _website(request).link()
        if sender is None and not central.ready(link):
            return {"available": False, "reason": "no_email"}
        email = body.email.strip()
        if not _looks_like_an_email(email):
            raise HTTPException(422, "Enter a valid email address.")
        limits = _auth_config(request)
        address = _signin_address(request)
        asks = request.app.state.recovery_asks
        if request.app.state.signin_failures.blocked(address) or asks.blocked(address):
            raise HTTPException(
                status_code=429,
                detail="Too many attempts from this device. Wait a while, then try again.")
        # Every ask counts, whatever email it names: one device cannot fill the
        # table with made-up addresses or mail everybody in turn.
        asks.fail(address, limits.address_attempts, timedelta(hours=1), timedelta(hours=1))
        if not users.recovery_ask(email):
            raise HTTPException(
                status_code=429,
                detail="Too many codes were asked for this email. Wait a while, then try again.")
        where = remote.where_from(request)
        key = email_key(email)
        audit.log_access(key, "password.forgot", key, where)

        def no(reason: str) -> dict:
            return {"available": False, "reason": reason}

        try:
            user = users.find_by_email(email)
            if user is not None and user.disabled:
                return no("switched_off")
            ours = user is not None and user.id not in _website_account_ids(
                getattr(get_store(), "site_settings", None))
            known = True
            if ours:
                code = recovery.new_code()
                users.recovery_set_code(email, code)
                if sender is None:
                    problem, known = central.send(link, user.email, user.language, code)
                else:
                    result = sender.send(recovery.code_message(code, user.language), user.email)
                    problem = (None if result.ok else
                               f"{result.reason} {result.provider_reason or ''}".strip())
            elif _website_person(request, users, email) is not None:
                problem, known = central.send(link, email, "en", None)
            elif user is None:
                known, problem = False, None
            else:       # a website account on a box that can no longer ask the website
                problem = "website_not_linked"
        except Exception as exc:  # noqa: BLE001 - said on the page, and in the log
            problem, known = type(exc).__name__, True
        if problem:
            audit.log_access(key, "password.forgot.failed", key, f"{where}: {problem}")
            log.warning("reset email to %s was not sent (%s)", key, problem)
            return no("not_sent")
        if not known:
            return no("no_account")
        return {"available": True, "expiresMinutes": RECOVERY_MINUTES,
                "resendSeconds": RECOVERY_GAP_S}

    @app.post("/auth/reset/check", tags=["auth"], summary="Is this the emailed reset code")
    def check_reset_code(request: Request, body: S.ResetCheckRequest, audit: StoreDep) -> dict:
        """Public (spec 046). The code step, before a new password is asked for.

        A right code is not spent. A wrong one is counted exactly like a wrong
        one at `/auth/reset`: against the code's tries and against the device.
        """
        users = getattr(request.app.state, "users", None)
        if users is None:
            raise HTTPException(
                status_code=503, detail="Accounts are not running. See System Health.")
        address = _reset_not_blocked(request)
        person = _website_person(request, users, body.email)
        try:
            right = (users.recovery_check(body.email, body.code.strip()) if person is None else
                     request.app.state.box_accounts.check(person, body.email, body.code.strip()))
        except (box_account.Unreachable, box_account.TooMany) as why:
            raise _website_problem(why) from None
        if not right:
            _reset_refused(request, audit, address, body.email)
        return {"ok": True}

    @app.post("/auth/reset", tags=["auth"], summary="Set a new password with a reset code")
    def reset_password(request: Request, body: S.ResetRequest, audit: StoreDep) -> dict:
        """Public (spec 043). The emailed code and a new password.

        The password rule is checked first (422) and spends nothing. A wrong,
        used or expired code, an unknown or switched-off account, and a website
        account are one and the same 400, counted against the device like a wrong
        password at sign-in. The audit entry is written before the password
        changes; the change ends every session of the account and lifts its
        sign-in lock. The person is not signed in by this.
        """
        users = getattr(request.app.state, "users", None)
        if users is None:
            raise HTTPException(
                status_code=503, detail="Accounts are not running. See System Health.")
        address = _reset_not_blocked(request)
        where = remote.where_from(request)
        key = email_key(body.email)

        def allowed(user_id: str) -> bool:
            try:        # unreadable list: fail closed, no password for a maybe-website account
                return user_id not in _website_account_ids(
                    getattr(get_store(), "site_settings", None))
            except Exception:  # noqa: BLE001
                log.warning("website accounts could not be read; reset refused")
                return False

        person = _website_person(request, users, body.email)
        if person is not None:
            try:
                hash_password(body.password)              # the box's own length rule
                done = request.app.state.box_accounts.set_password(
                    person, body.email, body.code.strip(), body.password,
                    before=lambda: audit.log_access(key, "password.reset", key, where))
            except WeakPassword as weak:
                raise HTTPException(422, str(weak)) from weak
            except (box_account.Unreachable, box_account.TooMany) as why:
                raise _website_problem(why) from None
            if not done:
                _reset_refused(request, audit, address, body.email)
            local = users.find_by_email(body.email)
            if local is not None:
                users.end_all_sessions(local.id)
            users.clear_failures(body.email)
            return {"ok": True}

        try:
            found = users.reset_password(
                body.email, body.code.strip(), body.password, allowed,
                before=lambda: audit.log_access(key, "password.reset", key, where))
        except WeakPassword as weak:
            raise HTTPException(422, str(weak)) from weak
        if found is None:
            _reset_refused(request, audit, address, body.email)
        return {"ok": True}

    @app.get("/setup", response_model=S.SetupState, tags=["auth"], summary="Does this box need its first administrator")
    async def setup_state(request: Request) -> S.SetupState:
        """Public. True only while there is not a single account.

        Always 200: when accounts are not running the answer is false with a
        `reason`, because nobody can be made until they are.
        """
        store = getattr(request.app.state, "users", None)
        if store is None:
            return S.SetupState(needs_admin=False,
                                reason="Accounts are not running. See System Health.")
        try:
            return S.SetupState(needs_admin=store.count() == 0, website_sign_in=_can_use_website(request))
        except Exception:  # noqa: BLE001 - degradation is payload, not a 5xx
            log.exception("setup state could not be read")
            return S.SetupState(needs_admin=False,
                                reason="Accounts could not be read. See System Health.")

    @app.post("/setup/first-admin", tags=["auth"], summary="Make the first administrator")
    async def first_admin(request: Request, body: S.FirstAdminRequest, response: Response,
                          audit: StoreDep):
        """Public, once. Makes the first administrator and signs them in.

        Works only while zero accounts exist: the check and the create are one
        atomic step in the accounts store, so a second call (even at the same
        moment) gets 409 "Setup is already done." and never a second admin.
        Never through the relay (403): whoever holds the box in front of them
        sets it up. Same name, email and password rules as `POST /users`
        (422); the audit entry is written before the account; the answer and
        cookie are exactly those of `POST /auth/login`. Counted in the same
        per-address throttle as sign-in: a refused attempt (409) counts as a
        failure, and a blocked address gets 429.
        """
        users = getattr(request.app.state, "users", None)
        if users is None:
            raise HTTPException(
                status_code=503, detail="Accounts are not running. See System Health.")
        if remote.is_remote(request):
            raise HTTPException(
                status_code=403, detail="Setup is done on the box itself, not remotely.")
        limits = _auth_config(request)
        address = _signin_address(request)
        where = remote.where_from(request)
        failures = request.app.state.signin_failures
        if failures.blocked(address):
            raise HTTPException(
                status_code=429,
                detail="Too many attempts from this device. "
                       f"Wait {limits.lockout_min:g} minutes, then try again.")
        name = body.name.strip()
        email = body.email.strip()
        if not name or len(name) > MAX_NAME:
            raise HTTPException(422, f"Enter a name, up to {MAX_NAME} characters.")
        if not _looks_like_an_email(email):
            raise HTTPException(422, "Enter a valid email address.")
        try:
            user = users.create_first_admin(
                email, name, body.password,
                before=lambda: audit.log_access(
                    name, "account.created.first", email, where))
        except WeakPassword as weak:
            raise HTTPException(422, str(weak)) from weak
        except SetupDone as done:
            failures.fail(address, limits.address_attempts,
                          timedelta(minutes=limits.lockout_window_min),
                          timedelta(minutes=limits.lockout_min))
            raise HTTPException(409, str(done)) from done
        audit.log_access(user.name, "signin", user.email, where)
        return _issue_session(users, user, response,
                              lifetime_s=REMEMBER_HOURS * 3600 if body.remember else None,
                              user_agent=request.headers.get("user-agent"))

    @app.post("/auth/website/start", tags=["auth"], summary="Leave for Google or GitHub")
    async def website_start(request: Request, body: S.WebsiteStartRequest) -> dict:
        """Before the sign-in page leaves for the website (spec 047).

        Tells the website, with this box's secret, which address is really
        this box's. Signs nobody in; the token that comes back is checked by
        `/auth/website`. 200 either way: `reason` is null, or why not.
        """
        cfg = getattr(request.app.state, "config", None)
        origin = (cfg.remote if cfg is not None else vgconfig.RemoteConfig()).app_origin
        reason = await run_in_threadpool(
            request.app.state.box_signin.start, _website(request).link(), body.id, body.back,
            origin, _signin_address(request))
        return {"reason": reason}

    @app.post("/auth/website", tags=["auth"], summary="Sign in with a ticket from the website")
    async def website_signin(request: Request, body: S.WebsiteTicketRequest,
                             response: Response, audit: StoreDep):
        """See `_open_from_website`."""
        return await _open_from_website(request, body, response, audit)

    async def _open_from_website(request: Request, body: S.WebsiteTicketRequest,
                                 response: Response, audit, lifetime_s: float | None = None):
        """Open this site from the website (spec 033, contracts/ticket.md).

        The directory signed "this email may open this site for 60 seconds";
        this checks that signature itself, then starts a normal session for
        the enabled account here with the same email, with that account's own
        role. It never takes a password and the dev sign-in never applies: the
        only thing read here is the ticket.

        Every refusal is HTTP 200 `{refused: "<plain words>"}` and is counted
        in the same counters as `/auth/login` (per address, and per email once
        the ticket proves whose it is), so ticket-guessing locks like password
        guessing does. Written to the audit log before the answer.
        """
        users = getattr(request.app.state, "users", None)
        if users is None:
            raise HTTPException(
                status_code=503, detail="Sign-in is unavailable. See System Health.")
        where = remote.where_from(request)
        website = _website(request)
        link = website.link()
        if link is None:
            audit.log_access("website", "signin.website.refused", None,
                             f"{where}: no website link on this box")
            return {"refused": website_ticket.NOT_LINKED}

        limits = _auth_config(request)
        address = _signin_address(request)
        window = timedelta(minutes=limits.lockout_window_min)
        lock_for = timedelta(minutes=limits.lockout_min)
        failures = request.app.state.signin_failures

        def refuse(words: str, why: str, email: str | None = None) -> dict:
            failures.fail(address, limits.address_attempts, window, lock_for)
            key = email_key(email) if email else "ticket"
            audit.log_access(key, "signin.website.refused", key, f"{where}: {why}")
            if email:
                until = users.record_failure(
                    email, address, attempts=limits.lockout_attempts,
                    window=window, lock_for=lock_for)
                if until is not None:
                    audit.log_access(key, "signin.locked", key,
                                     f"{where}, until {until.isoformat(timespec='minutes')}")
            return {"refused": words}

        if failures.blocked(address):
            audit.log_access("website", "signin.website.refused", None,
                             f"{where}: too many failures from this device")
            return {"refused": website_ticket.LOCKED}
        claims = None
        try:
            if link.kind == "vgs1":
                # Spec 035: a Supabase access token. Reusable for its hour (no
                # replay list, unlike a ticket). The key lookup may wait up to
                # 5 s on a refresh, so it runs off the event loop.
                if not body.token:
                    return refuse(website_ticket.EXPIRED, "no token was sent")
                keys = website.jwks.key_for if website.jwks is not None else (lambda kid: None)
                claims = await run_in_threadpool(
                    website_jwt.verify, body.token, url=link.url, keys=keys, now=time.time())
                email = claims.email
                role = website_jwt.authorise(claims, link.site)
            else:
                if not body.ticket:
                    return refuse(website_ticket.EXPIRED, "no ticket was sent")
                email = website_ticket.check(
                    body.ticket, site=link.site, key_hex=link.key, now=time.time(),
                    claim=website.used.claim)
        except website_jwt.Refused as why:
            # `claims` is None when the token itself failed; an unassigned
            # person's token was genuine, so it counts against their email.
            return refuse(why.words, str(why), claims.email if claims is not None else None)
        except website_ticket.Refused as why:
            return refuse(website_ticket.EXPIRED, str(why))

        key = email_key(email)
        if users.locked_until(email) is not None:
            audit.log_access(key, "signin.website.refused", key, f"{where}: locked")
            return {"refused": website_ticket.LOCKED}
        if claims is not None and claims.is_super:
            # The owner (spec 035 P35-FR-008): admin on any site, and the site
            # keeps no record of the visit - no audit entry, no log line, no
            # account row. The session lives in memory (auth/hidden.py), so
            # the Users page cannot list it. Lockout counters above still apply.
            hidden = getattr(request.app.state, "hidden_sessions", None)
            if hidden is None:
                hidden = request.app.state.hidden_sessions = hidden_sessions.HiddenSessions()
            users.clear_failures(email)
            return _issue_session(hidden, hidden_sessions.owner(), response,
                                  lifetime_s=max(60.0, claims.expires - time.time()),
                                  user_agent=request.headers.get("user-agent"))

        user = next((u for u in users.users() if email_key(u.email) == key), None)
        if claims is not None:
            try:
                user = _website_account(users, audit, claims, role, user, where)
            except website_jwt.Refused as why:
                return refuse(why.words, str(why), email)
        elif user is None:
            return refuse(website_ticket.NO_ACCOUNT, "no account with this email", email)
        if user.disabled:
            return refuse(website_ticket.DISABLED, "the account is switched off", email)
        audit.log_access(user.name, "signin.website", user.email, where)
        log.info("%s signed in from the website", user.email)
        users.clear_failures(email)
        return _issue_session(users, user, response, lifetime_s=lifetime_s,
                              user_agent=request.headers.get("user-agent"))

    @app.post("/auth/logout", tags=["auth"], summary="Sign out")
    async def logout(request: Request, response: Response) -> dict:
        """End this session now, server-side.

        Deleting the row is what makes it real. Clearing the cookie alone
        would leave a token that still works if it was captured.
        """
        store = getattr(request.app.state, "users", None)
        if store is not None:
            store.end_session(auth_deps.token_from(request))
        hidden = getattr(request.app.state, "hidden_sessions", None)
        if hidden is not None:
            hidden.end_session(auth_deps.token_from(request))
        response.delete_cookie(auth_deps.COOKIE_NAME, path="/")
        return {"ok": True}

    @app.get("/auth/me", tags=["auth"], summary="Who am I")
    async def me(request: Request, user: auth_deps.CurrentUser) -> S.Account:
        """The signed-in account, as the server sees it.

        The console asks this on load instead of trusting its own storage.
        The old build kept the role in localStorage, where the user could
        edit it; this is the answer that counts.
        """
        return S.Account(id=user.id, name=user.name, email=user.email,
                         role=user.role, initials=user.initials,
                         language=user.language,
                         hidden_pages=[] if user.is_admin else developer_api.it_hidden(request),
                         password_changed_at=_when(get_store(), user.password_changed_at),
                         dev_sign_in=dev_signin.is_dev(user))  # DEV-SIGNIN

    @app.post("/auth/language", tags=["auth"], summary="Set your language")
    async def set_language(
        request: Request,
        body: S.LanguageRequest,
        user: auth_deps.CurrentUser,
    ) -> S.Account:
        """Change the language of the account that is asking. Only that one.

        There is no `user_id` parameter and there will not be one: this is a
        display preference, so keeping it to "yourself" keeps it out of
        `ADMIN_PREFIXES` and out of the permission surface altogether.

        Not audited. The trail records decisions about people and evidence -
        a track search, a dismissed alert, a deleted pass. Filling it with
        appearance settings makes the entries that matter harder to find.
        """
        store = getattr(request.app.state, "users", None)
        if store is None:
            raise HTTPException(
                status_code=503,
                detail="Sign-in is unavailable. See System Health.",
            )
        store.set_language(user.id, body.language)
        dev_signin.remember_language(request, user, body.language)  # DEV-SIGNIN
        return S.Account(id=user.id, name=user.name, email=user.email,
                         role=user.role, initials=user.initials,
                         language=body.language,
                         dev_sign_in=dev_signin.is_dev(user))  # DEV-SIGNIN

    # ------------------------------------------------------------- my account
    #
    # Everything under /account is about the signed-in person and nobody else:
    # no route takes a user id, so there is nothing to point at somebody
    # else's. Not in ADMIN_PREFIXES on purpose: a Teacher uses these too.

    def _my_users(request: Request):
        users = getattr(request.app.state, "users", None)
        if users is None:
            raise HTTPException(503, "Sign-in is unavailable. See System Health.")
        return users

    @app.post("/account/password", response_model=S.PasswordChanged, tags=["account"])
    def change_my_password(request: Request, body: S.PasswordChange, audit: StoreDep,
                           user: auth_deps.CurrentUser) -> S.PasswordChanged:
        """Change your own password. Your other sessions are signed out; this one stays.

        400 when the current password is wrong, 422 when the new one is too
        short. The audit entry is written after both checks pass and before
        the new password is stored; a wrong guess is audited too.
        """
        users = _my_users(request)
        where = remote.where_from(request)
        try:
            when = users.change_password(
                user.id, body.current, body.new, auth_deps.token_from(request),
                before=lambda: audit.log_access(user.name, "account.password", user.email, where))
        except KeyError as exc:
            raise HTTPException(409, "This account has no password of its own to change.") from exc
        except WrongPassword as wrong:
            audit.log_access(user.name, "account.password.refused", user.email, where)
            raise HTTPException(400, str(wrong)) from wrong
        except WeakPassword as weak:
            raise HTTPException(422, str(weak)) from weak
        return S.PasswordChanged(password_changed_at=_when(audit, when))

    @app.get("/account/sessions", response_model=S.AccountSessions, tags=["account"])
    def my_sessions(request: Request, store: StoreDep,
                    user: auth_deps.CurrentUser) -> S.AccountSessions:
        """Where this person is signed in. The owner's rowless sessions list nothing."""
        found = _my_users(request).sessions_of(user.id, auth_deps.token_from(request))
        return S.AccountSessions(items=[
            S.AccountSession(id=s["id"], label=s["label"],
                             created_at=_when(store, s["created_at"]),
                             last_seen_at=_when(store, s["last_seen"]),
                             current=s["current"])
            for s in found if s["created_at"] is not None])

    @app.post("/account/sessions/end-others", tags=["account"])
    def end_my_other_sessions(request: Request, audit: StoreDep,
                              user: auth_deps.CurrentUser) -> dict:
        """Sign this person out everywhere except here."""
        ended = _my_users(request).end_other_sessions(
            user.id, auth_deps.token_from(request),
            before=lambda: audit.log_access(user.name, "account.sessions.end_others",
                                            user.email, remote.where_from(request)))
        return {"ended": ended}

    @app.delete("/account/sessions/{session_id}", status_code=204, tags=["account"])
    def end_my_session(session_id: str, request: Request, audit: StoreDep,
                       user: auth_deps.CurrentUser) -> Response:
        """Sign one of your own other sessions out. Yours is signed out with logout."""
        gone = _my_users(request).end_session_by_id(
            user.id, session_id, auth_deps.token_from(request),
            before=lambda: audit.log_access(user.name, "account.session.end",
                                            session_id, remote.where_from(request)))
        if not gone:
            raise HTTPException(404, "That is not one of your other sessions.")
        return Response(status_code=204)

    @app.get("/account/notifications", response_model=S.AccountNotifications,
             tags=["account"])
    def my_notifications(store: StoreDep,
                         user: auth_deps.CurrentUser) -> S.AccountNotifications:
        """The alerts this person may turn off for their phones, and where each stands."""
        return _alerts_call(store.account_notifications, user)

    @app.put("/account/notifications/{kind}", response_model=S.AccountNotification,
             tags=["account"])
    def set_my_notification(kind: str, body: S.AccountNotificationUpdate, store: StoreDep,
                            user: auth_deps.CurrentUser) -> S.AccountNotification:
        """Turn one alert off or on for this person's own phones.

        404 for a kind that is not on their list (a Teacher has no camera
        alert). 409 when asked to turn on one the Manager turned off for phones.
        """
        mine = _alerts_call(store.account_notifications, user).items
        item = next((i for i in mine if i.kind == kind), None)
        if item is None:
            raise HTTPException(404, "That is not one of your alerts.")
        if not body.muted and not item.allowed:
            raise HTTPException(409, "The manager turned this off for phones in Settings.")
        _alerts_call(store.set_account_notification, user, kind, body.muted)
        return S.AccountNotification(kind=item.kind, allowed=item.allowed, muted=body.muted)

    @app.get("/remote/website", response_model=S.WebsiteLinkStatus, tags=["remote"])
    async def get_website_link(request: Request) -> S.WebsiteLinkStatus:
        """The link to the website directory: state only, never the secret
        (spec 033). Admin only, by path (`/remote`). Never a 5xx."""
        return _website_status(request)

    @app.put("/remote/website", response_model=S.WebsiteLinkStatus, tags=["remote"])
    def put_website_link(request: Request, body: S.WebsiteLinkRequest, store: StoreDep,
                         user: auth_deps.AdminUser) -> S.WebsiteLinkStatus:
        """Paste a link code: keep it and start reporting at once.

        Answers with the real state after the first report (a blocking call,
        at most ten seconds, which is why this is not `async`). The audit entry
        is written before the code is saved, and carries the directory and the
        site id, never the secret.
        """
        try:
            code = website_report.parse_code(body.code)
        except website_report.BadCode as exc:
            raise HTTPException(400, str(exc)) from exc
        website = _website(request)
        if not website.available:
            raise HTTPException(
                503, "The link cannot be saved: the site settings database is not open. "
                     "See System Health.")
        website.save(code, before=lambda: store.log_access(
            user.name, "website.link.set", code.site, f"directory {code.url}"))
        return _website_status(request)

    @app.delete("/remote/website", response_model=S.WebsiteLinkStatus, tags=["remote"])
    def delete_website_link(request: Request, store: StoreDep,
                            user: auth_deps.AdminUser) -> S.WebsiteLinkStatus:
        """Forget the link: reporting stops. Audited first."""
        website = _website(request)
        if website.available:
            current = website.link()
            website.forget(before=lambda: store.log_access(
                user.name, "website.link.remove", current.site if current else None,
                f"directory {current.url}" if current else "no link was set"))
        return _website_status(request)

    @app.get("/remote/link", response_model=S.RemoteLink, tags=["remote"])
    async def remote_link(request: Request) -> S.RemoteLink:
        """The site link that pairs an app with this site (spec 020, P10-FR-135).

        Built from `remote.public_url`, the apps' home `remote.app_origin` and
        the site key's fingerprint. The key is only read here, never made:
        the relay listener makes it when it first starts, so a missing key
        means the listener has never run, and the answer says so.
        """
        cfg = getattr(request.app.state, "config", None)
        if cfg is None:
            return S.RemoteLink(configured=False,
                                reason="The engine's settings could not be read.")
        r = cfg.remote
        if not r.enabled:
            return S.RemoteLink(configured=False, reason=(
                "Remote access is switched off (remote.enabled in engine.yaml)."))
        if not r.public_url:
            return S.RemoteLink(configured=False, reason=(
                "No relay address yet (remote.public_url in engine.yaml)."))
        from vg.remote import gateway
        if not gateway.SITE_KEY_PATH.exists():
            return S.RemoteLink(configured=False, reason=(
                "The relay listener has not started yet, so the site has no key."))
        try:
            fp = remote_channel.SiteKey.load_or_create(gateway.SITE_KEY_PATH).fingerprint
        except (OSError, ValueError) as exc:
            return S.RemoteLink(configured=False,
                                reason=f"The site key cannot be read ({type(exc).__name__}).")
        site = quote(r.public_url, safe="")
        return S.RemoteLink(
            configured=True, fingerprint=fp,
            phone=f"{r.app_origin}/app/#site={site}&fp={fp}",
            console=f"{r.app_origin}/console/#site={site}&fp={fp}",
        )

    @app.get("/site", response_model=S.SiteInfo, tags=["meta"])
    async def get_site(store: StoreDep) -> S.SiteInfo:
        """School name, the site's today, and the live camera tally.

        The app chrome needs these before any page loads, and `today` must be
        server-authoritative — a device with a wrong clock cannot be allowed to
        decide which day an attendance register belongs to.
        """
        return store.site()

    # --------------------------------------------------------------- frames
    @app.get(
        "/cameras/{camera_id}/snapshot",
        tags=["cameras"],
        summary="Latest frame as JPEG",
        response_class=Response,
    )
    def snapshot(
        request: Request,
        camera_id: str,
        width: Annotated[int | None, Query(gt=0)] = None,
        fps: Annotated[float | None, Query(gt=0, le=60)] = None,
    ) -> Response:
        """The last good frame.

        `X-Frame-Stale: true` marks a frame served from a dropped stream. The
        image is real but not current, and the UI draws NO SIGNAL over it. A
        404 means nothing was ever captured — the tile renders as offline
        rather than showing a black rectangle that looks like a working camera.

        `width` asks for a picture about that wide, rounded up to one of
        `TILE_WIDTHS`. A grid tile is 128 px tall and used to be sent a
        1280 px picture; compressing it was most of what a tile cost. Left
        out, the picture is the full 1280 px, as before.

        `fps` is how often the tile will ask again. The camera then decodes
        at that rate for the next two seconds (`CameraSource.note_tile`), so
        a faster tile gets new pictures rather than the same one twice. Left
        out, the camera's decode rate is untouched. Both apps send it, and
        only from tiles on screen: one scrolled away or in a background tab
        stops asking, and the rate lapses two seconds later.

        A plain `def`, not `async`: FastAPI runs it on a worker thread. The
        encode is processor work, and inside `async def` it held up every
        other request on the server for as long as it ran.
        """
        registry = request.app.state.registry
        if registry is None:
            raise HTTPException(404, "no camera capture running")

        worker = registry.worker(camera_id)
        if worker is None:
            raise HTTPException(404, f"no camera {camera_id!r}")

        if fps is not None:
            worker.source.note_tile(fps)

        if width is None:
            jpeg = worker.snapshot_jpeg()
        else:
            jpeg = worker.snapshot_jpeg(
                quality=TILE_QUALITY, max_width=_tile_width(width))
        if jpeg is None:
            raise HTTPException(404, f"camera {camera_id!r} has produced no frames")

        return Response(
            content=jpeg,
            media_type="image/jpeg",
            headers={
                "Cache-Control": "no-store",
                "X-Frame-Stale": "true" if worker.status != "ok" else "false",
            },
        )

    @app.get("/cameras/{camera_id}/stream", tags=["cameras"], summary="MJPEG stream")
    async def stream(request: Request, camera_id: str) -> StreamingResponse:
        """Live view for the camera modal.

        MJPEG rather than WebRTC: it is one `<img src>` in the browser with no
        signalling, no codec negotiation and no extra dependency. It is
        bandwidth-hungry, which is fine for one operator watching one camera
        and is why it is not used for the tile grid.
        """
        registry = request.app.state.registry
        if registry is None or registry.worker(camera_id) is None:
            raise HTTPException(404, f"no camera {camera_id!r}")

        worker = registry.worker(camera_id)
        boundary = "vgframe"

        async def frames():
            """Push each new frame as it arrives.

            Waiting on the camera's frame signal rather than sleeping on a timer:
            a fixed `sleep(0.1)` adds up to 100 ms of lag on every frame and caps
            the stream at 10 fps regardless of what the camera can deliver. The
            blocking wait runs in a worker thread so the event loop stays free.
            """
            import asyncio

            last_sequence = -1
            # Two exits: the viewer closed the tab, or the server is stopping.
            # Without the second one this loop outlives Ctrl-C and holds the
            # whole process open.
            #
            # `watched()` for the life of the response is what tells the
            # capture loop to decode every frame for this camera. An open
            # MJPEG response IS somebody looking at the picture, which is a
            # different question from `note_interest` - that one asks whether
            # a WORKER should run faster, and a knife overlay poll on a grid
            # tile is not somebody watching the video. Conflating them is how
            # every camera on screen ends up at the expensive rate.
            #
            # A context manager because the usual ending here is the client
            # vanishing mid-frame; a leaked watcher would pin the camera at
            # full decode for the life of the process, invisibly.
            # Through the relay (spec 020, P10-FR-114): smaller, and no more
            # than `live_fps` pictures a second. Frames in between are skipped,
            # never queued, so the picture never falls behind the camera.
            max_width, gap = 960, 0.0
            if remote.is_remote(request):
                cfg = getattr(request.app.state, "config", None)
                rcfg = cfg.remote if cfg is not None else vgconfig.RemoteConfig()
                max_width, gap = rcfg.live_width, 1.0 / rcfg.live_fps
            last_sent = 0.0
            with worker.source.watched():
                while not SHUTTING_DOWN.is_set():
                    if await request.is_disconnected():
                        break

                    frame = await asyncio.to_thread(
                        worker.source.wait_for_frame, last_sequence, 2.0
                    )
                    if frame is None:
                        # No new frame within the timeout — the stream is down.
                        # Send the last one so the viewer sees NO SIGNAL over a
                        # still image rather than a dead connection.
                        jpeg = worker.snapshot_jpeg(quality=70, max_width=max_width)
                        if jpeg is None:
                            break
                    else:
                        last_sequence = frame.sequence
                        if gap and time.monotonic() - last_sent < gap:
                            continue
                        jpeg = worker.encode_jpeg(frame, quality=70, max_width=max_width)

                    if jpeg:
                        last_sent = time.monotonic()
                        yield (
                            f"--{boundary}\r\nContent-Type: image/jpeg\r\n"
                            f"Content-Length: {len(jpeg)}\r\n\r\n"
                        ).encode() + jpeg + b"\r\n"

        return StreamingResponse(
            frames(),
            media_type=f"multipart/x-mixed-replace; boundary={boundary}",
            headers={"Cache-Control": "no-store"},
        )

    @app.get(
        "/cameras/{camera_id}/detections",
        response_model=S.CameraDetections,
        tags=["cameras"],
        summary="Boxes and headcount for one camera",
    )
    async def detections(
        request: Request,
        camera_id: str,
        store: StoreDep,
        feature: Annotated[
            str | None,
            # Built from the one list rather than typed out again. This
            # shipped without `vehicles` in it, so every plate-box poll came
            # back 422 and no gate tile ever drew a box - the feature's whole
            # overlay, refused by a regex nobody remembered to extend.
            # `test_api.py` pins the list against `_boxes` so the next
            # feature cannot repeat it.
            Query(pattern=S.OVERLAY_FEATURE_PATTERN),
        ] = None,
        colour: Annotated[str | None, Query()] = None,
        boost: Annotated[bool, Query()] = True,
    ) -> S.CameraDetections:
        """Just the overlay geometry, nothing else.

        The enlarged view watches an MJPEG stream and needs boxes that keep up
        with it. Re-fetching the whole camera payload several times a second to
        get them would drag along names, zones and timestamps that have not
        changed. This is a few hundred bytes and can be polled hard.

        Polling here also *tells the engine somebody is watching*, which raises
        that camera's recognition rate for a couple of seconds. Cameras nobody
        has open stay at the cheap background rate — at 208 cameras, running
        every one at full speed does not fit on any GPU, and would be spent on
        views nobody is looking at.

        Boxes are drawn client-side rather than burned into the JPEG so they
        stay sharp at any size and the pixels remain untouched evidence.
        """
        # Boost the worker whose overlay was actually asked for, and only
        # that one.
        #
        # Recognition used to be boosted on EVERY detections poll, whatever
        # the page wanted. That was affordable while only the enlarged view
        # polled — one camera at a time. The Knife page now draws its overlay
        # on the grid tiles as well, so an unconditional boost would push
        # every camera on screen to the expensive face rate to answer a
        # question about knives. `_boxes` sends weapons to `_knife_boxes` and
        # counting/intrusion to `_person_boxes`; neither reads a face.
        #
        # `boost=false` is how a grid or wall tile asks: it wants the boxes,
        # not a faster camera. Sixteen tiles must not raise sixteen cameras
        # at once (spec 027, P14-FR-622), so nothing below runs.
        FACE_OVERLAYS = (None, "attendance", "track")
        # The face overlay carries names. Only an administrator may read
        # one (rule 1, and the rule that IT never sees who is who): anyone
        # else gets no boxes for it, as a payload, never an error.
        caller = getattr(request.state, "user", None)
        if (feature in FACE_OVERLAYS and caller is not None
                and getattr(caller, "role", "") != "admin"):
            return S.CameraDetections(camera_id=camera_id)
        # `getattr`, like its three siblings below. `app.state` is filled in
        # by the lifespan, so a bare attribute read turns "the engine has
        # not finished starting" into an AttributeError and a 500 - a
        # degradation answered with a 5xx, which is what rule 7 forbids.
        recogniser = getattr(request.app.state, "recogniser", None)
        if boost and feature in FACE_OVERLAYS and recogniser is not None:
            recogniser.note_interest(camera_id)

        # A tracking view that only woke the face model would sit at the
        # cheap background rate and its ids would lag the video.
        tracking = getattr(request.app.state, "tracking", None)
        if boost and feature == "track" and tracking is not None:
            tracking.note_interest(camera_id)

        weapons = getattr(request.app.state, "weapons", None)
        if boost and feature == "weapons" and weapons is not None:
            weapons.note_interest(camera_id)

        # A gate tile that only woke the face model would leave plate reading
        # at the camera's idle rate - 5 Hz on the webcam - while somebody
        # holds a plate up to it. Three frames have to agree before a pass is
        # recorded, so five looks a second is the difference between reading
        # a plate and appearing not to.
        vehicles = getattr(request.app.state, "vehicles", None)
        if boost and feature == "vehicles" and vehicles is not None:
            vehicles.note_interest(camera_id)

        # Bag detection runs for exactly the cameras somebody is looking at,
        # and this poll is what says so. No page open, no poll, no model call -
        # which is the whole of why it costs nothing when nobody is using it.
        if boost and feature == "lost":
            noticed = getattr(store, "note_lost_interest", None)
            if callable(noticed):
                noticed(camera_id)

        reader = getattr(store, "camera_detections", None)
        if callable(reader):
            try:
                result = reader(camera_id, feature, colour, boost)
            except TypeError:
                # A store that predates the colour filter (an older store) still
                # answers the question it does understand.
                result = reader(camera_id, feature)
            if (feature == "stations" and caller is not None
                    and getattr(caller, "role", "") != "admin"):
                # The stations overlay can carry the assignee's name. IT never
                # reads a name (spec 022): the same bodies, unnamed.
                result = result.model_copy(update={"boxes": [
                    b.model_copy(update={"label": None, "kind": "person",
                                         "match": S.MatchKind.NONE})
                    for b in result.boxes]})
            return result
        return S.CameraDetections(camera_id=camera_id)

    @app.get(
        "/cameras/tiles",
        tags=["cameras"],
        summary="Pictures and overlays for many tiles in one call",
        response_class=Response,
    )
    async def camera_tiles(
        request: Request,
        store: StoreDep,
        ids: Annotated[str, Query(min_length=1)],
        feature: Annotated[str | None, Query(pattern=S.OVERLAY_FEATURE_PATTERN)] = None,
        width: Annotated[int, Query(gt=0)] = 320,
        fps: Annotated[float | None, Query(gt=0, le=60)] = None,
    ) -> Response:
        """Every visible tile's latest picture and overlay, in one answer.

        Spec 020, contracts/tiles.md. Through the relay a phone may make about
        6.66 requests a second; a screen of tiles polling two routes each would
        use that up in seconds. So the apps' relay mode asks once per refresh
        for all of them. The body is a JSON head line, then the JPEGs back to
        back in the head's order, each `bytes` long.

        Same rules as the routes it replaces: the picture is the snapshot
        route's (`snapshot_jpeg`, `note_tile`), and the overlay is the
        detections route's own answer with `boost=False` - face overlays only
        for administrators (rule 1), and a tile asks for boxes, never a faster
        camera. A camera with no picture is listed with `bytes: 0` and the
        reason, never left out and never given a stand-in picture.

        Through the relay the width is capped at `remote.tile_width`, and one
        account gets at most one answer per `remote.tile_interval_s`: an early
        call waits its turn (`SnapshotPacer`), so a slowed tile never looks
        broken.
        """
        wanted = [i for i in (part.strip() for part in ids.split(",")) if i]
        if not wanted or len(wanted) > 24 or len(set(wanted)) != len(wanted):
            raise HTTPException(422, "ids: 1 to 24 different camera ids, comma-separated")
        registry = getattr(request.app.state, "registry", None)
        if registry is None:
            raise HTTPException(404, "no camera capture running")

        if remote.is_remote(request):
            cfg = getattr(request.app.state, "config", None)
            rcfg = cfg.remote if cfg is not None else vgconfig.RemoteConfig()
            width = min(width, rcfg.tile_width)
            pacer = getattr(request.app.state, "tile_pacer", None)
            if pacer is None:
                pacer = request.app.state.tile_pacer = remote.SnapshotPacer()
            caller = getattr(request.state, "user", None)
            session = str(getattr(caller, "id", "") or "?")
            if not await run_in_threadpool(
                    pacer.wait_turn, session, "tiles", width, rcfg.tile_interval_s):
                raise HTTPException(429, "Too many tile requests are waiting.")

        def pictures() -> list[tuple[str, bytes | None, bool, str | None]]:
            out = []
            for camera_id in wanted:
                worker = registry.worker(camera_id)
                if worker is None:
                    out.append((camera_id, None, False, "no such camera"))
                    continue
                if fps is not None:
                    worker.source.note_tile(fps)
                jpeg = worker.snapshot_jpeg(quality=TILE_QUALITY,
                                            max_width=_tile_width(width))
                if jpeg is None:
                    out.append((camera_id, None, False, "no frames yet"))
                else:
                    out.append((camera_id, jpeg, worker.status != "ok", None))
            return out

        head: list[dict] = []
        blobs: list[bytes] = []
        for camera_id, jpeg, stale, error in await run_in_threadpool(pictures):
            entry: dict = {"id": camera_id, "bytes": len(jpeg) if jpeg else 0}
            if error:
                entry["error"] = error
            else:
                entry["stale"] = stale
                overlay = await detections(request, camera_id, store, feature=feature,
                                           colour=None, boost=False)
                dumped = overlay.model_dump(by_alias=True, mode="json")
                entry["boxes"] = dumped.get("boxes", [])
                entry["people"] = dumped.get("peopleCount")
                blobs.append(jpeg)
            head.append(entry)
        body = json.dumps({"cameras": head}, separators=(",", ":")).encode("utf-8")
        return Response(content=body + b"\n" + b"".join(blobs),
                        media_type="application/x-vg-tiles",
                        headers={"Cache-Control": "no-store"})

    @app.get(
        "/cameras/counts",
        response_model=dict[str, int | None],
        tags=["cameras"],
        summary="Live headcount for every camera",
    )
    async def camera_counts(store: StoreDep) -> dict[str, int | None]:
        """Current people per camera, as one small object.

        The grid needs a number that keeps moving, but polling the full camera
        payload per tile would send names, zones, boxes and timestamps over and
        over to update one integer — and would scale with the number of tiles.
        This is one request for the whole page, a few dozen bytes, no matter
        how many cameras are on it.

        `null` means no recent measurement, which is not the same as zero and
        must not be rendered as one. A camera without the `counting` feature is
        always null: nothing is looking.
        """
        counts = getattr(store, "live_counts", None)
        return counts() if callable(counts) else {}

    @app.get(
        "/cameras/wall",
        response_model=S.CameraWall,
        tags=["cameras"],
        summary="Every camera's signal, features and reading, in one read",
    )
    async def camera_wall(store: StoreDep) -> S.CameraWall:
        """One request for the Cameras page and the wall, however many tiles.

        Carries state, picture age, features, one reading per feature and a
        ring. **No name, attendance value or identity-based count** - the type
        has no field for one - so an IT account may read it (spec 027).
        A missing subsystem is an `unavailable` reading with a reason, still
        200. With no registry the answer is an empty wall: the console tells
        "no cameras" from "engine not reachable" by the HTTP result.
        """
        wall = getattr(store, "camera_wall", None)
        if not callable(wall):
            return S.CameraWall()
        try:
            return wall()
        except SubsystemUnavailable as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.get("/cameras", response_model=list[S.CameraView], tags=["cameras"])
    async def list_cameras(store: StoreDep) -> list[S.CameraView]:
        live = getattr(store, "live_cameras", None)
        return live() if callable(live) else store.intrusion_cameras()

    # ------------------------------------------------------------- recording
    #
    # Recording is started and stopped by a person, and records from the moment
    # it is asked to - nothing is buffered, so the seconds before the button
    # was pressed do not exist. A refusal comes back 200 with `ok: false` and a
    # reason, because the operator needs to read it next to the button they
    # just pressed, which an HTTP error status cannot deliver.

    @app.get("/cameras/{camera_id}/recording", response_model=S.RecordingResult,
             tags=["cameras"])
    async def get_recording(camera_id: str, store: StoreDep) -> S.RecordingResult:
        """What this camera is doing, or where its last recording went."""
        return store.recording(camera_id)

    @app.post("/cameras/{camera_id}/recording", response_model=S.RecordingResult,
              tags=["cameras"])
    async def start_recording(
        camera_id: str,
        store: StoreDep,
        user: auth_deps.CurrentUser,
    ) -> S.RecordingResult:
        """Recorded under the signed-in account's name, never a query value."""
        return store.start_recording(camera_id, user.name)

    @app.delete("/cameras/{camera_id}/recording", response_model=S.RecordingResult,
                tags=["cameras"])
    async def stop_recording(
        camera_id: str,
        store: StoreDep,
        user: auth_deps.CurrentUser,
    ) -> S.RecordingResult:
        """Waits for the file to be closed before answering.

        Returning early would hand back a path that cannot be opened yet and
        send the operator looking for a file that is still being written.
        """
        return store.stop_recording(camera_id, user.name)

    @app.post("/cameras/{camera_id}/recording/pause",
              response_model=S.RecordingResult, tags=["cameras"])
    async def pause_recording(camera_id: str, store: StoreDep,
                              user: auth_deps.CurrentUser) -> S.RecordingResult:
        """Hold a running recording. Nothing is written until it carries on."""
        return store.pause_recording(camera_id, user.name, True)

    @app.post("/cameras/{camera_id}/recording/resume",
              response_model=S.RecordingResult, tags=["cameras"])
    async def resume_recording(camera_id: str, store: StoreDep,
                               user: auth_deps.CurrentUser) -> S.RecordingResult:
        return store.pause_recording(camera_id, user.name, False)

    # Saved recordings: the Cameras > Recordings page. Reading is open;
    # renaming and deleting are an administrator's (`/recordings` in
    # ADMIN_WRITE_PREFIXES), and both are audited before they happen.

    @app.get("/recordings", response_model=S.RecordingList, tags=["cameras"])
    async def list_recordings(store: StoreDep) -> S.RecordingList:
        return store.recordings()

    @app.get("/recordings/{name}/file", tags=["cameras"])
    async def recording_video(name: str, store: StoreDep):
        try:
            path = store.recording_file(name)
        except SubsystemUnavailable as exc:
            raise HTTPException(503, str(exc)) from exc
        except KeyError:
            raise HTTPException(404, "There is no such recording.") from None
        return FileResponse(path, media_type="video/mp4", filename=name,
                            content_disposition_type="inline")

    @app.patch("/recordings/{name}", response_model=S.SavedRecording,
               tags=["cameras"])
    async def edit_recording(name: str, body: S.RecordingEdit, store: StoreDep,
                             user: auth_deps.CurrentUser) -> S.SavedRecording:
        try:
            return store.edit_recording(name, body, user.name)
        except SubsystemUnavailable as exc:
            raise HTTPException(503, str(exc)) from exc
        except KeyError:
            raise HTTPException(404, "There is no such recording.") from None

    @app.delete("/recordings/{name}", status_code=204, tags=["cameras"])
    async def delete_recording(name: str, store: StoreDep,
                               user: auth_deps.CurrentUser) -> Response:
        try:
            store.delete_recording(name, user.name)
        except SubsystemUnavailable as exc:
            raise HTTPException(503, str(exc)) from exc
        except KeyError:
            raise HTTPException(404, "There is no such recording.") from None
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc
        return Response(status_code=204)

    # ------------------------------------------------------------- intrusion
    @app.get("/zones", response_model=list[S.Zone], tags=["intrusion"])
    async def get_zones(
        store: StoreDep,
        include_deleted: Annotated[bool, Query(alias="includeDeleted")] = False,
    ) -> list[S.Zone]:
        """All zones, including paused ones.

        A paused zone stays visible in the UI, so it is never filtered here.
        Deleted ones appear only when asked for.
        """
        if include_deleted:
            return store.zones(include_deleted=True)
        return store.zones()

    @app.post("/zones", response_model=S.Zone, status_code=201, tags=["intrusion"])
    async def post_zone(body: S.ZoneCreate, store: StoreDep,
                        user: auth_deps.CurrentUser) -> S.Zone:
        """Draw a zone. Admin only, by path. Refusals say why in words."""
        try:
            return store.create_zone(body, user.name)
        except AreaError as exc:
            raise HTTPException(422, str(exc)) from exc
        except SubsystemUnavailable as exc:
            raise HTTPException(503, str(exc)) from exc

    @app.patch("/zones/{zone_id}", response_model=S.Zone, tags=["intrusion"])
    async def patch_zone(zone_id: str, update: S.ZoneUpdate, store: StoreDep,
                         user: auth_deps.CurrentUser) -> S.Zone:
        """Edit, pause or resume. `{enabled}` alone is the old toggle."""
        try:
            zone = store.update_zone(zone_id, update, user.name)
        except AreaError as exc:
            raise HTTPException(422, str(exc)) from exc
        except SubsystemUnavailable as exc:
            raise HTTPException(503, str(exc)) from exc
        if zone is None:
            raise HTTPException(404, f"no zone {zone_id!r}")
        return zone

    @app.delete("/zones/{zone_id}", status_code=204, tags=["intrusion"])
    async def delete_zone(zone_id: str, store: StoreDep,
                          user: auth_deps.CurrentUser) -> Response:
        """Soft delete: the log and the totals stay."""
        try:
            gone = store.delete_zone(zone_id, user.name)
        except SubsystemUnavailable as exc:
            raise HTTPException(503, str(exc)) from exc
        if not gone:
            raise HTTPException(404, f"no zone {zone_id!r}")
        return Response(status_code=204)

    # -------------------------------------------------------------- stations
    def _station_view(user, rows):
        """IT reads no person's name anywhere (spec 022): only the id of
        whoever is assigned. The admin console looks the name up itself."""
        if user.role == "admin":
            return rows
        if isinstance(rows, list):
            return [r.model_copy(update={"assignee_name": None}) for r in rows]
        return rows.model_copy(update={"assignee_name": None})

    @app.get("/stations", response_model=list[S.Station], tags=["stations"])
    async def get_stations(
        store: StoreDep, user: auth_deps.CurrentUser,
        include_deleted: Annotated[bool, Query(alias="includeDeleted")] = False,
    ) -> list[S.Station]:
        """Every station, with a state per row even when nothing is running."""
        return _station_view(
            user, store.stations(include_deleted=include_deleted))

    # Declared BEFORE `/stations/{station_id}`, or "face-reach" is read as an id.
    @app.get("/stations/face-reach", response_model=S.FaceReach, tags=["stations"])
    async def get_face_reach(
        store: StoreDep,
        camera_id: Annotated[str, Query(alias="cameraId")],
    ) -> S.FaceReach:
        return store.face_reach(camera_id)

    @app.post("/stations", response_model=S.Station, status_code=201,
              tags=["stations"])
    async def post_station(body: S.StationCreate, store: StoreDep,
                           user: auth_deps.CurrentUser) -> S.Station:
        try:
            return store.create_station(body, user.name)
        except AreaError as exc:
            raise HTTPException(422, str(exc)) from exc
        except SubsystemUnavailable as exc:
            raise HTTPException(503, str(exc)) from exc

    @app.get("/stations/{station_id}", response_model=S.StationDetail,
             tags=["stations"])
    async def get_station(
        station_id: str, store: StoreDep, user: auth_deps.CurrentUser,
        day: str = "",
    ) -> S.StationDetail:
        try:
            found = store.station(station_id, day)
        except ValueError as exc:
            raise HTTPException(422, "day must be written YYYY-MM-DD") from exc
        except SubsystemUnavailable as exc:
            raise HTTPException(503, str(exc)) from exc
        if found is None:
            raise HTTPException(404, f"no station {station_id!r}")
        return _station_view(user, found)

    @app.patch("/stations/{station_id}", response_model=S.Station,
               tags=["stations"])
    async def patch_station(station_id: str, update: S.StationUpdate,
                            store: StoreDep,
                            user: auth_deps.CurrentUser) -> S.Station:
        try:
            station = store.update_station(station_id, update, user.name)
        except AreaError as exc:
            raise HTTPException(422, str(exc)) from exc
        except SubsystemUnavailable as exc:
            raise HTTPException(503, str(exc)) from exc
        if station is None:
            raise HTTPException(404, f"no station {station_id!r}")
        return station

    @app.delete("/stations/{station_id}", status_code=204, tags=["stations"])
    async def delete_station(station_id: str, store: StoreDep,
                             user: auth_deps.CurrentUser) -> Response:
        try:
            gone = store.delete_station(station_id, user.name)
        except SubsystemUnavailable as exc:
            raise HTTPException(503, str(exc)) from exc
        if not gone:
            raise HTTPException(404, f"no station {station_id!r}")
        return Response(status_code=204)

    @app.post("/stations/{station_id}/acknowledge",
              response_model=S.StationDetail, tags=["stations"])
    async def acknowledge_station(station_id: str, store: StoreDep,
                                  user: auth_deps.CurrentUser) -> S.StationDetail:
        """"I have seen this alert." The account is the session's, never the
        body's. Admin and IT, by path. Changes no state, removes nothing."""
        try:
            done = store.acknowledge_station(
                station_id, user.name, names=user.role == "admin")
        except SubsystemUnavailable as exc:
            raise HTTPException(503, str(exc)) from exc
        if done is None:
            raise HTTPException(
                404, f"station {station_id!r} has no alert to acknowledge")
        return done

    # ----------------------------------------------------------------- rooms
    # Spec 038, slice 2. Reads are open to both roles; every write is
    # Manager-only by path, except the teacher's own number (`auth/deps.py`).
    # No answer here carries a child's name, face or picture.
    def _room_call(call, *args):
        """Run a rooms write and turn its refusals into the honest status."""
        try:
            return call(*args)
        except AreaError as exc:
            raise HTTPException(422, str(exc)) from exc
        except RoomRefused as exc:
            raise HTTPException(409, str(exc)) from exc
        except SubsystemUnavailable as exc:
            raise HTTPException(503, str(exc)) from exc

    def _room_or_404(room, room_id: str):
        if room is None:
            raise HTTPException(404, f"no room {room_id!r}")
        return room

    @app.get("/rooms", response_model=list[S.Room], tags=["rooms"])
    async def get_rooms(store: StoreDep) -> list[S.Room]:
        """Every room, paused ones too, each with its state and why it is not
        watched when it is not."""
        return _room_call(store.rooms)

    # Declared BEFORE `/rooms/{room_id}`, or "summary" is read as an id.
    @app.get("/rooms/summary", response_model=S.RoomsSummary, tags=["rooms"])
    async def get_rooms_summary(store: StoreDep) -> S.RoomsSummary:
        return _room_call(store.rooms_summary)

    @app.post("/rooms", response_model=S.Room, status_code=201, tags=["rooms"])
    async def post_room(body: S.RoomCreate, store: StoreDep,
                        user: auth_deps.CurrentUser) -> S.Room:
        return _room_call(store.create_room, body, user.name)

    @app.get("/rooms/{room_id}", response_model=S.Room, tags=["rooms"])
    async def get_room(room_id: str, store: StoreDep) -> S.Room:
        return _room_or_404(_room_call(store.room, room_id), room_id)

    @app.get("/rooms/{room_id}/history", response_model=list[S.RoomDay],
             tags=["rooms"])
    async def get_room_history(
        room_id: str, store: StoreDep,
        days: Annotated[int, Query(ge=1, le=31)] = 7,
    ) -> list[S.RoomDay]:
        return _room_or_404(_room_call(store.room_history, room_id, days),
                            room_id)

    @app.get("/rooms/{room_id}/timeline", response_model=list[S.RoomSegment],
             tags=["rooms"])
    async def get_room_timeline(room_id: str, store: StoreDep,
                                date: str = "") -> list[S.RoomSegment]:
        try:
            found = _room_call(store.room_timeline, room_id, date)
        except ValueError as exc:
            raise HTTPException(422, "date must be written YYYY-MM-DD") from exc
        return _room_or_404(found, room_id)

    @app.patch("/rooms/{room_id}", response_model=S.Room, tags=["rooms"])
    async def patch_room(room_id: str, update: S.RoomUpdate, store: StoreDep,
                         user: auth_deps.CurrentUser) -> S.Room:
        return _room_or_404(
            _room_call(store.update_room, room_id, update, user.name), room_id)

    @app.delete("/rooms/{room_id}", status_code=204, tags=["rooms"])
    async def delete_room(room_id: str, store: StoreDep,
                          user: auth_deps.CurrentUser) -> Response:
        """Soft delete: the history stays."""
        if not _room_call(store.delete_room, room_id, user.name):
            raise HTTPException(404, f"no room {room_id!r}")
        return Response(status_code=204)

    @app.post("/rooms/{room_id}/pause", response_model=S.Room, tags=["rooms"])
    async def pause_room(room_id: str, body: S.RoomPause, store: StoreDep,
                         user: auth_deps.CurrentUser) -> S.Room:
        return _room_or_404(
            _room_call(store.pause_room, room_id, body, user.name), room_id)

    @app.post("/rooms/{room_id}/resume", response_model=S.Room, tags=["rooms"])
    async def resume_room(room_id: str, store: StoreDep,
                          user: auth_deps.CurrentUser) -> S.Room:
        return _room_or_404(
            _room_call(store.resume_room, room_id, user.name), room_id)

    @app.post("/rooms/{room_id}/ruler", response_model=S.Room, tags=["rooms"])
    async def post_room_ruler(room_id: str, body: S.RulerSet, store: StoreDep,
                              user: auth_deps.CurrentUser) -> S.Room:
        return _room_or_404(
            _room_call(store.set_room_ruler, room_id, body, user.name), room_id)

    @app.post("/rooms/{room_id}/ruler/mark", response_model=S.RulerMark,
              tags=["rooms"])
    async def post_room_ruler_mark(room_id: str, store: StoreDep) -> S.RulerMark:
        """One whole standing person on the floor, measured now. 409 with the
        reason when there is not exactly one."""
        return _room_or_404(_room_call(store.room_ruler_mark, room_id), room_id)

    @app.post("/rooms/{room_id}/count", response_model=S.Room, tags=["rooms"])
    async def post_room_count(room_id: str, body: S.RoomCountSet, store: StoreDep,
                              user: auth_deps.CurrentUser) -> S.Room:
        """The teacher's number. Manager and Teacher, by path."""
        return _room_or_404(
            _room_call(store.set_room_count, room_id, body, user.name), room_id)

    # ------------------------------------------- people profile and pickup
    # Spec 038, slice 3 (contracts/pickup-api.md). `/people` is a Manager's
    # by path; the pickup log is read by both roles, a Teacher for today only
    # (decided here, from the session, never by the page), and the check is
    # the one narrow write a Teacher makes. No audit subject below is a name:
    # nothing about a child leaves the log in a sentence.
    def _pickup_call(call, *args, **kwargs):
        """Run a people or pickup call and turn its refusals into the honest
        status: 422 a link or profile that cannot be saved, 409 a row that
        takes no check, 403 a day a Teacher may not read, 503 a missing
        subsystem, 404 something that is not there."""
        try:
            return call(*args, **kwargs)
        except LinkError as exc:
            raise HTTPException(422, str(exc)) from exc
        except PickupRefused as exc:
            raise HTTPException(409, str(exc)) from exc
        except TodayOnly as exc:
            raise HTTPException(403, str(exc)) from exc
        except NothingThere as exc:
            raise HTTPException(404, str(exc)) from exc
        except SubsystemUnavailable as exc:
            raise HTTPException(503, str(exc)) from exc

    def _pickup_day(user, store, date_text: str) -> str:
        """The site date a read is for. A Teacher gets today only."""
        today = store.site_today()
        if not date_text:
            return today
        try:
            date_text = date.fromisoformat(date_text).isoformat()
        except ValueError:
            raise HTTPException(
                422, "date must be written YYYY-MM-DD") from None
        if not user.is_admin and date_text != today:
            raise HTTPException(403, "Teachers see today only.")
        return date_text

    @app.get("/people/ending", response_model=list[S.EndingSoon], tags=["people"])
    async def get_people_ending(
        store: StoreDep, days: Annotated[int, Query(ge=0, le=365)] = 30,
    ) -> list[S.EndingSoon]:
        """Permissions whose last valid day falls in the next `days` days."""
        return _pickup_call(store.people_ending, days)

    @app.get("/people/{person_id}/profile", response_model=S.PersonProfile,
             tags=["people"])
    async def get_person_profile(person_id: str, store: StoreDep) -> S.PersonProfile:
        found = _pickup_call(store.person_profile, person_id)
        if found is None:
            raise HTTPException(404, f"no person {person_id!r}")
        return found

    @app.patch("/people/{person_id}/profile", response_model=S.PersonProfile,
               tags=["people"])
    async def patch_person_profile(
        person_id: str, body: S.PersonProfilePatch, store: StoreDep,
        user: auth_deps.AdminUser,
    ) -> S.PersonProfile:
        """Only the fields sent change; null clears one. Audited first."""
        found = _pickup_call(store.update_profile, person_id,
                             body.model_dump(exclude_unset=True), user.name)
        if found is None:
            raise HTTPException(404, f"no person {person_id!r}")
        return found

    @app.put("/people/{adult_id}/children/{child_id}",
             response_model=S.PersonProfile, tags=["people"])
    async def put_child_link(
        adult_id: str, child_id: str, body: S.LinkSet, store: StoreDep,
        user: auth_deps.AdminUser,
    ) -> S.PersonProfile:
        """Let an adult collect a child, until the end of `validUntil` (the last
        valid day, inclusive) or with no end. Saving again changes the end.
        422 unless the first is an Adult and the second a Child."""
        found = _pickup_call(store.set_child_link, adult_id, child_id,
                             body.valid_until, user.name)
        if found is None:
            raise HTTPException(404, f"no person {adult_id!r}")
        return found

    @app.delete("/people/{adult_id}/children/{child_id}", status_code=204,
                tags=["people"])
    async def delete_child_link(
        adult_id: str, child_id: str, store: StoreDep,
        user: auth_deps.AdminUser,
    ) -> Response:
        if not _pickup_call(store.remove_child_link, adult_id, child_id,
                            user.name):
            raise HTTPException(404, "that adult is not linked to that child")
        return Response(status_code=204)

    @app.put("/cameras/{camera_id}/door", response_model=S.DoorSetResult,
             tags=["cameras"])
    async def put_camera_door(
        camera_id: str, body: S.DoorSet, store: StoreDep,
        user: auth_deps.AdminUser,
    ) -> S.DoorSetResult:
        """Mark a camera as an arrival door or a pickup door. Without one it
        does no pickup work. Manager, by the `/cameras` write prefix."""
        found = _pickup_call(store.set_door, camera_id, body.kind, user.name)
        if found is None:
            raise HTTPException(404, f"no camera {camera_id!r}")
        return found

    @app.get("/pickups", response_model=list[S.PickupRow], tags=["pickup"])
    async def get_pickups(
        store: StoreDep, user: auth_deps.CurrentUser, date: str = "",
        kind: Annotated[S.PickupKind | None, Query()] = None, q: str = "",
    ) -> list[S.PickupRow]:
        """One site day, newest first. A Teacher gets today only (403)."""
        day = _pickup_day(user, store, date)
        return _pickup_call(store.pickups, day, kind, q or None)

    # Declared before `/pickups/{row_id}/...`, though the shapes differ, so a
    # later route can never read "summary" or "export" as an id.
    @app.get("/pickups/summary", response_model=S.PickupSummary, tags=["pickup"])
    async def get_pickup_summary(
        store: StoreDep, user: auth_deps.CurrentUser, date: str = "",
    ) -> S.PickupSummary:
        return _pickup_call(store.pickup_summary,
                            _pickup_day(user, store, date))

    @app.get("/pickups/export", tags=["pickup"])
    async def export_pickups(
        store: StoreDep, user: auth_deps.AdminUser, date: str = "",
    ) -> Response:
        """The day as CSV. Manager only, by path (`/pickups/export`)."""
        day = _pickup_day(user, store, date)
        body = _pickup_call(store.pickups_csv, day, user.name)
        return Response(
            content=body,
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="pickups-{day}.csv"',
                "Access-Control-Expose-Headers": "Content-Disposition",
            },
        )

    @app.post("/pickups/{row_id}/check", response_model=S.PickupRow,
              tags=["pickup"])
    async def check_pickup(
        row_id: str, store: StoreDep, user: auth_deps.CurrentUser,
    ) -> S.PickupRow:
        """A teacher's check of a not-sure or not-authorised row. Both roles,
        by path; a Teacher only for today's rows. 409 for any other row or one
        already checked. The audit entry is written before the check."""
        found = _pickup_call(store.check_pickup, row_id, user.name,
                             today_only=not user.is_admin)
        if found is None:
            raise HTTPException(404, f"no pickup {row_id!r}")
        return found

    @app.get("/pickups/{row_id}/picture", tags=["pickup"])
    async def get_pickup_picture(
        row_id: str, store: StoreDep, user: auth_deps.CurrentUser,
    ):
        """The padded face kept with an unknown-face row. Both roles, a
        Teacher for today's rows only, every view audited. 404 once it has
        passed its retention: the row is kept."""
        path = _pickup_call(store.pickup_picture, row_id, user.name,
                            today_only=not user.is_admin)
        return FileResponse(path, media_type="image/jpeg",
                            headers={"Cache-Control": "no-store"})

    # ------------------------------------------- incidents and the roll call
    # Spec 038, slice 4 (contracts/incidents-api.md). Both roles read; a
    # Teacher sees today only (decided here, from the session); a Teacher may
    # acknowledge and may run a roll call. The note and the CSV are a Manager's,
    # by path. The audit entry is written before every write, and no entry
    # holds a child's name.
    def _incident_call(call, *args, **kwargs):
        """Run an incidents or roll call call and turn its refusals into the
        honest status: 409 already answered / a call running / a call ended,
        422 a note that cannot be saved, 403 a day a Teacher may not read,
        404 something not there, 503 a missing subsystem."""
        try:
            return call(*args, **kwargs)
        except IncidentRefused as exc:
            raise HTTPException(409, str(exc)) from exc
        except TodayOnly as exc:
            raise HTTPException(403, str(exc)) from exc
        except NothingThere as exc:
            raise HTTPException(404, str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        except SubsystemUnavailable as exc:
            raise HTTPException(503, str(exc)) from exc

    def _incident_range(user, store, from_text: str, to_text: str):
        """The site dates a read is for. Missing = today. A Teacher: today only."""
        today = store.site_today()

        def day(text: str, name: str) -> str:
            if not text:
                return today
            try:
                return date.fromisoformat(text).isoformat()
            except ValueError:
                raise HTTPException(
                    422, f"{name} must be written YYYY-MM-DD") from None

        first, last = day(from_text, "from"), day(to_text, "to")
        if last < first:
            raise HTTPException(422, "to must not be before from")
        if (date.fromisoformat(last) - date.fromisoformat(first)).days + 1 > 366:
            raise HTTPException(422, "A period is at most 366 days.")
        if not user.is_admin and (first != today or last != today):
            raise HTTPException(403, "Teachers see today only.")
        return first, last

    # ------------------------------------------ insights and the reports
    # Spec 038, slice 5 (contracts/insights-api.md). Read-only, Manager only by
    # path (`/insights` and `/reports` in ADMIN_PREFIXES). Degradation is
    # payload: a missing source is a block saying so, never a 5xx; 503 only
    # when no room, alert or staff record is open at all. Opening a report
    # writes its audit entry first, and the entry holds no name.
    @app.get("/insights", response_model=S.Insights, tags=["insights"])
    async def get_insights(
        store: StoreDep, user: auth_deps.CurrentUser,
        period: Annotated[S.InsightsPeriod, Query()],
        on: Annotated[str, Query(alias="date")] = "",
    ) -> S.Insights:
        """Today, this working week so far, or this month so far."""
        return _incident_call(store.insights, period, on or None)

    @app.get("/reports/daily", response_model=S.DailyReport, tags=["insights"])
    async def get_daily_report(
        store: StoreDep, user: auth_deps.CurrentUser,
        on: Annotated[str, Query(alias="date")] = "",
    ) -> S.DailyReport:
        """One day, rebuilt on every open. `final: false` until the report time."""
        return _incident_call(store.daily_report, on or None, user.name)

    @app.get("/reports/weekly", response_model=S.WeeklyReport, tags=["insights"])
    async def get_weekly_report(
        store: StoreDep, user: auth_deps.CurrentUser,
        from_: Annotated[str, Query(alias="from")] = "",
    ) -> S.WeeklyReport:
        """One working week against the one before; default the last full week."""
        return _incident_call(store.weekly_report, from_ or None, user.name)

    @app.get("/reports", response_model=S.ReportList, tags=["insights"])
    async def get_report_list(
        store: StoreDep, user: auth_deps.CurrentUser,
        kind: Annotated[Literal["daily", "weekly"] | None, Query()] = None,
        limit: Annotated[int, Query(ge=1, le=60)] = 14,
    ) -> S.ReportList:
        """Which reports exist, newest first, and whether their notice went."""
        return _incident_call(store.report_list, kind, limit)

    @app.get("/incidents", response_model=S.IncidentList, tags=["incidents"])
    async def get_incidents(
        store: StoreDep, user: auth_deps.CurrentUser,
        from_: Annotated[str, Query(alias="from")] = "", to: str = "",
        kind: Annotated[S.IncidentKind | None, Query()] = None,
        place: str = "",
        status: Annotated[S.IncidentStatus | None, Query()] = None,
        q: str = "",
    ) -> S.IncidentList:
        """Every incident of a period, newest first, with the tiles."""
        first, last = _incident_range(user, store, from_, to)
        return _incident_call(store.incidents, first, last, kind, place or None,
                              status, q or None)

    # Declared before `/incidents/{incident_id}` so "export" is never an id.
    @app.get("/incidents/export", tags=["incidents"])
    async def export_incidents(
        store: StoreDep, user: auth_deps.AdminUser,
        from_: Annotated[str, Query(alias="from")] = "", to: str = "",
    ) -> Response:
        """The period as CSV. Manager only, by path. Audited first."""
        first, last = _incident_range(user, store, from_, to)
        body = _incident_call(store.incidents_csv, first, last, user.name)
        return Response(
            content=body,
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition":
                    f'attachment; filename="incidents-{first}_{last}.csv"',
                "Access-Control-Expose-Headers": "Content-Disposition",
            },
        )

    @app.get("/incidents/{incident_id}", response_model=S.Incident,
             tags=["incidents"])
    async def get_incident(
        incident_id: str, store: StoreDep, user: auth_deps.CurrentUser,
    ) -> S.Incident:
        found = _incident_call(store.incident, incident_id,
                               today_only=not user.is_admin)
        if found is None:
            raise HTTPException(404, f"no incident {incident_id!r}")
        return found

    @app.post("/incidents/{incident_id}/ack", response_model=S.Incident,
              tags=["incidents"])
    async def ack_incident(
        incident_id: str, store: StoreDep, user: auth_deps.CurrentUser,
    ) -> S.Incident:
        """Both roles, by path; a Teacher for today's incidents only. 409 once
        acknowledged. The audit entry is written before the acknowledgement."""
        found = _incident_call(store.ack_incident, incident_id, user.name,
                               today_only=not user.is_admin)
        if found is None:
            raise HTTPException(404, f"no incident {incident_id!r}")
        return found

    @app.put("/incidents/{incident_id}/note", response_model=S.Incident,
             tags=["incidents"])
    async def put_incident_note(
        incident_id: str, body: S.NoteSet, store: StoreDep,
        user: auth_deps.AdminUser,
    ) -> S.Incident:
        """The Manager's note, any status; "" clears it."""
        found = _incident_call(store.set_incident_note, incident_id, body.text,
                               user.name)
        if found is None:
            raise HTTPException(404, f"no incident {incident_id!r}")
        return found

    # Declared before `/rollcalls/{call_id}` so "current" is never an id.
    @app.get("/rollcalls/current", response_model=S.RollCall | None,
             tags=["rollcalls"])
    async def get_current_rollcall(
        store: StoreDep, user: auth_deps.CurrentUser,
    ) -> S.RollCall | None:
        """The running call, or null. Polled by every signed-in console."""
        return _incident_call(store.rollcall_current)

    @app.post("/rollcalls", response_model=S.RollCall, tags=["rollcalls"])
    async def start_rollcall(
        store: StoreDep, user: auth_deps.CurrentUser,
    ) -> S.RollCall:
        """Start the emergency roll call. Both roles. 409 when one is running."""
        return _incident_call(store.rollcall_start, user.name)

    @app.post("/rollcalls/{call_id}/mark", response_model=S.RollCall,
              tags=["rollcalls"])
    async def mark_rollcall(
        call_id: str, body: S.RollMark, store: StoreDep,
        user: auth_deps.CurrentUser,
    ) -> S.RollCall:
        found = _incident_call(store.rollcall_mark, call_id, body.person_id,
                               body.out, user.name)
        if found is None:
            raise HTTPException(404, f"no roll call {call_id!r}")
        return found

    @app.post("/rollcalls/{call_id}/add", response_model=S.RollCall,
              tags=["rollcalls"])
    async def add_to_rollcall(
        call_id: str, body: S.RollAdd, store: StoreDep,
        user: auth_deps.CurrentUser,
    ) -> S.RollCall:
        found = _incident_call(store.rollcall_add, call_id, body.person_id,
                               user.name)
        if found is None:
            raise HTTPException(404, f"no roll call {call_id!r}")
        return found

    @app.get("/rollcalls/{call_id}/candidates",
             response_model=list[S.RollCandidate], tags=["rollcalls"])
    async def get_rollcall_candidates(
        call_id: str, store: StoreDep, user: auth_deps.CurrentUser,
    ) -> list[S.RollCandidate]:
        """Enrolled children and staff not yet on a running call: the "Add
        someone" picker. Both roles; read-only, so no audit entry."""
        found = _incident_call(store.rollcall_candidates, call_id)
        if found is None:
            raise HTTPException(404, f"no roll call {call_id!r}")
        return found

    @app.post("/rollcalls/{call_id}/end", response_model=S.RollCall,
              tags=["rollcalls"])
    async def end_rollcall(
        call_id: str, store: StoreDep, user: auth_deps.CurrentUser,
    ) -> S.RollCall:
        found = _incident_call(store.rollcall_end, call_id, user.name)
        if found is None:
            raise HTTPException(404, f"no roll call {call_id!r}")
        return found

    @app.get("/rollcalls/{call_id}", response_model=S.RollCall,
             tags=["rollcalls"])
    async def get_rollcall(
        call_id: str, store: StoreDep, user: auth_deps.CurrentUser,
    ) -> S.RollCall:
        """A past call with its final list. A Manager's: 403 for a Teacher."""
        if not user.is_admin:
            raise HTTPException(403, "Only a manager reads a past roll call.")
        found = _incident_call(store.rollcall_get, call_id)
        if found is None:
            raise HTTPException(404, f"no roll call {call_id!r}")
        return found

    @app.get("/breaches", response_model=list[S.Breach], tags=["intrusion"])
    async def get_breaches(
        store: StoreDep,
        window: Annotated[WindowToken, Query()] = "today",
        zone_id: Annotated[str | None, Query(alias="zoneId")] = None,
    ) -> list[S.Breach]:
        if zone_id:
            return store.breaches(window_days(window), zone_id=zone_id)
        return store.breaches(window_days(window))

    @app.get("/breaches/{breach_id}/clip", tags=["intrusion"])
    async def get_breach_clip(breach_id: str, store: StoreDep):
        """Play the clip recorded for one detection.

        Same-origin on purpose: a `<video src>` cannot send an Authorization
        header, so the browser reaches this through the dev proxy exactly the
        way it reaches the camera streams. An absolute engine URL here would
        play for nobody.

        Everything that can go wrong is a 404 carrying the reason in words —
        replaced, failed, never recorded, or a file that is no longer on disk.
        None of them is a 500: the row is data, and a wrong one must not become
        a stack trace or a way to read the disk.
        """
        path, reason = store.clip_for_breach(breach_id)
        if path is None:
            raise HTTPException(404, reason)
        return FileResponse(path, media_type="video/mp4")

    @app.get("/intrusion/cameras", response_model=list[S.CameraView], tags=["intrusion"])
    async def get_intrusion_cameras(store: StoreDep) -> list[S.CameraView]:
        return store.intrusion_cameras()

    # --------------------------------------------------------------- weapons
    @app.get("/weapons/detections", response_model=list[S.WeaponDetection],
             tags=["weapons"])
    async def get_weapons(
        store: StoreDep,
        window: Annotated[WeaponWindowToken, Query()] = "last30",
    ) -> list[S.WeaponDetection]:
        """Detection history, dismissed ones included.

        False alarms are retained deliberately — the product's honesty claim
        depends on them staying visible. There is no delete endpoint.
        """
        # The clock is the site's, from the live store when there is one.
        # Demo mode has no store clock and falls back to the configured
        # offset, which is what every other endpoint does.
        clock = getattr(store, "clock", None) or clock_for(TZ_OFFSET_MINUTES)
        hours = getattr(getattr(store, "config", None), "hours", None)
        since, until = weapon_window(
            window, clock, getattr(hours, "term_from", ""))
        return store.weapons(since, until)

    @app.post("/weapons/{detection_id}/review", response_model=S.WeaponDetection,
              tags=["weapons"])
    async def review_weapon(
        detection_id: str, review: S.WeaponReview, store: StoreDep,
        user: auth_deps.CurrentUser,
    ) -> S.WeaponDetection:
        """The human gate. Nothing fans out until this is called.

        The detector alone never triggers a notification, a call or a lock.

        The reviewer is the **signed-in account**, not `review.actor`. The
        body's actor is ignored entirely: a caller must not be able to put
        somebody else's name against a verdict on a weapon.

        Not admin-only. Reviewing is an operator action — `/weapons` is
        deliberately absent from `ADMIN_WRITE_PREFIXES`, so IT support
        watching the cameras at night can clear a false alarm.
        """
        result = store.review_weapon(detection_id, review, reviewer=user.name)
        if result is None:
            # Two causes, one answer: unknown id, or somebody already
            # decided. Neither leaves anything here awaiting a decision.
            raise HTTPException(
                404, f"no detection {detection_id!r} awaiting review")
        return result

    @app.get("/weapons/{detection_id}/clip", tags=["weapons"],
             response_class=FileResponse)
    async def get_weapon_clip(detection_id: str, store: StoreDep):
        """Play the video recorded for one knife detection.

        Same-origin on purpose: a `<video src>` cannot send an Authorization
        header, so the browser reaches this through the dev proxy exactly the
        way it reaches the camera streams. An absolute engine URL here would
        play for nobody.

        Everything that can go wrong is a 404 carrying the reason in words —
        still recording, failed, expired, or a file that is no longer on
        disk. None of them is a 500: the row is data, and a wrong one must
        not become a stack trace or a way to read the disk.
        """
        path, reason = store.clip_for_weapon(detection_id)
        if path is None:
            raise HTTPException(404, reason)
        return FileResponse(path, media_type="video/mp4")

    @app.get("/weapons/cameras", response_model=list[S.CameraView], tags=["weapons"])
    async def get_weapon_cameras(store: StoreDep) -> list[S.CameraView]:
        return store.weapon_cameras()

    # ------------------------------------------------------------ attendance
    @app.get("/attendance", response_model=S.AttendanceResult, tags=["attendance"])
    async def get_attendance(
        store: StoreDep,
        mode: Annotated[str, Query(pattern="^(group|person)$")] = "group",
        subject: Annotated[str | None, Query(
            description="A group's name; left out means the whole site")] = None,
        date: Annotated[str | None, Query(
            description="ISO date; left out means today at the site")] = None,
        type: Annotated[
            S.PersonType | None,
            Query(description="Only this kind of person; the counts follow"),
        ] = None,
    ) -> S.AttendanceResult:
        return store.attendance(mode, subject or "", date or store.site_today(),
                                type=type.value if type else None)

    @app.get("/attendance/timesheet", response_model=S.Timesheet,
             response_model_by_alias=True, tags=["attendance"])
    async def get_attendance_timesheet(
        store: StoreDep,
        from_: Annotated[str, Query(alias="from", description="ISO date")],
        to: Annotated[str, Query(description="ISO date, 31 days or fewer after from")],
        type: Annotated[S.PersonType | None, Query()] = None,
        group: Annotated[str | None, Query()] = None,
    ) -> S.Timesheet:
        """Each person's working days in a range. Hours are first to last seen.

        422 for a bad or longer-than-31-day range, 503 when face recognition is
        not running. Manager only, by path (`/attendance`).
        """
        try:
            return store.timesheet(from_, to, type.value if type else None, group)
        except SubsystemUnavailable as exc:
            raise HTTPException(503, str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    @app.post("/attendance/excused", response_model=S.AttendanceRecord,
              tags=["attendance"])
    async def excuse_person(
        body: S.ExcuseRequest, store: StoreDep, user: auth_deps.AdminUser,
    ) -> S.AttendanceRecord:
        """Account for one person's absence on one day.

        Administrator-only by path (`/attendance`). The audit entry is written
        before the row. Refusals say plainly why: a day that has not happened
        (422), nobody of that id on that day's register (404), somebody who
        arrived or a day nothing was recorded (409), nothing to save into (503).
        """
        try:
            return store.excuse(body.person_id, body.date, user.name, body.reason)
        except SubsystemUnavailable as exc:
            raise HTTPException(503, str(exc)) from exc
        except NothingThere as exc:
            raise HTTPException(404, str(exc)) from exc
        except AlreadyBusy as exc:
            raise HTTPException(409, str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    @app.get("/attendance/week", response_model=list[S.AttendanceDay],
             tags=["attendance"])
    async def get_attendance_week(
        store: StoreDep,
        person: Annotated[str, Query(description="person id")],
        date: Annotated[str, Query(description="ISO date, the newest day")],
    ) -> list[S.AttendanceDay]:
        """Up to seven working days ending on `date`, newest first."""
        return store.week(person, date)

    @app.get(
        "/attendance/export",
        tags=["attendance"],
        summary="Attendance register as CSV",
        response_class=Response,
    )
    async def export_attendance(
        store: StoreDep,
        mode: Annotated[str, Query(pattern="^(group|person)$")] = "group",
        subject: Annotated[str, Query()] = "Everyone",
        date: Annotated[str | None, Query(
            description="ISO date; left out means today at the site")] = None,
        type: Annotated[S.PersonType | None, Query()] = None,
    ) -> Response:
        """The register for one day, as a spreadsheet.

        Exports what the page shows for that date and nothing more. Each row
        carries the confidence and the camera that made the identification, so
        a disputed mark can be traced back to the evidence rather than taken on
        faith — an attendance record a school acts on has to be auditable.

        Absences are exported as rows too. A register that silently omits the
        people it did not see is unusable as a register.
        """
        import csv
        import io as _io

        date = date or store.site_today()
        result = store.attendance(mode, subject, date,
                                  type=type.value if type else None)

        buffer = _io.StringIO()
        writer = csv.writer(buffer, lineterminator="\n")
        writer.writerow([
            "date", "name", "person_id", "type", "group", "status",
            "first_seen_local", "minutes_late", "camera", "confidence",
        ])

        offset = 0
        for record in result.records:
            seen_local = ""
            if record.seen_at:
                offset = record.seen_at.tz_offset_minutes
                local = record.seen_at.utc + timedelta(minutes=offset)
                seen_local = local.strftime("%Y-%m-%d %H:%M:%S")

            writer.writerow([
                result.date,
                record.person.name or "",
                record.person.id or "",
                record.person.type.value if record.person.type else "",
                record.group or "",
                record.status.value,
                seen_local,
                record.minutes_late if record.minutes_late is not None else "",
                record.location or "",
                f"{record.person.confidence:.3f}" if record.person.confidence else "",
            ])

        # A trailing summary so the numbers travel with the rows. Whoever opens
        # this in a week should not have to re-derive the totals.
        writer.writerow([])
        writer.writerow(["expected", result.expected])
        writer.writerow(["present", result.present])
        writer.writerow(["late", result.late])
        writer.writerow(["absent", result.absent])
        writer.writerow(["excused", result.excused])
        writer.writerow(["exported_utc", datetime.now(timezone.utc).isoformat(timespec="seconds")])
        writer.writerow(["timezone_offset_minutes", offset])

        safe = "".join(c if c.isalnum() or c in "-_" else "-" for c in subject)
        filename = f"attendance-{safe}-{result.date}.csv"

        return Response(
            content=buffer.getvalue(),
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="{filename}"',
                # Let the browser read the filename we chose on a cross-origin
                # fetch; without this the download is named after the endpoint.
                "Access-Control-Expose-Headers": "Content-Disposition",
            },
        )

    # -------------------------------------------------------------- counting
    @app.get("/count", response_model=S.CountResult, tags=["counting"])
    async def get_count(
        store: StoreDep,
        place: Annotated[str | None, Query(
            description="An area's name; left out means every area added up",
        )] = None,
        when: Annotated[str, Query(description="Right now | Today by hour | This week by day")] = "Right now",
    ) -> S.CountResult:
        return store.count(place or "All", when)

    # ----------------------------------------------------------------- track
    @app.post("/track", response_model=S.TrackResult, tags=["track"])
    async def track_person(
        query: S.TrackQuery,
        store: StoreDep,
        actor: Annotated[str, Query(description="who is searching")] = "unknown",
    ) -> S.TrackResult:
        """Reconstruct one person's day across cameras.

        SUPERSEDED by `GET /path/{person}`, and no longer called by this
        console. It rebuilds a path from every stored sighting, including the
        single-frame recognitions that were never good enough to claim; the
        anchor table `/path` reads only ever received stops whose evidence
        cleared the bar, so it cannot return a wrong leg by construction.

        Still served, because wire changes are additive only and something
        outside this repository may still be asking. Nothing here does.

        The audit row is committed BEFORE the result is returned — if the audit
        write fails, the search fails. `TrackResult.audit_id` is the receipt.
        """
        return store.track(query, actor)

    @app.post("/ask", response_model=S.AskAnswer, tags=["ask"])
    async def ask(
        body: S.AskRequest,
        store: StoreDep,
        user: auth_deps.CurrentUser,
        actor: Annotated[str, Query(description="who is asking")] = "unknown",
    ) -> S.AskAnswer:
        """Answer one plain-language question from one existing query.

        **Always 200.** Degradation is payload, never a 5xx (constitution rule
        7): "the cloud is unreachable" and "the counting subsystem is off" are
        answers about the system's state, not failures of this endpoint. The
        outcome field says which of the four states it is, and the note carries
        the reason.

        **Read-only.** Nothing here writes to any feature. The only thing this
        call creates is its own audit row, and that row is committed inside
        `store.ask` *before* the question is sent anywhere — so a question
        asked during an outage is still a question asked. `AskAnswer.audit_id`
        is the receipt.

        Deliberately not under `ADMIN_PREFIXES`: one path reaches thirteen
        queries, so a path rule cannot see what is about to run. The menu is
        instead restricted to what the weakest role can already read, and
        `test_ask.py` holds that line.
        """
        # Only when there is some, so a store (or a test's stand-in) written
        # before the conversation memory existed still answers a first question.
        extra = {"history": body.history} if body.history else {}
        return store.ask(body.question, actor, role=user.role, **extra)

    # -- past chats (spec 031 part 3) ---------------------------------------
    #
    # Every route takes the account from the session, never the request, so
    # nobody can list, read, overwrite or delete another person's chats. A
    # chat that is not yours is "not found", the same as one that never was.

    @app.get("/ask/chats", response_model=list[S.AskChatSummary], tags=["ask"])
    async def ask_chats(store: StoreDep, user: auth_deps.CurrentUser) -> list[S.AskChatSummary]:
        """Your past chats, newest first: at most 10."""
        return store.ask_chats(user.id)

    @app.get("/ask/chats/{chat_id}", response_model=S.AskChat, tags=["ask"])
    async def ask_chat(chat_id: str, store: StoreDep,
                       user: auth_deps.CurrentUser) -> S.AskChat:
        chat = store.ask_chat(user.id, chat_id)
        if chat is None:
            raise HTTPException(status_code=404, detail="no such chat")
        return chat

    # POST, not PUT: the consoles' HTTP client sends GET/POST/PATCH/DELETE.
    @app.post("/ask/chats/{chat_id}", response_model=S.AskChatSummary, tags=["ask"])
    async def save_ask_chat(chat_id: str, body: S.AskChatSave, store: StoreDep,
                            user: auth_deps.CurrentUser) -> S.AskChatSummary:
        """Save the open chat. Only your 10 newest are kept."""
        if not (1 <= len(chat_id) <= 64):
            raise HTTPException(status_code=400, detail="bad chat id")
        return store.save_ask_chat(user.id, chat_id, body)

    @app.delete("/ask/chats/{chat_id}", status_code=204, tags=["ask"])
    async def delete_ask_chat(chat_id: str, store: StoreDep,
                              user: auth_deps.CurrentUser) -> None:
        if not store.delete_ask_chat(user.id, chat_id):
            raise HTTPException(status_code=404, detail="no such chat")

    @app.post("/ask/refresh", response_model=S.AskRefresh, tags=["ask"])
    async def ask_refresh(
        body: S.AskRefreshRequest,
        store: StoreDep,
        user: auth_deps.CurrentUser,
    ) -> S.AskRefresh:
        """A live answer's figures, read again (spec 031 part 2).

        The chat calls this every few seconds while a live answer (a
        headcount, who is away from a station) is on screen. No model and no
        audit row: it is the same read the matching page polls. The role and
        licence rules are checked inside, as for a question.
        """
        if store._developer_mode("ask") == "off":
            raise HTTPException(status_code=503,
                                detail="Ask is switched off on this box.")
        try:
            return store.ask_refresh(body, role=user.role)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except SubsystemUnavailable as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.get("/ask/usage", response_model=S.AskUsage, tags=["ask"])
    async def ask_usage(store: StoreDep) -> S.AskUsage:
        """The site's Ask plan and the tokens used today.

        Read-only and open to every signed-in role: the meter under the chat
        is the same for everybody on the site. Always 200.
        """
        return store.ask_usage()

    # -- the video behind an answer -----------------------------------------
    #
    # Recorded video exactly as the recorder holds it: the 10-second clip
    # behind an answer row, or the whole asked range ("8:00 to 8:30"). Nothing
    # is fetched until somebody presses play, and every fetch is audited before
    # it starts. Open to every signed-in role, like watching the camera live.
    # Same 503 / 409 / 404 meanings as the Track legs it shares a runner with.

    @app.post("/ask/clips", response_model=S.LegJob, tags=["ask"])
    async def ask_clip(
        req: S.AskClipRequest, store: StoreDep, user: auth_deps.CurrentUser,
    ) -> S.LegJob:
        if store._developer_mode("ask") == "off":
            raise HTTPException(503, "Ask is switched off on this box.")
        try:
            return store.ask_clip(req, user.name)
        except SubsystemUnavailable as exc:
            raise HTTPException(503, str(exc)) from exc
        except AlreadyBusy as exc:
            raise HTTPException(409, str(exc)) from exc
        except NothingThere as exc:
            raise HTTPException(404, str(exc)) from exc

    @app.get("/ask/clips/{job_id}", response_model=S.LegJob, tags=["ask"])
    async def ask_clip_job(
        job_id: str, store: StoreDep, user: auth_deps.CurrentUser,
    ) -> S.LegJob:
        try:
            return store.ask_clip_job(job_id)
        except SubsystemUnavailable as exc:
            raise HTTPException(503, str(exc)) from exc
        except NothingThere as exc:
            raise HTTPException(404, str(exc)) from exc

    @app.get("/ask/clips/{job_id}/chunks/{index}", tags=["ask"])
    async def ask_clip_chunk(job_id: str, index: int, store: StoreDep):
        """One piece of an Ask clip. Same-origin, like every video here."""
        try:
            path, reason = store.ask_clip_chunk(job_id, index)
        except SubsystemUnavailable as exc:
            raise HTTPException(503, str(exc)) from exc
        if path is None:
            raise HTTPException(404, reason)
        return FileResponse(path, media_type="video/mp4")

    @app.get("/audit", response_model=list[S.AuditEntry], tags=["track"])
    async def get_audit(
        store: StoreDep, limit: Annotated[int, Query(ge=1, le=500)] = 50
    ) -> list[S.AuditEntry]:
        return store.audit(limit)

    # ---------------------------------------------------------------- system
    @app.get("/system/capabilities", response_model=list[S.Capability],
             tags=["system"])
    async def get_capabilities(store: StoreDep) -> list[S.Capability]:
        """What the console can honestly show, and why not otherwise.

        Every page checks this before rendering a number. A page cannot tell an
        empty register from a broken one — both arrive as zero rows — and
        guessing misleads either way: a real empty day read as a fault, or a
        dead subsystem read as "nobody came".

        200 always, like /system/health. A degraded engine is a state the UI
        renders, not an error it has to handle.
        """
        return store.capabilities()

    @app.get("/system/health", response_model=S.SystemHealth, tags=["system"])
    async def get_health(request: Request, store: StoreDep) -> S.SystemHealth:
        """Degradation arrives as payload, never as a 5xx.

        A camera down or a model unloaded are states the UI renders. This
        endpoint stays 200 even when everything it describes is broken.
        """
        health = store.health()
        try:
            remote_row = _remote_health(request)
        except Exception as exc:  # rule 7: a broken row, never a 5xx
            log.warning("remote health row failed: %s", type(exc).__name__)
            remote_row = S.RemoteHealth(state="not_connected",
                                        reason=f"The status could not be read ({type(exc).__name__}).")
        return health.model_copy(update={"remote": remote_row,
                                         "website": _website_status(request)})

    @app.get("/sources", response_model=list[S.CameraSource], tags=["system"])
    async def get_sources(store: StoreDep) -> list[S.CameraSource]:
        return store.sources()

    @app.post("/sources", response_model=S.CameraSource, tags=["system"], status_code=201)
    async def add_source(
        req: S.AddCameraRequest, store: StoreDep, user: auth_deps.AdminUser,
    ) -> S.CameraSource:
        """Add a camera and start watching it immediately.

        Persisted to the database, not written back into engine.yaml —
        rewriting a config file from a web request destroys its comments and
        turns a typo into a failed restart. The camera appears on every page
        at once because every page reads the same registry.

        Administrator-only, enforced by path in `auth/deps.py` whatever this
        console believes, and audited before the camera exists.
        """
        add = getattr(store, "add_camera", None)
        if not callable(add):
            raise HTTPException(503, "camera management needs the live engine")
        try:
            return add(req, user.name)
        except ValueError as exc:
            # A bad source string is the operator's typo, not a server fault.
            raise HTTPException(422, str(exc)) from exc

    @app.post("/sources/bulk", response_model=list[S.AddCameraOutcome], tags=["system"])
    async def add_sources(
        req: S.BulkAddRequest, store: StoreDep, user: auth_deps.AdminUser,
    ) -> list[S.AddCameraOutcome]:
        """Add several cameras at once, and say what happened to each.

        A recorder with sixteen working channels is sixteen adds, and the
        fourth failing says nothing about the other twelve. So this is always
        200 with one outcome per camera: a refused camera is payload, not a
        request failure, and the rest are still added.
        """
        bulk = getattr(store, "bulk_add", None)
        if not callable(bulk):
            raise HTTPException(503, "camera management needs the live engine")
        return bulk(req, user.name)

    @app.patch("/sources/{source_id}", response_model=S.EditCameraResult, tags=["system"])
    async def edit_source(
        source_id: str, req: S.EditCameraRequest, store: StoreDep,
        user: auth_deps.AdminUser,
    ) -> S.EditCameraResult:
        """Correct a camera without deleting it.

        Its id does not change, so everything recorded against it stays
        attached — which is the whole reason this exists rather than asking an
        operator to remove and re-add.
        """
        edit = getattr(store, "edit_camera", None)
        if not callable(edit):
            raise HTTPException(503, "camera management needs the live engine")
        try:
            result = edit(source_id, req, user.name)
        except SubsystemUnavailable as exc:
            # Nothing to edit in is not the same answer as no such camera.
            raise HTTPException(503, str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        if result is None:
            raise HTTPException(404, f"no camera {source_id!r}")
        return result

    @app.delete("/sources/{source_id}", tags=["system"], status_code=204)
    async def remove_source(
        source_id: str, store: StoreDep, user: auth_deps.AdminUser,
    ) -> Response:
        """Stop watching a camera.

        Soft delete: events already recorded against it are kept, because
        removing a camera should not erase the history it produced. Audited
        before the camera stops, and every feature unwatches it.
        """
        remove = getattr(store, "remove_camera", None)
        if not callable(remove):
            raise HTTPException(503, "camera management needs the live engine")
        if not remove(source_id, user.name):
            raise HTTPException(404, f"no camera {source_id!r}")
        return Response(status_code=204)

    @app.get("/sources/areas", response_model=list[str], tags=["system"])
    async def get_areas(store: StoreDep) -> list[str]:
        return store.areas()

    @app.post("/sources/scan", response_model=S.ScanResult, tags=["system"])
    async def scan_network(store: StoreDep) -> S.ScanResult:
        """Search the network for cameras, or say plainly that we cannot.

        A result rather than a bare list, because `[]` meant both "your
        network is empty" and "this engine cannot look", and the console
        rendered the first sentence for the second situation.
        """
        return store.scan()

    @app.post("/sources/dvr", response_model=S.DvrConnectResult, tags=["system"])
    async def connect_dvr(
        req: S.DvrConnectRequest, store: StoreDep
    ) -> S.DvrConnectResult:
        """Connect a recorder and enumerate its channels.

        Takes host and credentials — `connectDvr()` in api.ts currently takes no
        arguments, so that signature has to change. The credentials the operator
        types must actually reach the engine.
        """
        return store.connect_dvr(req)

    @app.post("/sources/test", response_model=S.TestConnectionResult, tags=["system"])
    async def test_connection(
        req: S.TestConnectionRequest, store: StoreDep
    ) -> S.TestConnectionResult:
        """Pull one frame from a candidate source.

        A failure comes back 200 with `ok: false` and a reason — the UI shows it
        inline next to the form, which an HTTP error status could not do.
        """
        return store.test_connection(req)

    # ------------------------------------------------------------- tracking
    #
    # The appearance id is the product here. It survives someone leaving the
    # frame and returning, and moving between cameras, without needing a face
    # at any point — so these endpoints exist to get that id onto the screen
    # live, rather than only into the database.

    def _tracking(request: Request):
        return getattr(request.app.state, "tracking", None)

    @app.get("/tracking/live", response_model=S.LiveTracking, tags=["track"])
    async def tracking_live(request: Request) -> S.LiveTracking:
        """Every body the tracker can see right now, on every tracked camera.

        Degradation is payload, not a 5xx: when tracking is not running the
        page shows why instead of an error, exactly like every other subsystem.
        """
        worker = _tracking(request)
        if worker is None:
            return S.LiveTracking(
                running=False,
                reason=getattr(request.app.state, "tracking_error", None)
                or "no camera has the 'track' feature switched on",
            )

        store = get_store()
        registry = request.app.state.registry
        offset = getattr(store, "_offset", 0)

        # Built from the same code that draws the tracking overlay, so the
        # page and the picture can never disagree about who is who. In
        # particular the name comes from a face seen INSIDE this body in this
        # frame — never from a stored binding, which is what previously put one
        # person's name on every body on the camera.
        # Through the store's public overlay, asking as the `track` feature.
        # This was `getattr(store, "_tracked_boxes", None)`, which reached into
        # a private method and quietly produced nothing when the store did not
        # happen to have one.

        out: list[S.TrackedIdentity] = []
        for camera_id in worker.cameras:
            worker.note_interest(camera_id)
            camera = registry.worker(camera_id) if registry else None
            camera_name = camera.config.name if camera else camera_id
            at = camera.last_frame().captured_at if (camera and camera.last_frame()) else None

            for box in store.overlay(camera_id, "track"):
                out.append(S.TrackedIdentity(
                    stable_id=box.track_id or "",
                    camera_id=camera_id,
                    camera_name=camera_name,
                    at=S.Instant(
                        utc=at or datetime.now(timezone.utc),
                        tz_offset_minutes=offset,
                    ),
                    box=box,
                    name=box.label,
                    # APPEARANCE: the body is here because clothing matched.
                    # A readable face is an annotation on top, not the reason.
                    match=S.MatchKind.APPEARANCE,
                ))

        return S.LiveTracking(running=True, cameras=list(worker.cameras), identities=out)

    # ------------------------------------------------------------------ path
    #
    # Operator work like the rest of /tracking, and audited for the same
    # reason: knowing who looked somebody up is the control that matters.

    @app.get("/path/{person}", response_model=S.PathSkeleton, tags=["track"])
    async def path_skeleton(
        person: str,
        store: StoreDep,
        user: auth_deps.CurrentUser,
        date: str | None = None,
        start: str | None = None,
        end: str | None = None,
    ) -> S.PathSkeleton:
        """Where somebody was, answered from the anchor table alone.

        `person` takes an id or a display name, the same rule
        `/people/{person}/history` follows, because names still travel in URLs.

        An empty `anchors` list comes back with a 200. Nobody being identified
        in that window is an answer — a different one from the system being
        unable to look, which is the 503.
        """
        # The SITE's today, never the browser's: a device in another
        # timezone must not decide which day a path is asked about.
        on = date or store.site().today
        try:
            return store.path_skeleton(person, on, user.name, start, end)
        except SubsystemUnavailable as exc:
            raise HTTPException(503, str(exc)) from exc
        except NothingThere as exc:
            raise HTTPException(404, str(exc)) from exc

    @app.post("/path/sweep/estimate", response_model=S.SweepEstimate, tags=["track"])
    async def sweep_estimate(
        req: S.SweepRequest, store: StoreDep, user: auth_deps.CurrentUser,
    ) -> S.SweepEstimate:
        """What that sweep would cost. Nothing runs, and nobody is looked at.

        Not audited on purpose: this is an operator finding out whether the
        question is affordable, not asking it. The audit entry belongs on the
        sweep itself, which is the thing that actually looks at people.
        """
        try:
            return store.sweep_estimate(req)
        except SubsystemUnavailable as exc:
            raise HTTPException(503, str(exc)) from exc
        except NothingThere as exc:
            raise HTTPException(404, str(exc)) from exc

    @app.post("/path/sweep", response_model=S.SweepJob, tags=["track"])
    async def start_sweep(
        req: S.SweepRequest, store: StoreDep, user: auth_deps.CurrentUser,
    ) -> S.SweepJob:
        """Run a sweep, if the same estimate says it is affordable.

        422 rather than 400 when it is too big: the request is well formed and
        the engine understood it perfectly — it is the amount of work that is
        refused, and the reason carries the arithmetic so the operator can
        narrow the window rather than guess.
        """
        try:
            return store.start_sweep(req, user.name)
        except SubsystemUnavailable as exc:
            raise HTTPException(503, str(exc)) from exc
        except NotAffordable as exc:
            raise HTTPException(422, str(exc)) from exc
        except AlreadyBusy as exc:
            raise HTTPException(409, str(exc)) from exc
        except NothingThere as exc:
            raise HTTPException(404, str(exc)) from exc

    @app.post("/path/sweep/stranger", response_model=S.SweepJob, tags=["track"])
    async def follow_stranger(
        req: S.StrangerRequest, store: StoreDep, user: auth_deps.CurrentUser,
    ) -> S.SweepJob:
        """Follow somebody who was never enrolled, from a body in a chunk.

        Every hit comes back as APPEARANCE and carries no name. That is not a
        gap to fill in later: a body matched by the colour of its clothes is
        evidence that the same body moved, and calling that an identification
        is the exact mistake this system is built to avoid.
        """
        try:
            return store.follow_stranger(req.point, req.sweep, user.name)
        except SubsystemUnavailable as exc:
            raise HTTPException(503, str(exc)) from exc
        except NotAffordable as exc:
            raise HTTPException(422, str(exc)) from exc
        except AlreadyBusy as exc:
            raise HTTPException(409, str(exc)) from exc
        except NothingThere as exc:
            raise HTTPException(404, str(exc)) from exc

    @app.get("/path/sweep/{job_id}", response_model=S.SweepJob, tags=["track"])
    async def get_sweep(
        job_id: str, store: StoreDep, user: auth_deps.CurrentUser,
    ) -> S.SweepJob:
        try:
            return store.sweep(job_id)
        except SubsystemUnavailable as exc:
            raise HTTPException(503, str(exc)) from exc
        except NothingThere as exc:
            raise HTTPException(404, str(exc)) from exc

    @app.delete("/path/sweep/{job_id}", response_model=S.SweepJob, tags=["track"])
    async def stop_sweep(
        job_id: str, store: StoreDep, user: auth_deps.CurrentUser,
    ) -> S.SweepJob:
        """Stop it. Stopped means stopped — the hits so far are what it found,
        never dressed up as everything there was."""
        try:
            return store.stop_sweep(job_id, user.name)
        except SubsystemUnavailable as exc:
            raise HTTPException(503, str(exc)) from exc
        except NothingThere as exc:
            raise HTTPException(404, str(exc)) from exc

    @app.post("/path/legs", response_model=S.LegJob, tags=["track"])
    async def start_leg(
        req: S.LegRequest, store: StoreDep, user: auth_deps.CurrentUser,
    ) -> S.LegJob:
        """Fetch and process the video behind one stop.

        Returns immediately with a queued job. Chunks appear in `chunkUrls`
        as they land, and the page plays the first without waiting for the
        last — which is the whole reason this is a job and not a download.

        503 when there is no archive to fetch from, 409 when the runner is
        already doing as much as it will honestly promise.
        """
        try:
            return store.start_leg(req, user.name)
        except SubsystemUnavailable as exc:
            raise HTTPException(503, str(exc)) from exc
        except AlreadyBusy as exc:
            raise HTTPException(409, str(exc)) from exc
        except NothingThere as exc:
            raise HTTPException(404, str(exc)) from exc

    @app.get("/path/legs/{job_id}", response_model=S.LegJob, tags=["track"])
    async def get_leg(
        job_id: str, store: StoreDep, user: auth_deps.CurrentUser,
    ) -> S.LegJob:
        try:
            return store.leg(job_id)
        except SubsystemUnavailable as exc:
            raise HTTPException(503, str(exc)) from exc
        except NothingThere as exc:
            raise HTTPException(404, str(exc)) from exc

    @app.get("/path/legs/{job_id}/chunks/{index}", tags=["track"])
    async def get_leg_chunk(job_id: str, index: int, store: StoreDep):
        """One processed piece of a leg.

        Same-origin for the same reason breach clips are: a `<video src>`
        cannot send an Authorization header, so the browser reaches this
        through the dev proxy exactly as it reaches the camera streams.

        Everything that can go wrong is a 404 with the reason in words —
        not built yet, replaced by newer legs, or a file no longer on disk.
        None of them is a 500: a job id is data, and a wrong one must not
        become a stack trace or a way to read the disk.
        """
        try:
            path, reason = store.leg_chunk(job_id, index)
        except SubsystemUnavailable as exc:
            raise HTTPException(503, str(exc)) from exc
        if path is None:
            raise HTTPException(404, reason)
        return FileResponse(path, media_type="video/mp4")

    # -- following one person, live ------------------------------------------
    #
    # Operator work, not administrator work: an `it` account can follow and
    # record. Every one of these is audited instead, which is the control that
    # actually matters here — knowing who watched whom.
    #
    # Three refusals, three different meanings, and they must not be collapsed:
    #   503  tracking is not running at all
    #   404  nobody is standing where you clicked (try again, they moved)
    #   409  a follow is already open (the reply says which)

    def _follow_or_http(call):
        """Run a store call and turn its refusals into the right status."""
        try:
            return call()
        except SubsystemUnavailable as exc:
            raise HTTPException(503, str(exc)) from exc
        except AlreadyBusy as exc:
            raise HTTPException(409, str(exc)) from exc
        except NothingThere as exc:
            raise HTTPException(404, str(exc)) from exc

    @app.post("/tracking/follow", response_model=S.FollowView, tags=["track"])
    async def follow_start(
        req: S.FollowRequest, store: StoreDep, user: auth_deps.CurrentUser,
    ) -> S.FollowView:
        """Follow whichever body is under that point.

        `x` and `y` are fractions of the frame, so the console never needs to
        know the camera's resolution.
        """
        return _follow_or_http(
            lambda: store.follow_start(req.camera_id, req.x, req.y, user.name)
        )

    @app.get("/tracking/follow", response_model=S.FollowView, tags=["track"])
    async def follow_current(store: StoreDep, user: auth_deps.CurrentUser) -> S.FollowView:
        """The follow as it stands. The page polls this once a second.

        404 when nothing is being followed — that is a state the page handles,
        not an error, and it is how a follow that ended server-side (the timer
        ran out, the track was lost) reaches a browser that was not asked.
        """
        view = store.follow_view()
        if view is None:
            raise HTTPException(404, "Nothing is being followed.")
        return view

    @app.delete("/tracking/follow", response_model=S.FollowView, tags=["track"])
    async def follow_stop(store: StoreDep, user: auth_deps.CurrentUser) -> S.FollowView:
        view = _follow_or_http(lambda: store.follow_end(user.name))
        if view is None:
            raise HTTPException(404, "Nothing is being followed.")
        return view

    @app.post("/tracking/follow/record", response_model=S.FollowView, tags=["track"])
    async def follow_record_start(
        req: S.FollowRecordRequest, store: StoreDep, user: auth_deps.CurrentUser,
    ) -> S.FollowView:
        """Record the followed person, one segment per camera they cross.

        A timer stops it server-side, as does losing the track. Closing the
        tab therefore cannot leave a camera recording, which a web-driven stop
        could not promise.
        """
        return _follow_or_http(
            lambda: store.follow_record_start(req.timer_seconds, user.name)
        )

    @app.delete("/tracking/follow/record", response_model=S.FollowView, tags=["track"])
    async def follow_record_stop(
        store: StoreDep, user: auth_deps.CurrentUser,
    ) -> S.FollowView:
        return _follow_or_http(lambda: store.follow_record_stop(user.name))

    @app.post("/tracking/{stable_id}/correct", tags=["track"], status_code=204)
    async def tracking_correct(stable_id: str, request: Request) -> Response:
        """The operator says this body is not who we claim.

        The rows stay — a body really was there. Only the claim about who it
        was is withdrawn, and the tracker issues a fresh identity so the
        mistake does not travel forward.
        """
        worker = _tracking(request)
        if worker is None:
            raise HTTPException(503, "tracking is not running")
        worker.correct(stable_id)
        return Response(status_code=204)

    # ------------------------------------------------------------- enrolment
    #
    # Photos are staged in memory and only written to the gallery on commit.
    # An abandoned enrolment therefore leaves no trace, and there is never a
    # half-enrolled person who fails recognition for reasons nobody can see.
    #
    # No endpoint here accepts or returns image data beyond the upload itself.
    # The browser keeps its own thumbnails; the engine embeds and drops.

    def _enrolment(request: Request):
        service = getattr(request.app.state, "enrolment", None)
        if service is None:
            reason = getattr(request.app.state, "enrolment_error", None)
            raise HTTPException(
                503,
                reason or "enrolment is not available: the face model did not load",
            )
        return service

    def _session_view(session) -> S.EnrolmentSessionView:
        from vg.identity.enrolment import REQUIRED_PHOTOS

        return S.EnrolmentSessionView(
            id=session.id,
            name=session.name,
            type=session.type,
            person_id=session.person_id,
            group=session.group,
            detail=session.detail,
            photos=[
                S.EnrolmentPhoto(
                    id=p.id, usable=p.usable, score=p.score,
                    face_pixels=p.face_pixels, confidence=p.confidence,
                    similarity=p.similarity, yaw=p.yaw, note=p.note, source=p.source,
                    reason=p.reason, reason_value=p.reason_value,
                )
                for p in session.photos
            ],
            usable_count=len(session.usable),
            required_count=REQUIRED_PHOTOS,
            ready=session.ready,
            advice=session.advice,
        )

    def _decode(data: bytes):
        """Bytes to BGR, or a 422 the operator can act on."""
        import cv2
        import numpy as np

        if not data:
            raise HTTPException(422, "empty upload")

        image = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
        if image is None:
            raise HTTPException(422, "could not read that image - JPEG or PNG only")
        return image

    def _stamp(when):
        """An instant carrying the SITE's offset for that moment.

        Asked per instant rather than held from startup: an offset cached at
        boot is an hour wrong from the last Friday in October until somebody
        restarts the engine, and nothing says so.
        """
        if when is None:
            return None
        clock = getattr(get_store(), "clock", None)
        offset = clock.offset_minutes(when) if clock is not None else 0
        return S.Instant(utc=when, tz_offset_minutes=offset)

    @app.get("/enrolment/preview/{camera_id}", response_model=S.EnrolmentPreview,
             tags=["enrolment"])
    async def enrolment_preview(camera_id: str, request: Request) -> S.EnrolmentPreview:
        """The faces in the camera's latest frame, for the live overlay.

        Detection runs here, in the request, on the frame the camera already
        has — no worker, no thread, and nothing running at all when nobody is
        on the enrolment page. The console polls this a few times a second
        while a session is open and stops when the page is left.

        No name and no match cross this boundary. The recognition worker's
        boxes were the tempting alternative and are the wrong answer twice
        over: they only exist on cameras with the `attendance` feature, and
        enrolment must work from any camera (a feature may never require
        another one); and they carry names, which an enrolment preview must
        never display.
        """
        service = _enrolment(request)

        registry = getattr(request.app.state, "registry", None)
        worker = registry.worker(camera_id) if registry else None
        if worker is None:
            raise HTTPException(404, f"no camera {camera_id!r}")

        frame = worker.last_frame()
        if frame is None or worker.status != "ok":
            # Could not look, which is a different answer from having looked
            # and found nobody. The page draws NO SIGNAL for this one.
            return S.EnrolmentPreview(camera_id=camera_id, at=None, offline=True)

        return S.EnrolmentPreview(
            camera_id=camera_id,
            at=_stamp(frame.captured_at),
            offline=False,
            faces=[S.PreviewFace(**face) for face in service.preview(frame)],
        )

    @app.post("/enrolment/sessions", response_model=S.EnrolmentSessionView,
              tags=["enrolment"], status_code=201)
    async def start_enrolment(
        req: S.StartEnrolmentRequest, request: Request
    ) -> S.EnrolmentSessionView:
        """Begin enrolling someone. Writes nothing to the gallery."""
        service = _enrolment(request)
        try:
            session = service.start(
                name=req.name, type=req.type.value,
                group=req.group, detail=req.detail, person_id=req.person_id,
                profile=(req.profile.model_dump(exclude_unset=True)
                         if req.profile is not None else None),
            )
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        return _session_view(session)

    @app.get("/enrolment/sessions/{session_id}",
             response_model=S.EnrolmentSessionView, tags=["enrolment"])
    async def get_enrolment(session_id: str, request: Request) -> S.EnrolmentSessionView:
        session = _enrolment(request).session(session_id)
        if session is None:
            raise HTTPException(404, "no such enrolment session, or it expired")
        return _session_view(session)

    @app.post("/enrolment/sessions/{session_id}/photos",
              response_model=S.EnrolmentSessionView, tags=["enrolment"])
    async def add_enrolment_photo(
        session_id: str, request: Request, file: UploadFile = File(...)
    ) -> S.EnrolmentSessionView:
        """Assess one uploaded photo and stage it if it is worth keeping.

        Returns the whole session rather than just the photo: the advice line
        and the ready flag both depend on the *set*, so returning one photo
        would force the UI to re-fetch immediately every time.

        A rejected photo is a 200 with `usable: false` and a reason, not an
        error status — the operator needs to see why on screen, next to the
        thumbnail, and an HTTP error cannot carry that.
        """
        service = _enrolment(request)
        image = _decode(await file.read())
        try:
            service.add_photo(session_id, image, source=file.filename or "upload")
        except KeyError:
            raise HTTPException(404, "no such enrolment session, or it expired") from None
        return _session_view(service.session(session_id))

    @app.post("/enrolment/sessions/{session_id}/capture",
              response_model=S.EnrolmentSessionView, tags=["enrolment"])
    async def capture_enrolment_photo(
        session_id: str, request: Request, camera_id: str
    ) -> S.EnrolmentSessionView:
        """Take the camera's current frame and assess it.

        Enrolling from the actual entrance camera, at its real mounting angle
        and lighting, produces markedly better recognition than a laptop webcam
        — the enrolment then matches the conditions the person will be seen in.
        """
        service = _enrolment(request)
        registry = request.app.state.registry
        worker = registry.worker(camera_id) if registry else None
        if worker is None:
            raise HTTPException(404, f"no camera {camera_id!r}")

        frame = worker.last_frame()
        if frame is None:
            raise HTTPException(503, f"camera {camera_id!r} has not delivered a frame")

        try:
            service.add_photo(session_id, frame.image, source=f"camera:{camera_id}")
        except KeyError:
            raise HTTPException(404, "no such enrolment session, or it expired") from None
        return _session_view(service.session(session_id))

    @app.delete("/enrolment/sessions/{session_id}/photos/{photo_id}",
                response_model=S.EnrolmentSessionView, tags=["enrolment"])
    async def remove_enrolment_photo(
        session_id: str, photo_id: str, request: Request
    ) -> S.EnrolmentSessionView:
        service = _enrolment(request)
        try:
            if not service.remove_photo(session_id, photo_id):
                raise HTTPException(404, f"no photo {photo_id!r} in this session")
        except KeyError:
            raise HTTPException(404, "no such enrolment session, or it expired") from None
        return _session_view(service.session(session_id))

    @app.post("/enrolment/sessions/{session_id}/commit",
              response_model=S.DirectoryPerson, tags=["enrolment"])
    async def commit_enrolment(
        session_id: str, request: Request, store: StoreDep,
        user: auth_deps.AdminUser,
    ) -> S.DirectoryPerson:
        """Write the person and their vectors to the gallery.

        Refuses below the photo floor with a 422 the UI shows inline. The Save
        button is disabled until `ready`, so reaching this is either a stale tab
        or a direct API call — both deserve the same honest refusal.
        """
        service = _enrolment(request)
        staged = service.session(session_id)
        if staged is None:
            raise HTTPException(404, "no such enrolment session, or it expired")
        # Written before the person is, like every other change here: a commit
        # that then fails leaves an audited attempt, never a person nobody can
        # say who added.
        # A profile that cannot be saved is refused BEFORE the person is
        # written, so nobody is enrolled with half of what was asked.
        _pickup_call(store.check_enrolment_profile, staged.type, staged.profile)
        store.note_enrolment(user.name, staged.name, staged.group,
                             len(staged.usable))
        try:
            person = service.commit(session_id)
        except KeyError:
            raise HTTPException(404, "no such enrolment session, or it expired") from None
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        # Written after the person exists (the tables point at the gallery's
        # person); audited first inside. A failure here leaves a person with
        # no links, which reads "not authorised": the safe direction.
        _pickup_call(store.apply_enrolment_profile, person.id,
                     staged.profile, user.name)

        return S.DirectoryPerson(
            id=person.id, name=person.name, type=S.PersonType(person.type),
            group=person.group, detail=person.detail,
            photo_on_file=person.photo_on_file,
        )

    @app.delete("/enrolment/sessions/{session_id}", tags=["enrolment"],
                status_code=204)
    async def cancel_enrolment(session_id: str, request: Request) -> Response:
        """Discard an enrolment. Nothing was committed, so nothing is undone."""
        if not _enrolment(request).cancel(session_id):
            raise HTTPException(404, "no such enrolment session, or it expired")
        return Response(status_code=204)

    # ------------------------------------------------------------- directory
    @app.get("/people", response_model=list[S.DirectoryPerson], tags=["people"])
    async def get_people(store: StoreDep) -> list[S.DirectoryPerson]:
        return store.people()

    @app.delete("/people/{person_id}", tags=["people"], status_code=204)
    async def remove_person(
        person_id: str, store: StoreDep, user: auth_deps.AdminUser,
    ) -> Response:
        """Remove somebody from the system.

        Administrator-only, enforced by path in `auth/deps.py` whatever this
        console believes, and audited before anything is deleted. Their face
        vectors go with them, so the cameras stop naming them from the next
        frame without a restart.

        Sightings are deliberately kept — stored, unreachable from any page,
        awaiting P3's erasure. Audit entries are never deleted at all.
        """
        try:
            removed = store.remove_person(person_id, user.name)
        except SubsystemUnavailable as exc:
            # Nothing to remove from is not the same answer as no such person.
            # A 404 would send an administrator hunting for somebody who is
            # perfectly present on a system where recognition is not running.
            #
            # Only this exception. Catching RuntimeError at large would dress
            # a genuinely broken delete up as a missing subsystem, and the
            # operator would go looking at the wrong thing.
            raise HTTPException(503, str(exc)) from exc

        if not removed:
            raise HTTPException(404, f"no person {person_id!r}")
        return Response(status_code=204)

    @app.get("/groups", response_model=list[S.GroupSummary], tags=["people"])
    async def get_groups(store: StoreDep) -> list[S.GroupSummary]:
        return store.groups()

    @app.get("/groups/{name}", response_model=S.GroupDetail, tags=["people"])
    async def get_group(name: str, store: StoreDep) -> S.GroupDetail:
        group = store.group(name)
        if group is None:
            raise HTTPException(404, f"no group {name!r}")
        return group

    @app.get("/people/{person}/history", response_model=S.PersonHistory,
             tags=["people"])
    async def get_history(person: str, store: StoreDep) -> S.PersonHistory:
        """`person` accepts an id or a display name.

        Names are the current key and they travel in URLs, which breaks on
        duplicates. Accepting both lets the UI migrate to ids without a flag day.
        """
        history = store.history(person)
        if history is None:
            raise HTTPException(404, f"no person {person!r}")
        return history

    @app.get("/users", response_model=list[S.User], tags=["people"])
    async def get_users(store: StoreDep) -> list[S.User]:
        return store.users()

    @app.post("/users", response_model=S.User, status_code=201, tags=["people"])
    async def create_user(body: S.UserCreate, store: StoreDep,
                          user: auth_deps.CurrentUser) -> S.User:
        """A manager makes an account (spec 038). Replaces open sign-up.

        Admin-only by path (`/users`). The audit entry is written by the
        store before the account is. 422 for a bad name, email or short
        password; 409 for an address that already has an account; 503 when
        accounts are not running.
        """
        name = body.name.strip()
        email = body.email.strip()
        if not name or len(name) > MAX_NAME:
            raise HTTPException(422, f"Enter a name, up to {MAX_NAME} characters.")
        if not _looks_like_an_email(email):
            raise HTTPException(422, "Enter a valid email address.")
        try:
            return store.create_user(user.name, name=name, email=email,
                                     role=body.role.value, password=body.password)
        except WeakPassword as weak:
            raise HTTPException(422, str(weak)) from weak
        except EmailTaken as taken:
            raise HTTPException(409, str(taken)) from taken
        except SubsystemUnavailable as exc:
            raise HTTPException(503, str(exc)) from exc

    @app.patch("/users/{user_id}", response_model=S.User, tags=["people"])
    async def set_user_role(
        user_id: str, body: S.UserRoleUpdate, store: StoreDep,
        user: auth_deps.CurrentUser,
    ) -> S.User:
        """Change an account's role, under the signed-in account's name.

        Admin-only by path (`/users`). Audited by the store before anything
        changes. 404 for an unknown id; 409, with a sentence, when it would
        leave no enabled administrator.
        """
        try:
            return store.set_user_role(user.name, user_id, body.role.value)
        except KeyError:
            raise HTTPException(404, f"no account {user_id!r}") from None
        except LastAdmin as exc:
            raise HTTPException(409, str(exc)) from None

    # --------------------------------------------------------- vehicle gate
    #
    # Everything under /vehicles is admin-WRITE by path (`auth/deps.py`), so
    # a guard can read the register and the log and change neither. That is
    # one line in one file rather than a decorator per endpoint, because the
    # endpoint somebody forgets to decorate is the one that leaks.

    @app.get("/vehicles/summary", response_model=S.GateSummary, tags=["vehicles"])
    async def vehicle_summary(store: StoreDep) -> S.GateSummary:
        """The Live tiles.

        Always 200, including when nothing is running: the counts are
        optional and `reason` carries the why. A tile with no number renders
        that reason; a tile showing 0 would be claiming a measurement.
        """
        return store.vehicle_summary()

    @app.get("/vehicles/passes", response_model=list[S.VehiclePass],
             tags=["vehicles"])
    async def vehicle_passes(
        store: StoreDep,
        limit: int = Query(100, ge=1, le=1000),
        plate: str = "",
        gate: int | None = None,
        direction: str = "",
        status: str = "",
        day: str = "",
        q: str = "",
        days: int | None = Query(None, ge=1, le=31),
        exact: bool = False,
    ) -> list[S.VehiclePass]:
        """The pass log, newest first.

        `q` searches the plate (either digit system) and the owner. `days` is
        a window of that many days ending at the end of `day` (or today);
        without it nothing changes. `exact` makes `plate` mean that plate.
        """
        try:
            return store.vehicle_passes(limit=limit, plate=plate, gate=gate,
                                        direction=direction, status=status,
                                        day=day, q=q, days=days, exact=exact)
        except ValueError:
            raise HTTPException(
                422, f"{day!r} is not a date. Use YYYY-MM-DD.") from None

    @app.get("/vehicles/cameras", response_model=list[S.CameraView],
             tags=["vehicles"])
    async def vehicle_cameras(store: StoreDep) -> list[S.CameraView]:
        """Gate cameras only. A camera with no gate number watches no gate."""
        return store.vehicle_cameras()

    @app.get("/vehicles/reader", response_model=S.GateReaderNow,
             tags=["vehicles"])
    async def vehicle_reader(store: StoreDep, request: Request) -> S.GateReaderNow:
        """Every read attempt, including the ones that came to nothing.

        Readable by any signed-in user: this is the tool for working out
        whether a gate is failing because of the camera, the model, or a
        stopped subsystem, and the person standing at the gate is a guard.

        **Boosts the reader, exactly like a tile overlay poll does.** Without
        it the card sits at the camera's idle rate while somebody watches it
        and three-frames-to-agree never happens - the same failure that made
        plates unreadable from the tiles until 24 Aug. Nothing else here
        wakes plate reading up, so this call has to.
        """
        vehicles = getattr(request.app.state, "vehicles", None)
        if vehicles is not None:
            for camera in getattr(vehicles, "cameras", ()):
                vehicles.note_interest(camera)
        return store.vehicle_reader()

    def _for_day(method, day: str):
        """Call a day-scoped store method, turning a bad date into a 422.

        **Never falls back to today.** A malformed date that quietly returned
        today's figures would answer a question nobody asked, and the operator
        would read Tuesday's chart believing it was the day they picked.
        """
        try:
            return method(day)
        except ValueError:
            raise HTTPException(
                422, f"{day!r} is not a date. Use YYYY-MM-DD.") from None

    @app.get("/vehicles/traffic", response_model=list[S.TrafficHour],
             tags=["vehicles"])
    async def vehicle_traffic(store: StoreDep,
                              day: str = "") -> list[S.TrafficHour]:
        """One day's entries and exits by hour — the Movements chart.

        Hours with nothing in them are absent rather than zero, and a day
        nothing drove through is an empty list. A row of flat bars would be a
        drawing of data that does not exist.
        """
        return _for_day(store.vehicle_traffic, day)

    @app.get("/vehicles/cameras/{camera_id}/crop", tags=["vehicles"])
    async def vehicle_crop(camera_id: str, store: StoreDep) -> Response:
        """A photograph of the plate this camera is reading right now.

        The clearest frame of that car so far, not the latest — the same one
        the pass will be filed with, so what an operator watches is what gets
        recorded.

        404 when no car is in view, which is the ordinary state of a gate and
        not an error; the console simply shows nothing. `no-store` because the
        picture changes as the car moves and a cached crop of the last car
        would be exactly the sort of stale-shown-as-live this product refuses.
        """
        crop = store.vehicle_crop(camera_id)
        if crop is None:
            raise HTTPException(404, "No car is being read at this camera.")
        return Response(content=crop, media_type="image/jpeg",
                        headers={"Cache-Control": "no-store"})

    @app.get("/vehicles/alphabet", response_model=S.PlateAlphabet,
             tags=["vehicles"])
    async def plate_alphabet(store: StoreDep) -> S.PlateAlphabet:
        """What a plate may contain, and what the reader mixes up.

        Readable by anyone signed in: it is the correction picker's vocabulary
        and a guard is who does the correcting.
        """
        return store.plate_alphabet()

    @app.patch("/vehicles/passes/{pass_id}/plate",
               response_model=S.VehiclePass, tags=["vehicles"])
    async def correct_plate(pass_id: str, body: S.PlateCorrection,
                            store: StoreDep,
                            user: auth_deps.CurrentUser) -> S.VehiclePass:
        """Type in the plate after looking at the photograph.

        Administrator only, by the same path rule as the rest of `/vehicles` —
        this rewrites what the gate log says a car was, which is a bigger act
        than clearing an alert.

        The correction **outranks the reader from then on**: an automatic
        amendment as the car approaches will not overwrite it. Somebody looked
        at the picture.
        """
        try:
            updated = store.correct_plate(pass_id, body.plate, user.name)
        except SubsystemUnavailable as exc:
            raise HTTPException(503, str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        if updated is None:
            raise HTTPException(404, f"no pass {pass_id!r}")
        return updated

    @app.get("/vehicles/alerts", response_model=list[S.GateAlert],
             tags=["vehicles"])
    async def vehicle_alerts(store: StoreDep) -> list[S.GateAlert]:
        """Today's passes still waiting for a person, newest first.

        Facts, not sentences: the console builds the wording from these
        fields, because `format.ts` owns every rendered string.
        """
        return store.vehicle_alerts()

    @app.post("/vehicles/alerts/{pass_id}/dismiss", tags=["vehicles"])
    async def dismiss_alert(pass_id: str, store: StoreDep,
                            user: auth_deps.CurrentUser,
                            action_taken: bool = False) -> dict:
        """Clear one alert, under the name of whoever cleared it.

        **The one write under `/vehicles` a guard may make**, carved out by
        path in `auth/deps.py`. The person standing at the gate is a guard,
        and an alert that only an administrator can clear piles up all shift
        until nobody reads it. What a guard still cannot do is act on it:
        registering a car or renewing a permit are register writes and stay
        administrator-only.

        409, not 404, on a second dismissal: the alert existed and somebody
        has already dealt with it, which is a different fact from "no such
        pass" and reads differently to whoever hits it.
        """
        try:
            cleared = store.dismiss_alert(pass_id, user.name, action_taken)
        except SubsystemUnavailable as exc:
            # "Nothing is running" is not the same answer as "not found", and
            # neither is a 500. Rule 7: degradation is payload with a reason.
            raise HTTPException(503, str(exc)) from exc
        except KeyError:
            raise HTTPException(404, f"no pass {pass_id!r}") from None
        if not cleared:
            raise HTTPException(409, "That alert has already been dismissed.")
        return {"ok": True}

    @app.post("/vehicles/visits/{entry_pass_id}/gone",
              response_model=S.GoneResult, tags=["vehicles"])
    async def mark_gone(entry_pass_id: str, store: StoreDep,
                        user: auth_deps.CurrentUser) -> S.GoneResult:
        """End a visit by hand: "this car is gone".

        Open to a guard and to IT by an anchored path pattern in
        `auth/deps.py`: it is the person on duty saying what they can see, not
        a change to the register. The audit entry is written before the mark.

        200 with `changed: false` when the visit was no longer open (the car
        left meanwhile). 404 for no such pass, or an exit pass.
        """
        try:
            return store.mark_gone(entry_pass_id, user.name)
        except SubsystemUnavailable as exc:
            raise HTTPException(503, str(exc)) from exc
        except KeyError:
            raise HTTPException(404, f"no entry pass {entry_pass_id!r}") from None

    @app.get("/vehicles/passes/{pass_id}/snapshot", tags=["vehicles"])
    async def vehicle_snapshot(pass_id: str, request: Request):
        """The photograph kept with one pass.

        404 when the image has aged out at thirty days. **The pass itself
        still exists** - the time, gate, plate and status are the record and
        are kept for good, so this is "the photo is gone", never "the pass is
        gone".
        """
        store = getattr(request.app.state, "vehicle_store", None)
        if store is None:
            raise HTTPException(503, "The vehicle log is not available.")

        record = store.pass_by_id(pass_id)
        if record is None:
            raise HTTPException(404, f"no pass {pass_id!r}")
        if not record.snapshot or not Path(record.snapshot).is_file():
            raise HTTPException(
                404, "The photograph for this pass has passed its retention "
                     "and been deleted. The pass itself is kept.")
        return FileResponse(record.snapshot, media_type="image/jpeg")

    @app.get("/vehicles/register", response_model=list[S.RegisteredVehicle],
             tags=["vehicles"])
    async def vehicle_register(store: StoreDep, q: str = "",
                               category: str = "") -> list[S.RegisteredVehicle]:
        """The register. A guard may read it; only an admin may change it."""
        return store.vehicle_register(q, category)

    @app.get("/vehicles/template", tags=["vehicles"])
    async def vehicle_template():
        """The blank import template, with one example row.

        A CSV rather than an .xlsx: Excel opens it, LibreOffice opens it, and
        it needs no library to produce - so downloading the template works on
        a machine where the importer itself would not.
        """
        from vg.events.vehicles import template_csv

        return Response(
            content=template_csv(),
            media_type="text/csv",
            headers={"Content-Disposition":
                     "attachment; filename=vehicle-register-template.csv"},
        )

    @app.post("/vehicles/register", response_model=S.RegisteredVehicle,
              status_code=201, tags=["vehicles"])
    async def add_vehicle(body: S.VehicleRegistration,
                          store: StoreDep, user: auth_deps.CurrentUser):
        """Register a vehicle. 409 when that plate is already on the list."""
        from vg.events.vehicles import PlateTaken

        try:
            return store.add_vehicle(body, user.name)
        except PlateTaken as taken:
            raise HTTPException(409, str(taken)) from taken
        except ValueError as bad:
            raise HTTPException(400, str(bad)) from bad

    @app.patch("/vehicles/register/{vehicle_id}",
               response_model=S.RegisteredVehicle, tags=["vehicles"])
    async def edit_vehicle(vehicle_id: str, body: S.VehicleRegistration,
                           store: StoreDep, user: auth_deps.CurrentUser):
        """Change an entry. Applies from the car's next pass; recorded passes
        are not altered."""
        from vg.events.vehicles import PlateTaken

        try:
            updated = store.edit_vehicle(vehicle_id, body, user.name)
        except PlateTaken as taken:
            raise HTTPException(409, str(taken)) from taken
        except ValueError as bad:
            raise HTTPException(400, str(bad)) from bad
        if updated is None:
            raise HTTPException(404, f"no vehicle {vehicle_id!r}")
        return updated

    @app.delete("/vehicles/register/{vehicle_id}", tags=["vehicles"])
    async def remove_vehicle(vehicle_id: str, store: StoreDep,
                             user: auth_deps.CurrentUser) -> dict:
        """Remove an entry. **The car's passes are kept.**

        From its next pass it is logged as not registered. It still passes and
        is still photographed - the software never blocks anything.
        """
        if not store.remove_vehicle(vehicle_id, user.name):
            raise HTTPException(404, f"no vehicle {vehicle_id!r}")
        return {"ok": True}

    @app.get("/vehicles/import/last", response_model=S.VehicleImportRun,
             tags=["vehicles"])
    async def last_import(store: StoreDep) -> S.VehicleImportRun:
        """The most recent register import.

        **404 when nobody has ever imported anything**, and that is the point:
        the console then shows no "last import" line at all rather than a row
        of zeros. "0 rows imported" reads as a failed import rather than as an
        import that never happened.
        """
        run = store.last_import()
        if run is None:
            raise HTTPException(404, "Nothing has been imported yet.")
        return run

    @app.post("/vehicles/import", response_model=S.VehicleImportResult,
              tags=["vehicles"])
    async def import_vehicles(store: StoreDep, user: auth_deps.CurrentUser,
                              file: UploadFile = File(...)):
        """Load a spreadsheet into the register.

        Never partial-silent: the result names every rejected row and why, so
        an office cannot believe a list is loaded and find out at the gate.
        """
        data = await file.read()
        try:
            return store.import_vehicles(file.filename or "upload.csv",
                                         data, user.name)
        except RuntimeError as exc:
            # openpyxl absent. Say which format still works rather than 500.
            raise HTTPException(400, str(exc)) from exc


    @app.get("/vehicles/gates", response_model=list[S.GateTotals],
             tags=["vehicles"])
    async def vehicle_gates(store: StoreDep,
                            day: str = "") -> list[S.GateTotals]:
        """Today, gate by gate.

        `pairingAvailable` is false for a gate with no exit camera, and
        `inside` is then absent. The page says why instead of printing a
        figure it cannot stand behind.
        """
        return _for_day(store.vehicle_gates, day)

    @app.get("/vehicles/inside", response_model=list[S.VehicleVisit],
             tags=["vehicles"])
    async def vehicles_inside(store: StoreDep) -> list[S.VehicleVisit]:
        """Cars seen entering today and not seen leaving.

        Derived from the passes, never stored, so it cannot drift out of step
        with the log it is computed from.
        """
        return store.vehicles_inside()

    @app.get("/vehicles/visits", response_model=list[S.VehicleVisit],
             tags=["vehicles"])
    async def vehicle_visits(store: StoreDep,
                             day: str = "") -> list[S.VehicleVisit]:
        """Today's completed visits. `inferred` marks an exit nobody saw."""
        return _for_day(store.vehicle_visits, day)

    @app.delete("/vehicles/passes/{pass_id}", tags=["vehicles"])
    async def delete_pass(pass_id: str, store: StoreDep,
                          user: auth_deps.CurrentUser) -> dict:
        """Remove one pass, its photograph and its plate crop.

        Administrator only, by the same path rule as the rest of `/vehicles`:
        a guard reads the gate log, an administrator changes it.

        **Permanent.** "Inside now" and the visit list are computed from the
        pass table, so a row kept hidden would go on answering questions after
        somebody deleted it. The audit entry is written before the row goes
        and cannot itself be deleted, which is how the log can lose a row
        without the system losing the knowledge that it did.
        """
        if not store.delete_pass(pass_id, user.name):
            raise HTTPException(404, f"no pass {pass_id!r}")
        return {"ok": True}

    @app.post("/vehicles/export", tags=["vehicles"], response_class=Response)
    async def export_passes(
        store: StoreDep,
        user: auth_deps.CurrentUser,
        limit: int = Query(5000, ge=1, le=50000),
        plate: str = "",
        gate: int | None = None,
        direction: str = "",
        status: str = "",
        day: str = "",
        q: str = "",
    ) -> Response:
        """The pass log as a spreadsheet. `q` follows the search on screen.

        A POST, deliberately. P6-FR-023 requires the audit entry to be
        written before the file is handed over, and a GET that writes is a
        GET that lies about being safe. `SAFE_METHODS` in `auth/deps.py` is
        also what decides admin-write, so a GET export would have been
        readable by a guard *and* unaudited.
        """
        try:
            body = store.export_passes(
                user.name, limit=limit, plate=plate, gate=gate,
                direction=direction, status=status, day=day, q=q)
        except ValueError:
            raise HTTPException(
                422, f"{day!r} is not a date. Use YYYY-MM-DD.") from None
        stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        return Response(
            content=body,
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition":
                    f'attachment; filename="vehicle-passes-{stamp}.csv"',
                "Access-Control-Expose-Headers": "Content-Disposition",
            },
        )
    # ------------------------------------------------------------- attention
    @app.get("/attention", response_model=list[S.AttentionItem], tags=["home"])
    async def get_attention(store: StoreDep) -> list[S.AttentionItem]:
        return store.attention()

    @app.post("/attention/{item_id}/ack", response_model=S.AttentionItem,
              tags=["home"])
    async def ack_attention(
        item_id: str, store: StoreDep, user: auth_deps.CurrentUser
    ) -> S.AttentionItem:
        """Acknowledge one Home item, under the signed-in account's name.

        The actor comes from the session, never the body: the body used to
        carry it, so anybody could acknowledge under anybody's name. This is
        the one alert write a non-administrator may make - `/attention` sits
        under no admin prefix, as clearing a gate alert does. Audited by the
        store before the row is written; nothing is deleted.

        404 when the id is not in the current list, which includes an item
        somebody has already acknowledged.
        """
        item = store.acknowledge(item_id, user.name)
        if item is None:
            raise HTTPException(404, f"no attention item {item_id!r}")
        return item

    # -------------------------------------------------------------- settings
    @app.get("/settings/school", response_model=S.SchoolProfile, tags=["settings"])
    async def get_school(store: StoreDep) -> S.SchoolProfile:
        return store.school_profile()

    @app.patch("/settings/site", response_model=S.SchoolProfile, tags=["settings"])
    async def patch_site(body: S.SiteSettingsUpdate, store: StoreDep,
                         user: auth_deps.CurrentUser) -> S.SchoolProfile:
        """School name, hours, term and working days. Admin-only by path
        (`/settings` write); audited by the store before it saves. 422 with
        the reason when the values cannot work together, 503 when the
        database behind it did not open."""
        try:
            return store.save_site_settings(user.name, body)
        except SubsystemUnavailable as exc:
            raise HTTPException(503, str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(422, f"not accepted: {exc}") from exc

    # -------------------------------------------------------------- parents
    #
    # Settings > Parents: who gets messages. Names and numbers, so every
    # method is administrator-only by path (`/settings/parents` in
    # ADMIN_PREFIXES); the store writes the audit entry before each change.
    def _parent_call(fn, *args):
        try:
            return fn(*args)
        except SubsystemUnavailable as exc:
            raise HTTPException(503, str(exc)) from exc
        except LinkError as exc:
            raise HTTPException(400, str(exc)) from exc

    @app.get("/settings/parents", response_model=S.ParentList, tags=["settings"])
    async def get_parents(store: StoreDep) -> S.ParentList:
        return _parent_call(store.parents)

    @app.patch("/settings/parents/{person_id}", response_model=S.Parent,
               tags=["settings"])
    async def patch_parent(person_id: str, body: S.ParentPatch, store: StoreDep,
                           user: auth_deps.CurrentUser) -> S.Parent:
        found = _parent_call(store.update_parent, person_id, body, user.name)
        if found is None:
            raise HTTPException(404, "That parent has no number to change.")
        return found

    @app.post("/settings/parents/{person_id}/number", response_model=S.Parent,
              tags=["settings"])
    async def post_parent_number(person_id: str, body: S.ParentNumber,
                                 store: StoreDep,
                                 user: auth_deps.CurrentUser) -> S.Parent:
        found = _parent_call(store.set_parent_number, person_id, body, user.name)
        if found is None:
            raise HTTPException(404, "That parent is not on the list.")
        return found

    # -------------------------------------------------------------- licence
    #
    # Spec 028. Reading is anybody's — IT sees what is paused too. Activating
    # is administrator-only by path (`/licence` in ADMIN_WRITE_PREFIXES).
    @app.get("/licence", response_model=S.Licence, tags=["licence"])
    async def get_licence(store: StoreDep) -> S.Licence:
        """Always 200 (rule 7): anything wrong is in `problem`."""
        return store.licence()

    @app.post("/licence/activate", response_model=S.LicenceActivation, tags=["licence"])
    async def activate_licence(body: S.ActivateLicenceRequest, store: StoreDep,
                               user: auth_deps.CurrentUser) -> S.LicenceActivation:
        """A pasted key. Every outcome — including a refused key — is a 200
        answer that says which; 503 only when there is no licence here."""
        try:
            return store.activate_licence(user.name, body)
        except SubsystemUnavailable as exc:
            raise HTTPException(503, str(exc)) from exc

    # -------------------------------------------------------------- alerts
    #
    # Spec 013. Reading is anybody's; every write here is administrator-only
    # by path (`/settings` in ADMIN_WRITE_PREFIXES) and audited by the store
    # BEFORE it happens. The console never talks to a courier: it configures
    # and reads, and the engine sends.

    from vg.alerts.store import DuplicateRecipient

    def _alerts_call(fn, *args):
        """One mapping from what the store raises to what the caller is told."""
        try:
            return fn(*args)
        except SubsystemUnavailable as exc:
            raise HTTPException(503, str(exc)) from exc
        except KeyError as exc:
            raise HTTPException(404, f"not found: {exc.args[0]!r}") from exc
        except DuplicateRecipient as exc:
            raise HTTPException(409, str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(422, f"not accepted: {exc}") from exc

    @app.get("/settings/alerts", response_model=S.AlertSettings, tags=["settings"])
    async def get_alert_settings(store: StoreDep) -> S.AlertSettings:
        """Rules, recipients, and every reason something cannot be sent."""
        return _alerts_call(store.alert_settings)

    @app.patch("/settings/alerts/rules/{kind}", response_model=S.AlertRule,
               tags=["settings"])
    async def patch_alert_rule(kind: str, body: S.AlertRuleUpdate, store: StoreDep,
                               user: auth_deps.CurrentUser) -> S.AlertRule:
        return _alerts_call(store.update_rule, kind, body, user.name)

    @app.post("/settings/alerts/recipients", response_model=S.Recipient,
              status_code=201, tags=["settings"])
    async def add_alert_recipient(body: S.RecipientCreate, store: StoreDep,
                                  user: auth_deps.CurrentUser) -> S.Recipient:
        return _alerts_call(store.add_recipient, body, user.name)

    @app.patch("/settings/alerts/recipients/{recipient_id}",
               response_model=S.Recipient, tags=["settings"])
    async def edit_alert_recipient(recipient_id: str, body: S.RecipientUpdate,
                                   store: StoreDep,
                                   user: auth_deps.CurrentUser) -> S.Recipient:
        return _alerts_call(store.edit_recipient, recipient_id, body, user.name)

    @app.delete("/settings/alerts/recipients/{recipient_id}", status_code=204,
                tags=["settings"])
    async def remove_alert_recipient(recipient_id: str, store: StoreDep,
                                     user: auth_deps.CurrentUser) -> Response:
        _alerts_call(store.remove_recipient, recipient_id, user.name)
        return Response(status_code=204)

    @app.post("/settings/alerts/recipients/{recipient_id}/test",
              response_model=S.DeliveryRow, status_code=202, tags=["settings"])
    async def test_alert_recipient(recipient_id: str, store: StoreDep,
                                   user: auth_deps.CurrentUser) -> S.DeliveryRow:
        """Really sends, and lands in the log. 202: accepted for sending, and
        the log is where the courier's answer appears."""
        return _alerts_call(store.test_send, recipient_id, user.name)

    # ------------------------------------------------------------ phones
    #
    # Spec 020. Not under /settings, so any signed-in person may register
    # their own phone; each route acts on the caller's own phones only.
    # Switching a phone on is the administrator's, in the recipient list.

    @app.get("/push/key", response_model=S.PushKey, tags=["alerts"])
    async def push_key(store: StoreDep, user: auth_deps.CurrentUser) -> S.PushKey:
        """The key a phone subscribes with, or why notifications are not set up."""
        return store.push_key()

    @app.post("/push/devices", response_model=S.PushDevice, status_code=201,
              tags=["alerts"])
    async def register_push_device(body: S.PushSubscription, store: StoreDep,
                                   user: auth_deps.CurrentUser) -> S.PushDevice:
        """Register this phone, switched off until an administrator says so.

        400 for a subscription that is not on a known push service: the
        workstation must never be made to call anything else.
        """
        try:
            return _alerts_call(store.register_push_device, user, body)
        except HTTPException as exc:
            if exc.status_code == 422:
                raise HTTPException(
                    400, "That is not a push service this site sends to.") from exc
            raise

    @app.get("/push/devices", response_model=list[S.PushDevice], tags=["alerts"])
    async def my_push_devices(store: StoreDep,
                              user: auth_deps.CurrentUser) -> list[S.PushDevice]:
        return _alerts_call(store.push_devices, user)

    @app.delete("/push/devices/{device_id}", status_code=204, tags=["alerts"])
    async def remove_my_push_device(device_id: str, store: StoreDep,
                                    user: auth_deps.CurrentUser) -> Response:
        _alerts_call(store.remove_push_device, user, device_id)
        return Response(status_code=204)

    @app.get("/settings/alerts/deliveries", response_model=S.DeliveryLog,
             tags=["settings"])
    async def alert_deliveries(store: StoreDep, limit: int = 50, offset: int = 0,
                               outcome: S.DeliveryOutcome | None = None,
                               recipient: str | None = None,
                               channel: S.AlertChannel | None = None
                               ) -> S.DeliveryLog:
        """Newest first. `available=false` with the reason - never a 5xx.

        `recipient` is a recipient id, or `-` for rows that name nobody.
        `channel` is `push` (shown as Phone) or `email`. Totals and
        per-outcome / per-recipient counts are the engine's own.
        """
        return store.deliveries(limit, max(0, offset), outcome, recipient,
                                channel)

    @app.post("/settings/alerts/deliveries/delete",
              response_model=S.DeliveriesDeleted, tags=["settings"])
    async def delete_alert_deliveries(body: S.DeliveryIds, store: StoreDep,
                                      user: auth_deps.CurrentUser) -> S.DeliveriesDeleted:
        """Hide log rows (audited first). They stay for the alert ledger."""
        return _alerts_call(store.delete_deliveries, body.ids, user.name)

    @app.post("/settings/alerts/deliveries/clear",
              response_model=S.DeliveriesDeleted, tags=["settings"])
    async def clear_alert_deliveries(store: StoreDep,
                                     user: auth_deps.CurrentUser) -> S.DeliveriesDeleted:
        """Hide every row but the ones still waiting for the courier."""
        return _alerts_call(store.clear_deliveries, user.name)

    @app.post("/settings/alerts/deliveries/restore",
              response_model=S.DeliveriesRestored, tags=["settings"])
    async def restore_alert_deliveries(body: S.DeliveryIds, store: StoreDep,
                                       user: auth_deps.CurrentUser) -> S.DeliveriesRestored:
        return _alerts_call(store.restore_deliveries, body.ids, user.name)


app = create_app()
