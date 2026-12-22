"""The developer app's window on the shared accounts (spec 035, task T010).

Owner's PC only. It talks to the Supabase project with the owner's SECRET key,
which lives in one file on this PC and is read at the moment of each call:

    %USERPROFILE%\\.visionguard\\supabase_secret.key     one line, ``sb_secret_...``
    %USERPROFILE%\\.visionguard\\supabase.json           {"url": "...", "publishable": "..."}

The project address and the publishable key are public (contracts/supabase.md),
so the second file is optional. The secret key is never logged, never returned
by a route and never part of an error sentence: every text that leaves this
module is scrubbed of it first.

Passwords cannot be read back: Supabase keeps only a hash. What the owner gets
instead is a NEW password, made here, returned once and kept nowhere (045).

Every change writes an ``audit`` row FIRST. If that write fails, nothing else
is done and the error says so.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import secrets
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

DEFAULT_URL = "https://eepvhvxghswawfcrpznq.supabase.co"
DEFAULT_PUBLISHABLE = "sb_publishable__dxDWpW4_XP2V9_g2enmfw_q1h0_GcK"
ACTOR = "developer-app"
ROLES = ("admin", "it")
PAGE_SIZE = 100
MAX_PAGES = 200  # 20,000 people; a runaway loop is a bug, not a feature

KEY_ENV = "VG_SUPABASE_KEY_FILE"
CONFIG_ENV = "VG_SUPABASE_CONFIG"
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
SITE_ID = re.compile(r"^[a-z0-9][a-z0-9_-]{0,31}$")

# (method, url, headers, body) -> (status, body). Raises OSError when nothing answers.
Http = Callable[[str, str, dict, "bytes | None"], "tuple[int, bytes]"]


class AccountsError(Exception):
    """A plain sentence for the person using the console.

    ``kind``: ``no_key`` | ``unreachable`` | ``refused`` | ``invalid`` | ``conflict``.
    """

    def __init__(self, message: str, kind: str = "refused", status: int = 400):
        super().__init__(message)
        self.kind = kind
        self.status = status


def _dot_dir() -> Path:
    return Path(os.environ.get("USERPROFILE") or Path.home()) / ".visionguard"


def default_key_file() -> Path:
    return Path(os.environ[KEY_ENV]) if os.environ.get(KEY_ENV) else _dot_dir() / "supabase_secret.key"


def default_config_file() -> Path:
    return Path(os.environ[CONFIG_ENV]) if os.environ.get(CONFIG_ENV) else _dot_dir() / "supabase.json"


def urllib_http(method: str, url: str, headers: dict, body: bytes | None) -> tuple[int, bytes]:
    """The real transport. An HTTP error status is an answer, not an exception."""
    request = urllib.request.Request(url, data=body, method=method, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=15) as response:  # noqa: S310 (https, checked)
            return response.status, response.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()
    except urllib.error.URLError as exc:
        raise OSError(str(exc.reason)) from None


@dataclass
class Settings:
    url: str
    publishable: str


class Accounts:
    def __init__(self, key_file: Path | None = None, config_file: Path | None = None,
                 http: Http | None = None, base_url: str | None = None):
        self._key_file = key_file or default_key_file()
        self._config_file = config_file or default_config_file()
        self._http = http or urllib_http
        self._base_url = base_url
        self._bearer: bool | None = None  # None = not yet known, False = apikey alone worked

    # ------------------------------------------------------------ settings and key

    def settings(self) -> Settings:
        url, publishable = DEFAULT_URL, DEFAULT_PUBLISHABLE
        if self._config_file.exists():
            try:
                data = json.loads(self._config_file.read_text(encoding="utf-8-sig"))
                url = str(data.get("url") or url)
                publishable = str(data.get("publishable") or publishable)
            except (OSError, ValueError, AttributeError):
                raise AccountsError(
                    f"The settings file at {self._config_file} is not valid. "
                    'It should look like {"url": "https://...supabase.co", "publishable": "sb_publishable_..."}.',
                    "invalid", 503) from None
        if self._base_url:
            url = self._base_url
        if not re.match(r"^https?://[^\s/]+", url):
            raise AccountsError(f"The Supabase address in {self._config_file} is not a web address.",
                                "invalid", 503)
        return Settings(url.rstrip("/"), publishable)

    def _secret(self) -> str:
        path = self._key_file
        try:
            text = path.read_text(encoding="utf-8-sig")
        except OSError:
            raise AccountsError(
                f"Supabase secret key not found at {path}. Save the key there as one line "
                "starting with sb_secret_ (Supabase dashboard, Project Settings, API keys).",
                "no_key", 503) from None
        line = text.strip()
        if not line.startswith("sb_secret_") or len(line) < 20 or re.search(r"\s", line):
            raise AccountsError(
                f"The file at {path} does not hold a Supabase secret key. "
                "It must be one line starting with sb_secret_.", "no_key", 503)
        return line

    def has_key(self) -> bool:
        try:
            self._secret()
            return True
        except AccountsError:
            return False

    # ------------------------------------------------------------ transport

    def _call(self, method: str, path: str, body: Any = None, extra: dict | None = None,
              hide: str = "") -> Any:
        """One call. Returns parsed JSON (or None). Raises AccountsError, never with the key
        or with ``hide`` (a password on its way out) in it."""
        secret = self._secret()
        cfg = self.settings()
        url = cfg.url + path
        payload = None if body is None else json.dumps(body).encode()

        def send(bearer: bool) -> tuple[int, bytes]:
            headers = {"apikey": secret, "User-Agent": "visionguard-developer-app"}
            if bearer:
                headers["Authorization"] = f"Bearer {secret}"
            if payload is not None:
                headers["Content-Type"] = "application/json"
            headers.update(extra or {})
            return self._http(method, url, headers, payload)

        def scrub(text: str) -> str:
            text = text.replace(secret, "[key]")
            return text.replace(hide, "[password]") if hide else text

        try:
            status, raw = send(bool(self._bearer))
            if status in (401, 403) and self._bearer is None:
                # UNVERIFIED fallback: the new key style should work with apikey alone;
                # if the Auth admin API refuses that, try once with Authorization as well.
                status2, raw2 = send(True)
                if status2 not in (401, 403):
                    self._bearer = True
                status, raw = status2, raw2
            elif status < 400 and self._bearer is None:
                self._bearer = False
        except OSError as exc:
            raise AccountsError(f"Supabase did not answer: {scrub(str(exc))}", "unreachable", 502) from None

        if status >= 500:
            raise AccountsError(f"Supabase answered {status}: {scrub(_message(raw))}",
                                "unreachable", 502)
        if status >= 400:
            raise AccountsError(f"Supabase refused ({status}): {scrub(_message(raw))}",
                                "refused", 502)
        if not raw:
            return None
        try:
            return json.loads(raw)
        except ValueError:
            raise AccountsError("Supabase answered with something that is not JSON.",
                                "unreachable", 502) from None

    # ------------------------------------------------------------ reading

    def _users(self) -> list[dict]:
        users: list[dict] = []
        for page in range(1, MAX_PAGES + 1):
            answer = self._call("GET", f"/auth/v1/admin/users?page={page}&per_page={PAGE_SIZE}")
            batch = answer.get("users", []) if isinstance(answer, dict) else []
            users.extend(batch)
            if len(batch) < PAGE_SIZE:
                break
        return users

    def list_accounts(self) -> list[dict]:
        users = self._users()
        assignments = {a["user_id"]: a for a in self._call("GET", "/rest/v1/assignment?select=*") or []}
        ticks: dict[str, list[str]] = {}
        for row in self._call("GET", "/rest/v1/alert_recipient?select=*") or []:
            ticks.setdefault(row["user_id"], []).append(row["site_id"])
        out = []
        for user in users:
            meta = user.get("user_metadata") or {}
            app = user.get("app_metadata") or {}
            given = assignments.get(user["id"])
            alerts = sorted(ticks.get(user["id"], []))
            out.append({
                "id": user["id"],
                "email": user.get("email") or "",
                "name": str(meta.get("name") or meta.get("full_name") or meta.get("user_name") or ""),
                "createdAt": user.get("created_at"),
                "lastSignInAt": user.get("last_sign_in_at"),
                "assignment": None if given is None else {
                    "siteId": given["site_id"], "role": given["role"],
                    "alert": given["site_id"] in alerts},
                "alerts": alerts,
                "isSuper": app.get("vg_super") is True,
            })
        out.sort(key=lambda a: (a["createdAt"] or ""), reverse=True)
        return out

    def list_sites(self) -> list[dict]:
        rows = self._call("GET", "/rest/v1/site?select=id,name,created_at&order=id") or []
        return [{"id": r["id"], "name": r.get("name") or "", "createdAt": r.get("created_at")}
                for r in rows]

    # ------------------------------------------------------------ writing

    def _audit(self, action: str, subject: str, detail: dict) -> None:
        try:
            self._call("POST", "/rest/v1/audit", {
                "actor": ACTOR, "action": action, "subject": subject,
                "detail": json.dumps(detail, sort_keys=True)})
        except AccountsError as exc:
            if exc.kind == "no_key":
                raise
            raise AccountsError(
                f"The audit entry could not be written, so nothing was changed. ({exc})",
                exc.kind, exc.status) from None

    def _user(self, user_id: str) -> dict:
        if not re.fullmatch(r"[0-9a-fA-F-]{36}", user_id or ""):
            raise AccountsError("That is not an account id.", "invalid", 400)
        try:
            return self._call("GET", f"/auth/v1/admin/users/{user_id}")
        except AccountsError as exc:
            if "(404)" in str(exc):
                raise AccountsError("That account does not exist.", "invalid", 404) from None
            raise

    def _set_claims(self, user: dict, changes: dict) -> None:
        """Merge into app_metadata, keeping every other key. ``None`` removes a key."""
        merged = dict(user.get("app_metadata") or {})
        merged.update(changes)
        self._call("PUT", f"/auth/v1/admin/users/{user['id']}", {"app_metadata": merged})

    def _require_site(self, site_id: str) -> None:
        rows = self._call("GET", f"/rest/v1/site?id=eq.{_q(site_id)}&select=id") or []
        if not rows:
            raise AccountsError(f"There is no site '{site_id}'. Create it first.", "invalid", 404)

    def assign(self, user_id: str, site_id: str, role: str) -> None:
        if role not in ROLES:
            raise AccountsError("The role must be admin or it.", "invalid", 400)
        user = self._user(user_id)
        self._require_site(site_id)
        self._audit("assign", user_id, {"email": user.get("email"), "site": site_id, "role": role})
        self._call("POST", "/rest/v1/assignment?on_conflict=user_id",
                   {"user_id": user_id, "site_id": site_id, "role": role},
                   {"Prefer": "resolution=merge-duplicates,return=representation"})
        # one site per person: ticks for any other site go with the move
        self._call("DELETE", f"/rest/v1/alert_recipient?user_id=eq.{_q(user_id)}"
                             f"&site_id=neq.{_q(site_id)}")
        self._set_claims(user, {"vg_site": site_id, "vg_role": role})

    def unassign(self, user_id: str) -> None:
        user = self._user(user_id)
        self._audit("unassign", user_id, {"email": user.get("email")})
        self._call("DELETE", f"/rest/v1/assignment?user_id=eq.{_q(user_id)}")
        self._call("DELETE", f"/rest/v1/alert_recipient?user_id=eq.{_q(user_id)}")
        self._set_claims(user, {"vg_site": None, "vg_role": None})

    def alert(self, user_id: str, site_id: str, on: bool) -> None:
        user = self._user(user_id)
        given = self._call("GET", f"/rest/v1/assignment?user_id=eq.{_q(user_id)}&select=site_id") or []
        if not given or given[0]["site_id"] != site_id:
            raise AccountsError("Offline emails go only to someone assigned to that site.",
                                "invalid", 409)
        self._audit("alert-on" if on else "alert-off", user_id,
                    {"email": user.get("email"), "site": site_id})
        if on:
            self._call("POST", "/rest/v1/alert_recipient?on_conflict=user_id,site_id",
                       {"user_id": user_id, "site_id": site_id},
                       {"Prefer": "resolution=merge-duplicates,return=representation"})
        else:
            self._call("DELETE", f"/rest/v1/alert_recipient?user_id=eq.{_q(user_id)}"
                                 f"&site_id=eq.{_q(site_id)}")

    def set_super(self, user_id: str, on: bool) -> None:
        user = self._user(user_id)
        self._audit("super-on" if on else "super-off", user_id, {"email": user.get("email")})
        self._set_claims(user, {"vg_super": bool(on)})

    def add(self, name: str, email: str, site_id: str = "", role: str = "") -> dict:
        """Make an account, and assign it when a site is given. The password is in
        the answer and nowhere else. ``warning``: the account exists, but the site
        could not be given."""
        name, email, site_id = (name or "").strip(), (email or "").strip().lower(), (site_id or "").strip()
        if not name:
            raise AccountsError("Write the person's name.", "invalid", 400)
        if not EMAIL.match(email):
            raise AccountsError("That is not an email address.", "invalid", 400)
        if site_id:
            if role not in ROLES:
                raise AccountsError("The role must be admin or it.", "invalid", 400)
            self._require_site(site_id)
        taken = AccountsError(f"There is already an account for {email}. "
                              "To get them in, find it below and press New password.", "conflict", 409)
        if any((u.get("email") or "").lower() == email for u in self._users()):
            raise taken
        password = make_password()
        self._audit("add-account", email, {"site": site_id or None, "role": role if site_id else None})
        try:
            user = self._call("POST", "/auth/v1/admin/users", {
                "email": email, "password": password,
                "email_confirm": True,  # the owner vouches for it; no email is sent
                "user_metadata": {"name": name}}, hide=password)
        except AccountsError as exc:
            if "(422)" in str(exc) and "already" in str(exc).lower():  # signed up meanwhile
                raise taken from None
            raise
        warning = None
        if site_id:
            try:
                self.assign(user["id"], site_id, role)
            except AccountsError as exc:
                warning = f"The account was made, but not assigned to the site. {exc}"
        return {"id": user["id"], "email": email, "password": password, "warning": warning}

    def new_password(self, user_id: str) -> dict:
        user = self._user(user_id)
        password = make_password()
        self._audit("new-password", user_id, {"email": user.get("email")})
        self._call("PUT", f"/auth/v1/admin/users/{user['id']}", {"password": password}, hide=password)
        return {"id": user["id"], "email": user.get("email") or "", "password": password}

    def delete(self, user_id: str) -> None:
        """For good. The assignment and email ticks go with it (on delete cascade)."""
        user = self._user(user_id)
        if (user.get("app_metadata") or {}).get("vg_super") is True:
            raise AccountsError("This account has developer access. Take that away first, then delete it.",
                                "conflict", 409)
        self._audit("delete-account", user_id, {"email": user.get("email")})
        self._call("DELETE", f"/auth/v1/admin/users/{user['id']}")

    def create_site(self, site_id: str, name: str) -> dict:
        site_id, name = (site_id or "").strip(), (name or "").strip()
        if not SITE_ID.match(site_id):
            raise AccountsError("The site id must be lowercase letters, digits, - or _, "
                                "starting with a letter or digit (at most 32 characters).",
                                "invalid", 400)
        if not name:
            raise AccountsError("Give the site a name.", "invalid", 400)
        if self._call("GET", f"/rest/v1/site?id=eq.{_q(site_id)}&select=id"):
            raise AccountsError(f"There is already a site '{site_id}'.", "conflict", 409)
        secret = secrets.token_urlsafe(32)
        self._audit("create-site", site_id, {"name": name})
        self._call("POST", "/rest/v1/site", {
            "id": site_id, "name": name,
            "secret_hash": hashlib.sha256(secret.encode()).hexdigest()})
        cfg = self.settings()
        code = link_code(cfg.url, cfg.publishable, site_id, secret)
        return {"id": site_id, "name": name, "linkCode": code}


def make_password() -> str:
    """Easy to read out: four groups of four, no look-alike letters. Always holds a
    small letter, a capital, a digit and a symbol, whatever Supabase is set to ask for."""
    alphabet = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKMNPQRSTUVWXYZ23456789"
    while True:
        text = "".join(secrets.choice(alphabet) for _ in range(16))
        if any(c.islower() for c in text) and any(c.isupper() for c in text) and any(c.isdigit() for c in text):
            return "-".join(text[i:i + 4] for i in range(0, 16, 4))


def link_code(url: str, publishable: str, site_id: str, secret: str) -> str:
    body = json.dumps({"v": 1, "url": url, "key": publishable, "site": site_id,
                       "secret": secret}, separators=(",", ":")).encode()
    return "vgs1." + base64.urlsafe_b64encode(body).decode().rstrip("=")


def _q(value: str) -> str:
    from urllib.parse import quote
    return quote(str(value), safe="")


def _message(raw: bytes) -> str:
    try:
        data = json.loads(raw)
        if isinstance(data, dict):
            for name in ("message", "msg", "error_description", "error", "hint"):
                if data.get(name):
                    return str(data[name])[:300]
    except ValueError:
        pass
    return "no reason given"
