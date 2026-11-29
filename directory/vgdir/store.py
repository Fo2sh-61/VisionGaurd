"""The directory's one SQLite file (spec 033, data-model.md).

Rules this module keeps:

* Every change of an account, an access row or a site is written to `audit`
  and committed BEFORE the change itself. The change then runs as its own step.
  A failed change leaves an audit line that says what was attempted.
* Times are Unix seconds from the injected clock. Nothing here sleeps or reads
  the wall clock by itself.
* Passwords and session tokens: only hashes are stored. A report's "since" is
  the directory's clock (`report.received_at`), never the box's.
"""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import sqlite3
import threading
from dataclasses import dataclass
from typing import Callable

from vgdir import passwords

Clock = Callable[[], float]

SESSION_IDLE_S = 12 * 3600
INVITE_S = 24 * 3600
LOCK_AFTER = 5
LOCK_WINDOW_S = 15 * 60
LOCK_FOR_S = 15 * 60

SCHEMA = """
CREATE TABLE IF NOT EXISTS account (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT NOT NULL UNIQUE COLLATE NOCASE,
    name TEXT NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('owner','customer')),
    password_hash TEXT,
    disabled INTEGER NOT NULL DEFAULT 0,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS session (
    token_hash TEXT PRIMARY KEY,
    account_id INTEGER NOT NULL REFERENCES account(id),
    created_at REAL NOT NULL,
    last_used REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS invite (
    token_hash TEXT PRIMARY KEY,
    account_id INTEGER NOT NULL REFERENCES account(id),
    expires_at REAL NOT NULL,
    used INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS site (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    customer TEXT NOT NULL,
    secret_hash TEXT NOT NULL UNIQUE,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS access (
    account_id INTEGER NOT NULL REFERENCES account(id),
    site_id TEXT NOT NULL REFERENCES site(id),
    alerts INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (account_id, site_id)
);
CREATE TABLE IF NOT EXISTS report (
    site_id TEXT PRIMARY KEY REFERENCES site(id),
    first_at REAL NOT NULL,
    received_at REAL NOT NULL,
    body TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS outage (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    site_id TEXT NOT NULL REFERENCES site(id),
    since REAL NOT NULL,
    down_sent_at REAL,
    back_at REAL,
    back_sent_at REAL
);
CREATE TABLE IF NOT EXISTS audit (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    at REAL NOT NULL,
    actor TEXT NOT NULL,
    action TEXT NOT NULL,
    subject TEXT NOT NULL,
    detail TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS login_attempt (
    email_key TEXT NOT NULL,
    at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS login_lock (
    email_key TEXT PRIMARY KEY,
    until REAL NOT NULL
);
"""


class DirectoryError(Exception):
    """Base for refusals whose message is safe to show a person."""


class NotFound(DirectoryError):
    pass


class Conflict(DirectoryError):
    pass


class BadLogin(DirectoryError):
    pass


class Locked(DirectoryError):
    def __init__(self, until: float, now: float) -> None:
        self.until = until
        minutes = max(1, int((until - now + 59) // 60))
        super().__init__(f"Too many wrong attempts. Try again in {minutes} minutes.")


@dataclass(frozen=True)
class Account:
    id: int
    email: str
    name: str
    kind: str
    disabled: bool

    @property
    def is_owner(self) -> bool:
        return self.kind == "owner"


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def email_key(email: str) -> str:
    return (email or "").strip().lower()[:254]


def _account(row: sqlite3.Row) -> Account:
    return Account(row["id"], row["email"], row["name"], row["kind"], bool(row["disabled"]))


class Store:
    def __init__(self, path: str, clock: Clock) -> None:
        self.path = path
        self.clock = clock
        self._lock = threading.RLock()
        self._db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA foreign_keys = ON")
        self._db.executescript(SCHEMA)

    def close(self) -> None:
        with self._lock:
            self._db.close()

    # ---------------------------------------------------------------- plumbing

    def _q(self, sql: str, args: tuple = ()) -> list[sqlite3.Row]:
        with self._lock:
            return self._db.execute(sql, args).fetchall()

    def _one(self, sql: str, args: tuple = ()) -> sqlite3.Row | None:
        rows = self._q(sql, args)
        return rows[0] if rows else None

    def _x(self, sql: str, args: tuple = ()) -> int:
        with self._lock:
            return self._db.execute(sql, args).rowcount

    # ------------------------------------------------------------------- audit

    def audit(self, actor: str, action: str, subject: str, detail: str = "") -> None:
        """Written and committed on its own (autocommit) before any change."""
        self._x("INSERT INTO audit (at, actor, action, subject, detail) VALUES (?,?,?,?,?)",
                (self.clock(), actor, action, subject, detail))

    def audit_rows(self) -> list[dict]:
        return [dict(r) for r in self._q("SELECT * FROM audit ORDER BY id")]

    # ---------------------------------------------------------------- accounts

    def get_account(self, account_id: int) -> Account | None:
        row = self._one("SELECT * FROM account WHERE id=?", (account_id,))
        return _account(row) if row else None

    def get_account_by_email(self, email: str) -> Account | None:
        row = self._one("SELECT * FROM account WHERE email=?", (email_key(email),))
        return _account(row) if row else None

    def list_accounts(self) -> list[Account]:
        return [_account(r) for r in self._q("SELECT * FROM account ORDER BY id")]

    def owners(self) -> list[Account]:
        return [_account(r) for r in self._q(
            "SELECT * FROM account WHERE kind='owner' AND disabled=0 ORDER BY id")]

    def create_account(self, actor: str, email: str, name: str, kind: str) -> Account:
        key = email_key(email)
        if "@" not in key or len(key) < 3:
            raise DirectoryError("That is not an email address.")
        if kind not in ("owner", "customer"):
            raise DirectoryError("An account is an owner or a customer.")
        if not (name or "").strip():
            raise DirectoryError("An account needs a name.")
        if self.get_account_by_email(key):
            raise Conflict("An account with that email already exists.")
        self.audit(actor, "account.create", key, f"kind={kind}")
        return self._do_create_account(key, name.strip(), kind)

    def _do_create_account(self, key: str, name: str, kind: str) -> Account:
        with self._lock:
            cur = self._db.execute(
                "INSERT INTO account (email, name, kind, created_at) VALUES (?,?,?,?)",
                (key, name, kind, self.clock()))
            row = self._db.execute("SELECT * FROM account WHERE id=?", (cur.lastrowid,)).fetchone()
        return _account(row)

    def set_disabled(self, actor: str, account_id: int, disabled: bool) -> None:
        acc = self.get_account(account_id)
        if acc is None:
            raise NotFound("No such account.")
        self.audit(actor, "account.disable" if disabled else "account.enable", acc.email)
        self._do_set_disabled(account_id, disabled)

    def _do_set_disabled(self, account_id: int, disabled: bool) -> None:
        self._x("UPDATE account SET disabled=? WHERE id=?", (1 if disabled else 0, account_id))
        if disabled:
            self._x("DELETE FROM session WHERE account_id=?", (account_id,))

    # ----------------------------------------------------------------- invites

    def issue_invite(self, actor: str, account_id: int) -> tuple[str, float]:
        """A first-sign-in link's token, once. 24 h, one use. Re-issuing voids older ones."""
        acc = self.get_account(account_id)
        if acc is None:
            raise NotFound("No such account.")
        self.audit(actor, "invite.issue", acc.email)
        return self._do_issue_invite(account_id)

    def _do_issue_invite(self, account_id: int) -> tuple[str, float]:
        token = secrets.token_urlsafe(32)
        expires = self.clock() + INVITE_S
        with self._lock:
            self._db.execute("UPDATE invite SET used=1 WHERE account_id=? AND used=0", (account_id,))
            self._db.execute(
                "INSERT INTO invite (token_hash, account_id, expires_at) VALUES (?,?,?)",
                (hash_token(token), account_id, expires))
        return token, expires

    def redeem_invite(self, token: str, password: str) -> Account:
        row = self._one("SELECT * FROM invite WHERE token_hash=?", (hash_token(token or ""),))
        if row is None or row["used"] or row["expires_at"] <= self.clock():
            raise BadLogin("That link has expired or was already used. Ask for a new one.")
        acc = self.get_account(row["account_id"])
        if acc is None or acc.disabled:
            raise BadLogin("That link has expired or was already used. Ask for a new one.")
        hashed = passwords.hash_password(password)  # WeakPassword before anything is written
        self.audit(acc.email, "invite.use", acc.email)
        self._do_redeem(row["token_hash"], acc.id, hashed)
        return acc

    def _do_redeem(self, token_hash: str, account_id: int, hashed: str) -> None:
        with self._lock:
            self._db.execute("UPDATE invite SET used=1 WHERE token_hash=?", (token_hash,))
            self._db.execute("UPDATE account SET password_hash=? WHERE id=?", (hashed, account_id))

    # ------------------------------------------------------------ login, lockout

    def login(self, email: str, password: str) -> Account:
        now = self.clock()
        key = email_key(email)
        lock = self._one("SELECT until FROM login_lock WHERE email_key=?", (key,))
        if lock and lock["until"] > now:
            raise Locked(lock["until"], now)
        row = self._one("SELECT * FROM account WHERE email=?", (key,))
        stored = row["password_hash"] if row else None
        ok = passwords.verify_password(stored, password)
        if ok and row is not None and not row["disabled"]:
            self._x("DELETE FROM login_attempt WHERE email_key=?", (key,))
            self._x("DELETE FROM login_lock WHERE email_key=?", (key,))
            return _account(row)
        self._x("INSERT INTO login_attempt (email_key, at) VALUES (?,?)", (key, now))
        self._x("DELETE FROM login_attempt WHERE at < ?", (now - LOCK_WINDOW_S,))
        n = self._one("SELECT COUNT(*) AS n FROM login_attempt WHERE email_key=? AND at>=?",
                      (key, now - LOCK_WINDOW_S))["n"]
        if n >= LOCK_AFTER:
            until = now + LOCK_FOR_S
            self.audit("system", "login.locked", key, f"{n} wrong attempts")
            self._x("INSERT OR REPLACE INTO login_lock (email_key, until) VALUES (?,?)", (key, until))
            self._x("DELETE FROM login_attempt WHERE email_key=?", (key,))
        raise BadLogin("Wrong email or password.")

    # ---------------------------------------------------------------- sessions

    def new_session(self, account_id: int) -> str:
        token = secrets.token_urlsafe(32)
        now = self.clock()
        self._x("INSERT INTO session (token_hash, account_id, created_at, last_used) VALUES (?,?,?,?)",
                (hash_token(token), account_id, now, now))
        return token

    def session_account(self, token: str | None) -> Account | None:
        if not token:
            return None
        th = hash_token(token)
        row = self._one("SELECT * FROM session WHERE token_hash=?", (th,))
        if row is None:
            return None
        now = self.clock()
        if now - row["last_used"] > SESSION_IDLE_S:
            self._x("DELETE FROM session WHERE token_hash=?", (th,))
            return None
        acc = self.get_account(row["account_id"])
        if acc is None or acc.disabled:
            self._x("DELETE FROM session WHERE token_hash=?", (th,))
            return None
        self._x("UPDATE session SET last_used=? WHERE token_hash=?", (now, th))
        return acc

    def end_session(self, token: str | None) -> None:
        if token:
            self._x("DELETE FROM session WHERE token_hash=?", (hash_token(token),))

    # ------------------------------------------------------------------- sites

    def create_site(self, actor: str, name: str, customer: str) -> tuple[str, str]:
        """Returns (site id, secret). The secret is shown once and never stored."""
        if not (name or "").strip():
            raise DirectoryError("A site needs a name.")
        n = self._one("SELECT COUNT(*) AS n FROM site")["n"]
        site_id = f"s{n + 1}"
        while self._one("SELECT 1 FROM site WHERE id=?", (site_id,)):
            n += 1
            site_id = f"s{n + 1}"
        secret = secrets.token_urlsafe(24)
        self.audit(actor, "site.create", site_id, f"name={name.strip()}")
        self._do_create_site(site_id, name.strip(), (customer or "").strip(), secret)
        return site_id, secret

    def _do_create_site(self, site_id: str, name: str, customer: str, secret: str) -> None:
        self._x("INSERT INTO site (id, name, customer, secret_hash, created_at) VALUES (?,?,?,?,?)",
                (site_id, name, customer, hash_token(secret), self.clock()))

    def get_site(self, site_id: str) -> sqlite3.Row | None:
        return self._one("SELECT * FROM site WHERE id=?", (site_id,))

    def list_sites(self) -> list[sqlite3.Row]:
        return self._q("SELECT * FROM site ORDER BY created_at, id")

    def site_by_secret(self, secret: str) -> sqlite3.Row | None:
        return self._one("SELECT * FROM site WHERE secret_hash=?", (hash_token(secret or ""),))

    # ------------------------------------------------------------------ access

    def grant(self, actor: str, account_id: int, site_id: str, alerts: bool) -> None:
        acc = self.get_account(account_id)
        if acc is None:
            raise NotFound("No such account.")
        if self.get_site(site_id) is None:
            raise NotFound("No such site.")
        self.audit(actor, "access.give", f"{acc.email} -> {site_id}", f"alerts={int(alerts)}")
        self._x("INSERT INTO access (account_id, site_id, alerts) VALUES (?,?,?) "
                "ON CONFLICT(account_id, site_id) DO UPDATE SET alerts=excluded.alerts",
                (account_id, site_id, 1 if alerts else 0))

    def revoke(self, actor: str, account_id: int, site_id: str) -> None:
        acc = self.get_account(account_id)
        if acc is None:
            raise NotFound("No such account.")
        self.audit(actor, "access.remove", f"{acc.email} -> {site_id}")
        self._x("DELETE FROM access WHERE account_id=? AND site_id=?", (account_id, site_id))

    def has_access(self, account_id: int, site_id: str) -> bool:
        return self._one("SELECT 1 FROM access WHERE account_id=? AND site_id=?",
                         (account_id, site_id)) is not None

    def site_ids_for(self, account_id: int) -> set[str]:
        return {r["site_id"] for r in self._q(
            "SELECT site_id FROM access WHERE account_id=?", (account_id,))}

    def access_rows(self) -> list[dict]:
        return [dict(r) for r in self._q("SELECT account_id, site_id, alerts FROM access")]

    def alert_recipients(self, site_id: str) -> list[Account]:
        """Every enabled owner, plus enabled accounts whose access row says alerts=1."""
        rows = self._q(
            "SELECT * FROM account WHERE disabled=0 AND (kind='owner' OR id IN "
            "(SELECT account_id FROM access WHERE site_id=? AND alerts=1)) ORDER BY id", (site_id,))
        return [_account(r) for r in rows]

    # ----------------------------------------------------------------- reports

    def save_report(self, site_id: str, body: dict) -> float:
        now = self.clock()
        self._x("INSERT INTO report (site_id, first_at, received_at, body) VALUES (?,?,?,?) "
                "ON CONFLICT(site_id) DO UPDATE SET received_at=excluded.received_at, body=excluded.body",
                (site_id, now, now, json.dumps(body, sort_keys=True)))
        return now

    def get_report(self, site_id: str) -> dict | None:
        row = self._one("SELECT * FROM report WHERE site_id=?", (site_id,))
        if row is None:
            return None
        return {"first_at": row["first_at"], "received_at": row["received_at"],
                "body": json.loads(row["body"])}

    # ----------------------------------------------------------------- outages

    def open_outage(self, site_id: str) -> sqlite3.Row | None:
        return self._one("SELECT * FROM outage WHERE site_id=? AND back_at IS NULL", (site_id,))

    def last_closed_outage(self, site_id: str) -> sqlite3.Row | None:
        return self._one("SELECT * FROM outage WHERE site_id=? AND back_at IS NOT NULL "
                         "ORDER BY id DESC LIMIT 1", (site_id,))

    def start_outage(self, site_id: str, since: float, down_sent_at: float) -> int:
        """Opens an outage with its down message already marked sent (at most once)."""
        with self._lock:
            if self.open_outage(site_id):
                return -1
            cur = self._db.execute(
                "INSERT INTO outage (site_id, since, down_sent_at) VALUES (?,?,?)",
                (site_id, since, down_sent_at))
            return int(cur.lastrowid)

    def end_outage(self, outage_id: int, back_at: float) -> None:
        self._x("UPDATE outage SET back_at=?, back_sent_at=? WHERE id=?",
                (back_at, back_at, outage_id))

    def outage_rows(self, site_id: str) -> list[dict]:
        return [dict(r) for r in self._q("SELECT * FROM outage WHERE site_id=? ORDER BY id", (site_id,))]


# ------------------------------------------------------------------ ticket key

def load_or_create_ticket_key(directory: str):
    """One Ed25519 key per directory, made on first run, kept beside the database."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    path = os.path.join(directory, "ticket_key.pem")
    if os.path.exists(path):
        with open(path, "rb") as fh:
            return serialization.load_pem_private_key(fh.read(), password=None)
    key = Ed25519PrivateKey.generate()
    pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                            serialization.NoEncryption())
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as fh:
        fh.write(pem)
    return key


def public_hex(private_key) -> str:
    from cryptography.hazmat.primitives import serialization

    return private_key.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()
