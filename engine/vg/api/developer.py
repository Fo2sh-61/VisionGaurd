"""The box's developer commands (spec 032; contracts/developer-api.md).

Only the developer console on the owner's PC calls these. There is no page
for them on the box and no account behind them: the `authenticate`
middleware in `app.py` has already checked the command's signature, box
serial, age, nonce and content (`vg/developer/signing.py`) and written a
`refused` log entry for anything that failed, before a handler here runs.

Every command that changes something writes its `developer_log` entry first
(`logged`), and its outcome after.
"""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Query, Request

from vg.api.schemas import Instant, Wire
from vg.developer import signing
from vg.developer.store import DeveloperStore

router = APIRouter(prefix="/developer", tags=["developer"])


# ------------------------------------------------------------------ wire types

class Whoami(Wire):
    serial: str | None
    serial_problem: str | None
    box_time: Instant
    developer_key: bool
    developer_problem: str | None


class LogEntry(Wire):
    at: str
    via: str
    action: str
    detail: str | None
    outcome: str | None


class RoleRow(Wire):
    label: str
    admin: bool
    it: bool
    developer: bool = True


#: The design's role table. The fourth value is one request that row stands
#: for, so a test can hold the Admin and IT columns to what `requires_admin`
#: really enforces; None marks what only a developer can do.
ROLES: tuple[tuple[str, bool, bool, tuple[str, str] | None], ...] = (
    ("Watch cameras and alerts", True, True, ("GET", "/cameras")),
    ("Clear car-gate alerts, record", True, True, ("POST", "/vehicles/alerts/a1/dismiss")),
    ("Cameras, zones, stations setup", True, False, ("POST", "/zones")),
    ("Attendance and people", True, False, ("GET", "/attendance")),
    ("Enrol faces", True, False, ("POST", "/enrolment")),
    ("Accounts", True, False, ("GET", "/users")),
    ("Paste a Pro key", True, False, ("POST", "/licence/activate")),
    ("Set Free or Pro, end date", False, False, None),
    ("Features per box and per camera", False, False, None),
    ("Machine readings, log, restart", False, False, None),
    ("Install updates, roll back", False, False, None),
    ("Model rebuild and tuning", False, False, None),
    ("Reset passwords, backup, clear data", False, False, None),
    ("Site setup and email sender", False, False, None),
    ("See the developer log", False, False, None),
)


# --------------------------------------------------------------------- helpers

def store_of(request: Request) -> DeveloperStore:
    store = getattr(request.app.state, "developer", None)
    if store is None:
        raise HTTPException(503, detail=developer_unavailable(request))
    return store


def developer_unavailable(request: Request) -> str:
    reason = getattr(request.app.state, "developer_error", None)
    return f"Developer access is not running on this box: {reason or 'it did not start'}."


def via_of(request: Request) -> str:
    """Where a command came from, for the log: never a guess."""
    if getattr(request.state, "vg_remote", False):
        return f"relay {getattr(request.state, 'vg_caller', None) or 'unknown app'}"
    host = request.client.host if request.client else "unknown address"
    return f"local {host}"


def box_serial(request: Request) -> tuple[str | None, str | None]:
    licence = getattr(request.app.state, "licence", None)
    if licence is None:
        return None, "the licence service is not running, so the box serial is unknown"
    return licence.serial, licence.serial_problem


def logged(request: Request, action: str, detail: str | None = None) -> int:
    """Write the log entry for a command before it runs. Returns its id."""
    return store_of(request).log(via_of(request), action, detail)


# ------------------------------------------------------------------- commands

@router.get("/whoami", response_model=Whoami)
def whoami(request: Request) -> Whoami:
    """Unsigned: what the console needs before it can sign anything."""
    serial, problem = box_serial(request)
    public = signing.built_in_public_key()
    store = getattr(request.app.state, "developer", None)
    developer_problem = None
    if public is None:
        developer_problem = "this engine has no developer key built in"
    elif store is None:
        developer_problem = developer_unavailable(request)
    return Whoami(serial=serial, serial_problem=problem,
                  box_time=Instant(utc=datetime.now(timezone.utc)),
                  developer_key=public is not None, developer_problem=developer_problem)


@router.get("/log", response_model=list[LogEntry])
def developer_log(request: Request, limit: int = Query(200, ge=1, le=1000)) -> list[LogEntry]:
    rows = store_of(request).recent(limit)
    return [LogEntry(at=r["at"], via=r["via"], action=r["action"], detail=r["detail"],
                     outcome=r["outcome"]) for r in rows]


@router.get("/roles", response_model=list[RoleRow])
def roles() -> list[RoleRow]:
    return [RoleRow(label=label, admin=admin, it=it) for label, admin, it, _ in ROLES]


# ----------------------------------------------------- Plan & features (US3)

#: The design's seven features, in its order, with the engine's own names.
#: Alerts and Ask are box-wide; the other five can be set per camera.
FEATURES: tuple[tuple[str, str, bool], ...] = (
    ("attendance", "Attendance", True),
    ("counting", "Counting", True),
    ("vehicles", "Car plates", True),
    ("intrusion", "Restricted zones", True),
    ("stations", "Work stations", True),
    ("alerts", "Alerts", False),
    ("ask", "Ask", False),
)
ALWAYS_FREE = {"alerts", "ask"}

#: The pages the design lets a developer hide from IT, and the data paths the
#: server then refuses to IT. Cameras keeps its data path: Home needs it.
IT_PAGES: tuple[tuple[str, str, str, tuple[str, ...]], ...] = (
    ("cameras", "Cameras", "view only", ()),
    ("zones", "Restricted zones", "view only", ("/intrusion",)),
    ("stations", "Work stations", "view only", ("/stations",)),
    ("plates", "Car plates", "view and clear alerts", ("/vehicles",)),
    ("health", "System Health", "", ("/system/health",)),
)


def it_hidden(request_or_app) -> list[str]:
    app = getattr(request_or_app, "app", request_or_app)
    store = getattr(app.state, "developer", None)
    if store is None:
        return []
    try:
        hidden = store.get("it_hidden", []) or []
    except Exception:  # noqa: BLE001 - a broken read hides nothing
        return []
    return [page for page, *_ in IT_PAGES if page in hidden]


def it_refused(app, path: str) -> bool:
    """Is this data path one of a page a developer hid from IT?"""
    normalised = path.rstrip("/") or "/"
    hidden = set(it_hidden(app))
    return any(normalised == p or normalised.startswith(p + "/")
               for page, _l, _n, prefixes in IT_PAGES if page in hidden for p in prefixes)


def _site_store():
    from vg.api.app import get_store

    return get_store()


def plan_view(request: Request) -> dict:
    store = store_of(request)
    settings = store.all_settings()
    licence = getattr(request.app.state, "licence", None)
    from_keys = licence._snapshot() if licence is not None else None
    applied = licence.snapshot() if licence is not None else None
    override = settings.get("plan") or {}
    modes = settings.get("feature_modes") or {}
    from vg.licence.state import FREE_FEATURES

    pro = bool(applied is not None and applied.pro_running)
    features = []
    for fid, label, _per_camera in FEATURES:
        in_plan = fid in ALWAYS_FREE or fid in FREE_FEATURES or pro
        mode = modes.get(fid, "plan")
        on = in_plan if mode == "plan" else mode == "on"
        features.append({"id": fid, "label": label, "mode": mode, "inPlan": in_plan, "on": on,
                         "perCamera": _per_camera})
    cameras = []
    try:
        for source in _site_store().sources():
            cameras.append({"id": source.id, "name": source.name,
                            "features": [f for f in source.features
                                         if f in {fid for fid, _l, per in FEATURES if per}],
                            "fps": source.fps, "enabled": source.enabled})
    except Exception as exc:  # noqa: BLE001 - say why instead of an empty grid
        cameras_problem = f"the camera list could not be read ({type(exc).__name__})"
    else:
        cameras_problem = None
    hidden = set(settings.get("it_hidden") or [])
    return {
        "plan": applied.plan if applied else "free",
        "until": applied.valid_until.isoformat() if applied and applied.valid_until else None,
        "keyPlan": from_keys.plan if from_keys else "free",
        "keyUntil": from_keys.valid_until.isoformat() if from_keys and from_keys.valid_until else None,
        "overridden": bool(override),
        "cameraLimit": settings.get("camera_limit"),
        "placesAllowed": applied.places_allowed if applied is not None else None,
        "features": features,
        "cameras": cameras,
        "camerasProblem": cameras_problem,
        "itPages": [{"id": pid, "label": label, "note": note, "visible": pid not in hidden}
                    for pid, label, note, _p in IT_PAGES],
    }


@router.get("/plan")
def get_plan(request: Request) -> dict:
    return plan_view(request)


class FeatureMode(Wire):
    id: str
    mode: str


class CameraFeatures(Wire):
    id: str
    features: list[str]


class ItPage(Wire):
    id: str
    visible: bool


class ApplyPlan(Wire):
    plan: str                       # "free" | "pro" | "keys" (as the licence keys say)
    until: str | None = None
    camera_limit: int | None = None
    features: list[FeatureMode]
    cameras: list[CameraFeatures]
    it_pages: list[ItPage]


@router.post("/apply")
def apply_plan(request: Request, body: ApplyPlan) -> dict:
    """Everything in the section, in one step (P32-FR-014)."""
    from datetime import date as _date

    known = {fid for fid, _l, _p in FEATURES}
    per_camera = {fid for fid, _l, per in FEATURES if per}
    if body.plan not in ("free", "pro", "keys"):
        raise HTTPException(422, detail="plan is free, pro or keys")
    if body.plan == "pro" and body.until:
        try:
            _date.fromisoformat(body.until)
        except ValueError:
            raise HTTPException(422, detail="Pro until must be a date, YYYY-MM-DD") from None
    if body.camera_limit is not None and not 1 <= body.camera_limit <= 1000:
        raise HTTPException(422, detail="the camera limit is 1 to 1000, or empty for the plan's own")
    bad = [f.id for f in body.features if f.id not in known or f.mode not in ("plan", "on", "off")]
    if bad:
        raise HTTPException(422, detail=f"unknown feature or mode: {', '.join(bad)}")
    for camera in body.cameras:
        odd = set(camera.features) - per_camera
        if odd:
            raise HTTPException(422, detail=f"{camera.id}: not a camera feature: {', '.join(sorted(odd))}")

    store = store_of(request)
    entry = logged(request, "apply", (
        f"plan {body.plan}{' until ' + body.until if body.plan == 'pro' and body.until else ''}; "
        f"camera limit {body.camera_limit or 'as plan'}; "
        + ", ".join(f"{f.id} {f.mode}" for f in body.features if f.mode != "plan")))
    if body.plan == "keys":
        store.remove("plan")
    else:
        store.put("plan", {"plan": body.plan, "until": body.until if body.plan == "pro" else None})
    if body.camera_limit is None:
        store.remove("camera_limit")
    else:
        store.put("camera_limit", body.camera_limit)
    store.put("feature_modes", {f.id: f.mode for f in body.features if f.mode != "plan"})
    store.put("it_hidden", [p.id for p in body.it_pages if not p.visible])

    problems = []
    site = _site_store()
    edit = getattr(site, "edit_camera", None)
    current = {}
    try:
        current = {s.id: [f for f in s.features] for s in site.sources()}
    except Exception:  # noqa: BLE001
        pass
    if callable(edit):
        from vg.api.schemas import EditCameraRequest

        for camera in body.cameras:
            keep = [f for f in current.get(camera.id, []) if f not in per_camera]
            wanted = keep + [f for f in camera.features if f not in keep]
            if sorted(wanted) == sorted(current.get(camera.id, [])):
                continue
            try:
                edit(camera.id, EditCameraRequest(features=wanted), actor="—")
            except Exception as exc:  # noqa: BLE001 - one camera never stops the rest
                problems.append(f"{camera.id}: {exc}")
    elif body.cameras:
        problems.append("cameras could not be changed: the camera roster is not running")
    reconcile = getattr(site, "reconcile_all", None)
    if callable(reconcile):
        reconcile()
    licence = getattr(request.app.state, "licence", None)
    if licence is not None:
        licence.tick()
    store.finish(entry, "done" if not problems else "done, except: " + "; ".join(problems))
    view = plan_view(request)
    view["problems"] = problems
    return view


# ---------------------------------------------------------- Site setup (US4)

def site_view(request: Request) -> dict:
    from vg.developer import data

    profile = _site_store().school_profile()
    return {
        "name": profile.name, "timezone": profile.timezone,
        "timezones": list(profile.timezone_choices or [profile.timezone]),
        "hoursFrom": profile.hours_from, "hoursTo": profile.hours_to,
        "language": store_of(request).get("default_language", "en"),
        "email": data.email_sender(),
    }


@router.get("/site")
def get_site(request: Request) -> dict:
    return site_view(request)


class SiteSetup(Wire):
    name: str
    timezone: str
    hours_from: str
    hours_to: str
    language: str
    email_address: str | None = None
    email_password: str | None = None


@router.post("/site")
def save_site(request: Request, body: SiteSetup) -> dict:
    from vg.api.schemas import SiteSettingsUpdate
    from vg.developer import data

    if body.language not in ("en", "ar"):
        raise HTTPException(422, detail="language is en or ar")
    address = (body.email_address or "").strip() or None
    password = body.email_password if body.email_password else None
    if address is not None or password is not None:
        problem = data.check_gmail(address or data.email_sender()["address"] or "", password)
        if problem:
            raise HTTPException(422, detail=problem)
    changed = ["name", "time zone", "working hours", "default language"]
    if address is not None:
        changed.append("email address")
    if password is not None:
        changed.append("email app password")
    entry = logged(request, "site.save", "set " + ", ".join(changed))
    try:
        _site_store().save_site_settings("—", SiteSettingsUpdate(
            name=body.name, timezone=body.timezone,
            hours_from=body.hours_from, hours_to=body.hours_to))
    except ValueError as exc:
        store_of(request).finish(entry, f"refused: {exc}")
        raise HTTPException(422, detail=f"Not accepted: {exc}") from None
    except Exception as exc:  # SubsystemUnavailable: the settings table did not open
        store_of(request).finish(entry, f"failed: {exc}")
        raise HTTPException(503, detail=str(exc)) from None
    store_of(request).put("default_language", body.language)
    secrets = {}
    if address is not None:
        secrets["GMAIL_USER"] = address
    if password is not None:
        secrets["GMAIL_APP_PASSWORD"] = password.replace(" ", "")
    if secrets:
        data.set_env(secrets)
    store_of(request).finish(entry, "done")
    return site_view(request)


@router.post("/site/test-email")
def test_email(request: Request) -> dict:
    from vg.alerts.catalogue import Message
    from vg.alerts.providers import GmailSender
    from vg.developer import data

    sender = data.email_sender()
    if not sender["set"]:
        return {"sent": False, "reason": "Not set: email alerts are skipped until a Gmail "
                                         "address and app password are saved."}
    entry = logged(request, "site.test_email", f"to {sender['address']}")
    result = GmailSender(timeout=15).send(Message(
        subject="VisionGuard test email",
        body="This is a test from VisionGuard support. Alerts from this site will come "
             "from this address.", language="en"), sender["address"])
    store_of(request).finish(entry, "sent" if result.ok else f"failed: {result.reason}")
    if result.ok:
        return {"sent": True, "reason": None}
    return {"sent": False, "reason": f"Gmail did not accept it ({result.reason}"
                                     f"{': ' + result.provider_reason if result.provider_reason else ''})."}


# ----------------------------------------------------- Data & accounts (US5)

def _users(request: Request):
    users = getattr(request.app.state, "users", None)
    if users is None:
        raise HTTPException(503, detail="Sign-in is not running on this box, so accounts cannot be read.")
    return users


@router.get("/accounts")
def accounts(request: Request) -> list[dict]:
    return [{"id": u.id, "name": u.name, "email": u.email, "role": u.role,
             "disabled": u.disabled} for u in _users(request).users()]


@router.post("/accounts/{user_id}/one-time-password")
def one_time_password(request: Request, user_id: str) -> dict:
    users = _users(request)
    who = next((u for u in users.users() if u.id == user_id), None)
    if who is None:
        raise HTTPException(404, detail="No such account on this box.")
    entry = logged(request, "account.one_time_password", f"for {who.name} ({who.role})")
    try:
        # The site's own history says the password was reset, not by whom.
        _site_store().log_access("—", "account.password_reset", who.email,
                                 "a one-time password was given")
    except Exception:  # noqa: BLE001 - the developer log already has it
        pass
    password = users.set_one_time_password(user_id)
    store_of(request).finish(entry, "done; every session of that account ended")
    return {"password": password, "name": who.name,
            "note": "Read it to the person. It is now their password; it is not stored "
                    "anywhere in clear. The site apps cannot yet ask them to choose a new one."}


def _engine_paths():
    from vg import config as vgconfig

    engine = vgconfig.ENGINE_DIR
    return engine, engine / "data" / "visionguard.db"


@router.post("/backup")
def backup(request: Request) -> dict:
    from vg.developer import data, ops

    engine, database = _engine_paths()
    if not database.is_file():
        raise HTTPException(409, detail="This box has no database file to back up.")
    entry = logged(request, "backup", "backup made")
    serial, _ = box_serial(request)
    made = data.make_backup(serial, ops.installed_commit(), engine, database)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M")
    offered = parts_of(request).offer(made, "backup", f"visionguard-backup-{serial or 'box'}-{stamp}.zip")
    store_of(request).finish(entry, f"done, {len(made) // 1024} KB")
    return offered


class UploadBegin(Wire):
    kind: str
    size: int
    sha256: str
    name: str = ""


@router.post("/uploads")
def begin_upload(request: Request, body: UploadBegin) -> dict:
    from vg.developer.parts import PartError

    if body.kind not in ("update", "backup"):
        raise HTTPException(422, detail="kind is update or backup")
    try:
        return parts_of(request).begin(body.kind, body.size, body.sha256, body.name)
    except PartError as exc:
        raise HTTPException(400, detail=str(exc)) from None


@router.put("/uploads/{upload_id}/parts/{n}", status_code=204)
async def upload_part(request: Request, upload_id: str, n: int):
    from fastapi.responses import Response

    from vg.developer.parts import PartError

    try:
        parts_of(request).put(upload_id, n, await request.body())
    except PartError as exc:
        raise HTTPException(400, detail=str(exc)) from None
    return Response(status_code=204)


@router.post("/uploads/{upload_id}/finish")
def finish_upload(request: Request, upload_id: str) -> dict:
    from vg.developer.parts import PartError

    try:
        return parts_of(request).finish(upload_id)
    except PartError as exc:
        raise HTTPException(400, detail=str(exc)) from None


class FromUpload(Wire):
    upload_id: str


@router.post("/restore", status_code=202)
def restore(request: Request, body: FromUpload) -> dict:
    from vg.developer import data, ops
    from vg.developer.parts import PartError

    try:
        path = parts_of(request).path_of(body.upload_id, "backup")
    except PartError as exc:
        raise HTTPException(400, detail=str(exc)) from None
    ability = ops.can_run()
    if not ability.ok:
        raise HTTPException(409, detail=ability.reason)
    serial, _ = box_serial(request)
    staging = ops.DATA / "staging" / "restore"
    try:
        names = data.stage_backup(path, serial, staging)
    except data.BadBackup as exc:
        raise HTTPException(400, detail=f"Not restored: {exc}.") from None
    entry = logged(request, "restore", "restore " + ", ".join(names))
    try:
        ops.start_helper("restore", str(staging))
    except (ops.CannotRun, OSError) as exc:
        store_of(request).finish(entry, f"failed: {exc}")
        raise HTTPException(409, detail=str(exc)) from None
    store_of(request).finish(entry, "started")
    return {"message": "Restoring. The engine stops for about 30 seconds; what the backup "
                       "replaces is kept on the box."}


@router.get("/storage")
def storage(request: Request) -> dict:
    from vg.developer import machine

    profile = _site_store().school_profile()
    disk = machine.disk()
    return {"diskUsedGb": disk["value"], "diskTotalGb": disk.get("total"),
            "diskReason": disk["reason"],
            "clipDays": profile.clip_retention_days,
            "clipChoices": list(profile.clip_retention_choices or []),
            "historyNote": "History (sightings, counts, passes) is kept until cleared; "
                           "this box has no history clean-up by age yet."}


class StorageSave(Wire):
    clip_days: int


@router.post("/storage")
def save_storage(request: Request, body: StorageSave) -> dict:
    from vg.api.schemas import SiteSettingsUpdate

    entry = logged(request, "storage", f"keep clips {body.clip_days} days")
    try:
        _site_store().save_site_settings("—", SiteSettingsUpdate(clip_retention_days=body.clip_days))
    except ValueError as exc:
        store_of(request).finish(entry, f"refused: {exc}")
        raise HTTPException(422, detail=f"Not accepted: {exc}") from None
    store_of(request).finish(entry, "done")
    return storage(request)


class ClearRequest(Wire):
    confirm: str


@router.post("/clear")
def clear(request: Request, body: ClearRequest) -> dict:
    from vg.developer import data

    if body.confirm != "CLEAR":
        raise HTTPException(422, detail="Type CLEAR to confirm.")
    engine, database = _engine_paths()
    if not database.is_file():
        raise HTTPException(409, detail="This box has no database file.")
    entry = logged(request, "clear", "clear test data (events, clips, attendance)")
    removed = data.clear_test_data(database, engine / "data")
    total = sum(v for k, v in removed.items() if k != "files")
    store_of(request).finish(entry, f"done: {total} rows, {removed.get('files', 0)} files")
    return {"removed": removed, "rows": total,
            "note": "Weapon alerts were kept. Restart the engine so every page reads the "
                    "cleared data afresh."}


# ------------------------------------------------------------- Version (US6)

@router.get("/version")
def get_version() -> dict:
    from vg.developer import update

    return update.version()


@router.post("/update", status_code=202)
def install_update(request: Request, body: FromUpload) -> dict:
    from vg.developer import ops, update
    from vg.developer.parts import PartError

    try:
        path = parts_of(request).path_of(body.upload_id, "update")
    except PartError as exc:
        raise HTTPException(400, detail=str(exc)) from None
    ability = ops.can_run()
    if not ability.ok:
        raise HTTPException(409, detail=ability.reason)
    staging = ops.DATA / "staging" / "update"
    try:
        manifest = update.check_and_stage(path, staging)
    except update.BadUpdate as exc:
        store_of(request).log(via_of(request), "update.refused", str(exc))
        raise HTTPException(400, detail=f"Not installed: {exc}.") from None
    sha, line = str(manifest.get("sha")), str(manifest.get("line") or "")
    entry = logged(request, "update.install", f"version {sha} ({line})")
    try:
        ops.start_helper("install", str(staging / "files"), sha, line)
    except (ops.CannotRun, OSError) as exc:
        store_of(request).finish(entry, f"failed: {exc}")
        raise HTTPException(409, detail=str(exc)) from None
    store_of(request).finish(entry, "started")
    return {"message": f"Installing {sha[:7]}. Cameras stop for about a minute. If it does not "
                       "start within 2 minutes, the version before comes back by itself."}


@router.post("/rollback", status_code=202)
def rollback(request: Request) -> dict:
    from vg.developer import ops, update

    ability = ops.can_run()
    if not ability.ok:
        raise HTTPException(409, detail=ability.reason)
    if update.version()["previous"] is None:
        raise HTTPException(409, detail="There is no version before to roll back to.")
    entry = logged(request, "update.rollback", "back to the version before")
    try:
        ops.start_helper("rollback")
    except (ops.CannotRun, OSError) as exc:
        store_of(request).finish(entry, f"failed: {exc}")
        raise HTTPException(409, detail=str(exc)) from None
    store_of(request).finish(entry, "started")
    return {"message": "Rolling back. Cameras stop for about a minute."}


# ------------------------------------------------------- Models & speed (US7)

def _jobs(request: Request):
    from vg.developer.models import Jobs

    jobs = getattr(request.app.state, "developer_jobs", None)
    if jobs is None:
        jobs = request.app.state.developer_jobs = Jobs()
    return jobs


def _config(request: Request):
    from vg import config as vgconfig

    cfg = getattr(request.app.state, "config", None)
    return cfg if cfg is not None else vgconfig.load()


def _workers_load(request: Request):
    def read() -> dict | None:
        site = _site_store()
        try:
            capacity = site.health().capacity
        except Exception:  # noqa: BLE001
            return None
        registry = getattr(site, "registry", None)
        cameras = len(getattr(registry, "workers", {}) or {}) if registry is not None else 0
        if capacity is None:
            return None
        return {"cameras": cameras, "gpu_ms_per_s": capacity.gpu_ms_per_second,
                "cpu_ms_per_s": capacity.cpu_ms_per_second, "cores": capacity.cores}
    return read


@router.get("/models")
def get_models(request: Request) -> dict:
    from vg.developer import models

    cfg = _config(request)
    store = store_of(request)
    tuning = store.get("tuning") or {}
    shipped = models.shipped(cfg)
    gallery = getattr(request.app.state, "gallery", None)
    current = {"face": getattr(gallery, "threshold", None) or shipped["face"],
               "person": tuning.get("person", shipped["person"]),
               "plate": tuning.get("plate", shipped["plate"])}
    cameras = []
    try:
        cameras = [{"id": s.id, "name": s.name, "fps": s.fps, "enabled": s.enabled}
                   for s in _site_store().sources()]
    except Exception:  # noqa: BLE001
        pass
    ask = store.get("ask") or {}
    tokens = ask.get("daily_tokens") or cfg.ask.daily_tokens
    jobs = _jobs(request)
    return {
        "models": models.model_rows(cfg),
        "tuning": [{"id": key, "label": label, "value": current[key], "shipped": shipped[key],
                    "live": key == "face"} for key, label in models.TUNING if shipped[key] is not None],
        "cameras": cameras,
        "cameraLimit": store.get("camera_limit_measured"),
        "job": jobs.busy(), "lastJob": jobs.last,
        "ask": {"device": ask.get("device") or cfg.ask.local.device,
                "running": cfg.ask.local.device, "dailyTokens": tokens,
                "questionsApprox": round(tokens / 3960), "provider": cfg.ask.provider},
    }


@router.post("/models/{name}/rebuild", status_code=202)
def rebuild_model(request: Request, name: str) -> dict:
    from vg.developer import models

    rows = {r["id"]: r for r in models.model_rows(_config(request))}
    if name not in rows:
        raise HTTPException(404, detail="No such model on this box.")
    if not rows[name]["canRebuild"]:
        raise HTTPException(409, detail=rows[name]["why"] or "This model cannot be rebuilt here.")
    entry = logged(request, "model.rebuild", name)
    store = store_of(request)
    try:
        _jobs(request).start("rebuild", name, lambda: models.rebuild(name),
                             lambda outcome: store.finish(entry, outcome))
    except RuntimeError as exc:
        store.finish(entry, f"refused: {exc}")
        raise HTTPException(409, detail=str(exc)) from None
    return {"message": f"Rebuilding {name}: 4 to 11 minutes. The running engine keeps the old "
                       "build until it restarts."}


class Tuning(Wire):
    face: float | None = None
    person: float | None = None
    plate: float | None = None


@router.post("/tuning")
def save_tuning(request: Request, body: Tuning) -> dict:
    values = {k: v for k, v in body.model_dump().items() if v is not None}
    bad = [k for k, v in values.items() if not 0.05 <= v <= 0.95]
    if bad:
        raise HTTPException(422, detail=f"thresholds are 0.05 to 0.95: {', '.join(bad)}")
    store = store_of(request)
    entry = logged(request, "tuning", ", ".join(f"{k} {v:.2f}" for k, v in values.items()))
    store.put("tuning", {**(store.get("tuning") or {}), **values})
    gallery = getattr(request.app.state, "gallery", None)
    if "face" in values and gallery is not None:
        gallery.threshold = values["face"]          # live, at once
    store.finish(entry, "saved; face match live, person and plate at the next engine restart")
    return get_models(request)


class Fps(Wire):
    fps: float


@router.post("/cameras/{camera_id}/fps")
def set_fps(request: Request, camera_id: str, body: Fps) -> dict:
    from vg.api.schemas import EditCameraRequest

    if not 1 <= body.fps <= 15:
        raise HTTPException(422, detail="pictures a second are 1 to 15")
    edit = getattr(_site_store(), "edit_camera", None)
    if not callable(edit):
        raise HTTPException(409, detail="The camera roster is not running, so no camera can change.")
    entry = logged(request, "camera.fps", f"{camera_id} to {body.fps:g} a second")
    try:
        edit(camera_id, EditCameraRequest(fps=body.fps), actor="—")
    except Exception as exc:  # noqa: BLE001
        store_of(request).finish(entry, f"refused: {exc}")
        raise HTTPException(422, detail=str(exc)) from None
    store_of(request).finish(entry, "done, at once")
    return get_models(request)


@router.post("/measure", status_code=202)
def measure_limit(request: Request) -> dict:
    from vg.developer import models

    store = store_of(request)
    read = _workers_load(request)
    first = read()
    if not first or not first.get("cameras"):
        raise HTTPException(409, detail="No camera is running to measure.")
    entry = logged(request, "measure", "camera limit, 10 minutes")

    def work() -> str:
        found = models.measure(read)
        store.put("camera_limit_measured", {**found, "measured_at": datetime.now(timezone.utc)
                                            .isoformat(timespec="seconds")})
        return f"limit {found['limit']} cameras"
    try:
        _jobs(request).start("measure", "camera limit", work, lambda outcome: store.finish(entry, outcome))
    except RuntimeError as exc:
        store.finish(entry, f"refused: {exc}")
        raise HTTPException(409, detail=str(exc)) from None
    return {"message": "Measuring for 10 minutes at today's settings. Leave the cameras running."}


class AskSettings(Wire):
    device: str
    daily_tokens: int


@router.post("/ask")
def save_ask(request: Request, body: AskSettings) -> dict:
    if body.device not in ("gpu", "cpu"):
        raise HTTPException(422, detail="device is gpu or cpu")
    if not 1000 <= body.daily_tokens <= 10_000_000:
        raise HTTPException(422, detail="the allowance is 1,000 to 10,000,000 tokens")
    entry = logged(request, "ask", f"{body.device}, {body.daily_tokens} tokens a day")
    store_of(request).put("ask", {"device": body.device, "daily_tokens": body.daily_tokens})
    store_of(request).finish(entry, "saved; the allowance at once, the device at the next engine restart")
    return get_models(request)


@router.post("/ask/restart", status_code=202)
def restart_ask(request: Request) -> dict:
    import dataclasses

    from vg.ask.local import model_for, stop_all

    cfg = _config(request)
    if cfg.ask.provider != "local":
        raise HTTPException(409, detail="Ask on this box uses the cloud, so there is no model to restart.")
    # The device the running engine uses. A new choice reaches the engine's
    # own config only at its next start, so restarting Ask here reloads the
    # same device; the panel says so.
    device = cfg.ask.local.device
    entry = logged(request, "ask.restart", f"on the {'graphics chip' if device == 'gpu' else 'processor'}")
    stop_all()
    model_for(dataclasses.replace(cfg.ask.local))
    store_of(request).finish(entry, "started; Ask answers again once the model has loaded")
    return {"message": "Ask is restarting. It answers again once the model has loaded "
                       "(under a minute on the graphics chip)."}


# ------------------------------------------------- Cloud trial (spec 037)
#
# The developer's alone (owner, 8 Dec 2026): a site's staff never see that an
# outside AI service exists, so the switch, the limits and the state live
# here and nowhere on the site's own pages. Saved in the developer settings,
# laid over engine.yaml's `cloud:` seed, applied at once.

def _cloud_runtime(request: Request):
    runtime = getattr(request.app.state, "cloud", None)
    if runtime is None:
        raise HTTPException(503, detail="The cloud trial is not available on this engine "
                                        "(it runs without its database, or failed to load).")
    return runtime


def _iso(when) -> str | None:
    return when.isoformat() if when is not None else None


def cloud_view(request: Request) -> dict:
    import os

    from vg.cloud.runtime import KEY_ENV, effective, to_raw

    runtime = _cloud_runtime(request)
    cfg = _config(request)
    current = runtime.config or effective(cfg.cloud, store_of(request).get("cloud"))
    status = runtime.status()
    problem = runtime.problem
    registry = getattr(request.app.state, "registry", None)
    cameras = [{"id": c.id, "name": c.name or c.id, "enabled": c.enabled}
               for c in (registry.configs() if registry is not None else [])]
    trial = runtime.trial
    notes = []
    if trial is not None:
        notes = [{"camera": n.camera_id, "at": _iso(n.at), "source": n.source,
                  "model": n.model, "text": n.text, "reason": n.reason}
                 for n in trial.notes.recent(20)]
    return {
        "settings": to_raw(current),
        "status": {"state": status.state, "reason": status.reason, "problem": problem,
                   "since": _iso(status.since), "resetsAt": _iso(status.resets_at),
                   "usedToday": status.used_today, "limitToday": status.limit_today,
                   "everyMin": status.every_min, "reduced": status.reduced,
                   "waitingAlerts": status.waiting_alerts},
        "keySet": bool(os.getenv(KEY_ENV, "").strip()),
        "cameras": cameras,
        "notes": notes,
    }


@router.get("/cloud")
def get_cloud(request: Request) -> dict:
    return cloud_view(request)


@router.post("/cloud")
def save_cloud(request: Request, body: dict) -> dict:
    from vg.config import CloudConfig, ConfigError

    runtime = _cloud_runtime(request)
    try:
        cloud = CloudConfig.parse(body, "cloud")
    except ConfigError as exc:
        raise HTTPException(422, detail=str(exc)) from None
    registry = getattr(request.app.state, "registry", None)
    known = {c.id for c in registry.configs()} if registry is not None else set()
    unknown = [c for c in cloud.cameras if c not in known]
    if unknown:
        raise HTTPException(422, detail=f"No such camera on this box: {', '.join(unknown)}")
    detail = ("on" if cloud.enabled else "off") + (
        f", cameras {', '.join(cloud.cameras)}" if cloud.cameras else ", every camera") + (
        f", limits for {', '.join(sorted(cloud.limits))}" if cloud.limits else ", no limits")
    entry = logged(request, "cloud", detail)
    store_of(request).put("cloud", body)
    runtime.apply(cloud)
    store_of(request).finish(entry, runtime.problem or "saved and applied")
    return cloud_view(request)


# ------------------------------------------------------------ Machine (US2)

def parts_of(request: Request):
    from vg import config as vgconfig
    from vg.developer.parts import Parts

    parts = getattr(request.app.state, "developer_parts", None)
    if parts is None:
        parts = Parts(vgconfig.ENGINE_DIR / "data" / "developer" / "parts")
        request.app.state.developer_parts = parts
    return parts


@router.get("/machine")
def machine_readings() -> dict:
    from vg.developer import machine, ops

    ability = ops.can_run()
    return {"tiles": machine.tiles(), "breakdown": machine.breakdown(),
            "canRestart": {"ok": ability.ok, "reason": ability.reason},
            "lastAction": ops.last_result()}


@router.get("/log/engine")
def engine_log(errors: bool = False, lines: int = Query(200, ge=1, le=5000)) -> dict:
    from vg.developer import machine

    return machine.log_tail(lines, errors)


@router.post("/bundle")
def make_bundle(request: Request) -> dict:
    from vg.developer import machine

    entry = logged(request, "bundle", "support bundle made")
    health = None
    try:
        from vg.api.app import get_store

        health = get_store().health().model_dump(mode="json", by_alias=True)
    except Exception as exc:  # the bundle is still useful without it
        health = {"unavailable": f"{type(exc).__name__}: {exc}"}
    data = machine.support_bundle(health, store_of(request).all_settings())
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M")
    serial, _ = box_serial(request)
    offered = parts_of(request).offer(data, "bundle", f"visionguard-support-{serial or 'box'}-{stamp}.zip")
    store_of(request).finish(entry, f"done, {len(data) // 1024} KB")
    return offered


@router.get("/files/{file_id}")
def file_info(request: Request, file_id: str) -> dict:
    from vg.developer.parts import PartError

    try:
        return parts_of(request).info(file_id)
    except PartError as exc:
        raise HTTPException(404, detail=str(exc)) from None


@router.get("/files/{file_id}/parts/{n}")
def file_part(request: Request, file_id: str, n: int):
    from fastapi.responses import Response

    from vg.developer.parts import PartError

    try:
        data = parts_of(request).part(file_id, n)
    except PartError as exc:
        raise HTTPException(404, detail=str(exc)) from None
    return Response(data, media_type="application/octet-stream")


class RestartRequest(Wire):
    target: str


@router.post("/restart", status_code=202)
def restart(request: Request, body: RestartRequest) -> dict:
    from vg.developer import ops

    if body.target not in ("engine", "box"):
        raise HTTPException(422, detail="target is engine or box")
    ability = ops.can_run()
    if not ability.ok:
        raise HTTPException(409, detail=ability.reason)
    action = "restart" if body.target == "engine" else "reboot"
    entry = logged(request, action, "engine restart" if action == "restart" else "box reboot")
    try:
        ops.start_helper(action)
    except (ops.CannotRun, OSError) as exc:
        store_of(request).finish(entry, f"failed: {exc}")
        raise HTTPException(409, detail=str(exc)) from None
    store_of(request).finish(entry, "started")
    return {"message": ("The engine is restarting. Cameras stop for about 20 seconds."
                        if action == "restart" else
                        "The box is rebooting. Everything stops for about 2 minutes, then starts on its own.")}
