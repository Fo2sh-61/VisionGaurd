"""Users and sessions, in the database. The first real access control here.

Before this, `web/src/app/AuthContext.tsx` did:

    localStorage.setItem('vg.role', 'admin')

That was the entire authorisation system. Typing that line into a browser
console made you an administrator of a system holding face data for children,
and the engine never knew a user existed at all.

**Sessions are opaque tokens in this table, not JWTs.** A JWT cannot be
withdrawn before it expires — you can only wait it out or rotate a global
secret and sign everybody out. When a laptop is lost or a member of staff
leaves, "that session is dead now" has to be true immediately, so the token is
a random string whose authority comes from a row that can be deleted.

Only the token's **hash** is stored. The database then holds nothing that can
be replayed if it is copied, which matters because the database is also the
backup, and the backup goes somewhere else.
"""

from __future__ import annotations

import json
import logging
import secrets
import sqlite3
import threading
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from pathlib import Path

from vg.auth.passwords import hash_password, hash_secret, needs_rehash, verify_password
from vg.db import connect

log = logging.getLogger(__name__)

ROLES = ("admin", "it")

#: The languages the console speaks. A **preference**, never a permission —
#: `auth/deps.py` decides what a caller may do by path and must not learn that
#: this exists. A display setting that could change access would be a second
#: permission system hiding behind an appearance control.
LANGUAGES = ("en", "ar")

#: How long a session lasts without use. Short enough that an unattended
#: console in a school office is not a standing door; long enough that an
#: operator is not signing in during an incident.
SESSION_HOURS = 12

#: How long a session lasts when the person ticked "Remember me" at sign-in.
#: Signing out, or an admin disabling the account, still ends it at once.
REMEMBER_HOURS = 7 * 24

SCHEMA = """
CREATE TABLE IF NOT EXISTS app_user (
    id            TEXT PRIMARY KEY,
    email         TEXT NOT NULL UNIQUE COLLATE NOCASE,
    name          TEXT NOT NULL,
    role          TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    created_at    TEXT NOT NULL,
    last_login_at TEXT,
    disabled      INTEGER NOT NULL DEFAULT 0,
    language      TEXT NOT NULL DEFAULT 'en',
    password_changed_at TEXT
);

CREATE TABLE IF NOT EXISTS session (
    token_hash TEXT PRIMARY KEY,
    user_id    TEXT NOT NULL,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    public_id  TEXT,
    user_agent TEXT,
    last_seen  TEXT,
    FOREIGN KEY (user_id) REFERENCES app_user(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_session_user ON session(user_id);

CREATE TABLE IF NOT EXISTS signin_lock (
    email_key        TEXT PRIMARY KEY,
    failures         INTEGER NOT NULL,
    first_failure_at TEXT NOT NULL,
    locked_until     TEXT,
    last_address     TEXT
);

-- Forgot password (spec 043). One row per typed email, account or not, so the
-- limits say nothing about which addresses are real. `asked` is the request
-- times of the last day; the code is only its hash. Rows are swept.
CREATE TABLE IF NOT EXISTS recovery_code (
    email_key     TEXT PRIMARY KEY,
    asked         TEXT NOT NULL,
    last_asked_at TEXT NOT NULL,
    code_hash     TEXT,
    expires_at    TEXT,
    tries         INTEGER NOT NULL DEFAULT 0
);
"""

#: A session's last-seen time is written at most this often (seconds), so an
#: authenticated request costs a write once a minute, not every time.
SEEN_EVERY_S = 60

#: Forgot password (spec 043): how long a code lives, how many wrong tries it
#: survives, and how often one address may ask.
RECOVERY_MINUTES = 10
RECOVERY_TRIES = 5
RECOVERY_GAP_S = 60
RECOVERY_PER_HOUR = 3
RECOVERY_PER_DAY = 6       # each code allows 5 guesses, so this caps guessing over time

#: The longest address RFC 5321 allows; a typed email is cut to it for the key.
MAX_EMAIL_KEY = 254

_ASCII_LOWER = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz")


def email_key(email: str) -> str:
    """The typed email made exactly the way sign-in matches it.

    `strip()`, then lower-case A-Z only, because SQLite's `COLLATE NOCASE`
    folds nothing else: two addresses sign-in treats as different must count
    as different here too, or one person's typos could lock another.
    """
    return email.strip().translate(_ASCII_LOWER)[:MAX_EMAIL_KEY]


class EmailTaken(ValueError):
    """That address already has an account.

    A distinct type because the caller has to tell it apart from a typo in a
    role name, and because the sign-up endpoint must answer it differently
    from every other failure. The message is safe to show a user.
    """


class SetupDone(ValueError):
    """First-start setup was asked for but an account already exists."""


class WrongPassword(ValueError):
    """The current password typed to change it was not right."""


class LastAdmin(ValueError):
    """The change would leave the system with no enabled administrator.

    Distinct so the endpoint can answer 409 with a sentence, while an unknown
    role (also a ValueError) stays a different failure. Safe to show a user.
    """


@dataclass(frozen=True)
class User:
    """A person who can sign in. Never carries the password hash outward."""

    id: str
    email: str
    name: str
    role: str
    disabled: bool = False
    #: Which language this person reads the console in. Theirs alone — the
    #: gate station is shared, and a browser-wide setting would hand the next
    #: guard on shift the previous guard's language.
    language: str = "en"
    #: The last successful sign-in, if there ever was one.
    last_login_at: datetime | None = None
    #: When this person last changed their own password; None when never.
    password_changed_at: datetime | None = None

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"

    @property
    def initials(self) -> str:
        parts = [p for p in self.name.split() if p]
        return "".join(p[0] for p in parts[:2]).upper() or "?"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _parse_time(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def device_label(user_agent: str | None) -> str:
    """A short, plain name for the device a session was started from.

    Built from the browser's own header and kept instead of it: the raw header
    is long and says more than the person's device list needs.
    """
    ua = user_agent or ""
    if "Edg/" in ua or "EdgA/" in ua:
        browser = "Edge"
    elif "OPR/" in ua or "Opera" in ua:
        browser = "Opera"
    elif "Firefox/" in ua or "FxiOS" in ua:
        browser = "Firefox"
    elif "Chrome/" in ua or "CriOS" in ua:
        browser = "Chrome"
    elif "Safari/" in ua:
        browser = "Safari"
    else:
        browser = ""
    if "iPhone" in ua:
        system = "iPhone"
    elif "iPad" in ua:
        system = "iPad"
    elif "Android" in ua:
        system = "Android"
    elif "Windows" in ua:
        system = "Windows"
    elif "Mac OS X" in ua or "Macintosh" in ua:
        system = "Mac"
    elif "CrOS" in ua:
        system = "ChromeOS"
    elif "Linux" in ua or "X11" in ua:
        system = "Linux"
    else:
        system = ""
    if browser and system:
        return f"{browser} on {system}"
    return browser or system or "Unknown device"


def _token_hash(token: str) -> str:
    """SHA-256, not argon2, and on purpose.

    A session token is 256 bits of `secrets` output, so there is no dictionary
    to attack and no work factor worth paying. argon2 here would add ~50 ms to
    every authenticated request in the product for no security gain.
    """
    return sha256(token.encode("utf-8")).hexdigest()


class UserStore:
    """Users and sessions. One connection, guarded, like the other stores."""

    def __init__(self, database: Path | str) -> None:
        self.database = Path(database)
        self._conn: sqlite3.Connection = connect(self.database)
        self._lock = threading.Lock()
        #: The language a new account starts in (spec 032: set per site in the
        #: developer console). A callable so a change reaches the next sign-up.
        self.default_language = None
        with self._lock:
            self._conn.executescript(SCHEMA)
            self._ensure_columns()
            self._conn.commit()

    def _ensure_columns(self) -> None:
        """Add columns that arrived after a database was first created.

        `CREATE TABLE IF NOT EXISTS` does nothing to a table that already
        exists, so a school that has been running since before a column
        existed would never get it. Same approach as `events/vehicles.py`:
        ask what is there and add what is not. No version number to go stale.
        """
        for table, column, ddl in (
            ("app_user", "language", "TEXT NOT NULL DEFAULT 'en'"),
            ("app_user", "password_changed_at", "TEXT"),
            ("session", "public_id", "TEXT"),
            ("session", "user_agent", "TEXT"),
            ("session", "last_seen", "TEXT"),
        ):
            existing = {r["name"] for r in
                        self._conn.execute(f"PRAGMA table_info({table})")}
            if column not in existing:
                self._conn.execute(
                    f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")
        # Sessions that began before the id existed get one, so each can be
        # named in the person's device list.
        for row in self._conn.execute(
                "SELECT token_hash FROM session WHERE public_id IS NULL").fetchall():
            self._conn.execute("UPDATE session SET public_id = ? WHERE token_hash = ?",
                               (secrets.token_hex(8), row["token_hash"]))

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    # -- users --------------------------------------------------------------

    def create_user(self, email: str, name: str, role: str, password: str) -> User:
        """Add an account.

        Raises `EmailTaken` for a duplicate address, `ValueError` for an
        unknown role, and `WeakPassword` for one that is too short. The
        password is hashed before the row is written and is never held
        anywhere else.
        """
        if role not in ROLES:
            raise ValueError(f"unknown role: {role!r}; expected one of {ROLES}")

        language = self.default_language() if callable(self.default_language) else "en"
        if language not in ("en", "ar"):
            language = "en"
        user = User(id=secrets.token_hex(8), email=email.strip(), name=name.strip(),
                    role=role, language=language)
        # Hash first. It is the slow, throwing step, and doing it outside the
        # lock keeps a sign-up storm from queueing behind ~50 ms of argon2
        # each while holding the only connection.
        password_hash = hash_password(password)
        try:
            with self._lock:
                self._conn.execute(
                    "INSERT INTO app_user (id, email, name, role, password_hash,"
                    " created_at, language) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (user.id, user.email, user.name, user.role,
                     password_hash, _now().isoformat(), user.language),
                )
                self._conn.commit()
        except sqlite3.IntegrityError as exc:
            # UNIQUE COLLATE NOCASE on email. Checking first and inserting
            # second would still race two simultaneous sign-ups; the
            # constraint is the only answer that cannot be interleaved.
            raise EmailTaken("That email already has an account.") from exc
        log.info("created %s account for %s", role, user.email)
        return user

    def create_first_admin(self, email: str, name: str, password: str,
                           before=None) -> User:
        """First-start setup (spec 038): make the first administrator, and only
        while there are no accounts at all.

        The check and the insert happen under one lock on the one connection,
        so two callers at once cannot both pass it: the second gets `SetupDone`.
        `before` runs after the check and before the write (the audit entry);
        if it raises, nothing is written. Raises `WeakPassword` as `create_user`
        does, before anything else.
        """
        language = self.default_language() if callable(self.default_language) else "en"
        if language not in ("en", "ar"):
            language = "en"
        user = User(id=secrets.token_hex(8), email=email.strip(), name=name.strip(),
                    role="admin", language=language)
        password_hash = hash_password(password)
        with self._lock:
            if self._conn.execute("SELECT COUNT(*) AS n FROM app_user").fetchone()["n"]:
                raise SetupDone("Setup is already done.")
            if before is not None:
                before()
            self._conn.execute(
                "INSERT INTO app_user (id, email, name, role, password_hash,"
                " created_at, language) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (user.id, user.email, user.name, user.role,
                 password_hash, _now().isoformat(), user.language))
            self._conn.commit()
        log.info("created the first administrator %s", user.email)
        return user

    def set_one_time_password(self, user_id: str) -> str:
        """Spec 032: give `user_id` a new random password, end every session
        it has, and return the password once. It is never stored in clear."""
        import secrets as _secrets

        alphabet = "abcdefghjkmnpqrstuvwxyz23456789"
        password = "-".join("".join(_secrets.choice(alphabet) for _ in range(4)) for _ in range(3))
        password_hash = hash_password(password)
        with self._lock:
            found = self._conn.execute(
                "UPDATE app_user SET password_hash = ?, password_changed_at = ?"
                " WHERE id = ?",
                (password_hash, _now().isoformat(), user_id)).rowcount
            if not found:
                self._conn.rollback()
                raise KeyError(user_id)
            self._conn.execute("DELETE FROM session WHERE user_id = ?", (user_id,))
            self._conn.commit()
        log.info("one-time password set for account %s", user_id)
        return password

    def users(self) -> list[User]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, email, name, role, disabled, language,"
                " last_login_at FROM app_user ORDER BY name"
            ).fetchall()
        return [
            User(id=r["id"], email=r["email"], name=r["name"], role=r["role"],
                 disabled=bool(r["disabled"]), language=r["language"],
                 last_login_at=_parse_time(r["last_login_at"]))
            for r in rows
        ]

    def set_role(self, user_id: str, role: str) -> User:
        """Change an account's role.

        `ValueError` for an unknown role, `KeyError` for an unknown account,
        `LastAdmin` if this would leave no enabled administrator. The count
        and the update happen under one lock hold, so two simultaneous
        demotions cannot each see the other admin still standing. Nothing is
        cached: `user_for_token` reads the role on every request, so the new
        role applies from the next one.
        """
        if role not in ROLES:
            raise ValueError(f"unknown role: {role!r}; expected one of {ROLES}")
        with self._lock:
            row = self._conn.execute(
                "SELECT id, email, name, role, disabled, language, last_login_at"
                " FROM app_user WHERE id = ?", (user_id,)).fetchone()
            if row is None:
                raise KeyError(user_id)
            if row["role"] == "admin" and role != "admin" and not row["disabled"]:
                others = self._conn.execute(
                    "SELECT COUNT(*) AS n FROM app_user"
                    " WHERE role = 'admin' AND disabled = 0 AND id != ?",
                    (user_id,)).fetchone()["n"]
                if others == 0:
                    raise LastAdmin(
                        "This is the only administrator. Make someone else an "
                        "administrator first.")
            self._conn.execute("UPDATE app_user SET role = ? WHERE id = ?",
                               (role, user_id))
            self._conn.commit()
        return User(id=row["id"], email=row["email"], name=row["name"],
                    role=role, disabled=bool(row["disabled"]),
                    language=row["language"],
                    last_login_at=_parse_time(row["last_login_at"]))

    def count(self) -> int:
        with self._lock:
            return int(self._conn.execute(
                "SELECT COUNT(*) AS n FROM app_user").fetchone()["n"])

    def set_disabled(self, user_id: str, disabled: bool) -> None:
        """Disable an account and drop its sessions in the same breath.

        Disabling somebody while leaving their session alive would let them
        keep working for up to SESSION_HOURS after being locked out, which is
        exactly the window the action exists to close.
        """
        with self._lock:
            self._conn.execute("UPDATE app_user SET disabled = ? WHERE id = ?",
                               (1 if disabled else 0, user_id))
            if disabled:
                self._conn.execute("DELETE FROM session WHERE user_id = ?", (user_id,))
            self._conn.commit()

    # -- authentication -----------------------------------------------------

    def authenticate(self, email: str, password: str) -> User | None:
        """Check an email and password. None means no, without saying why.

        The caller gets one bit. Which half failed - unknown account, wrong
        password, disabled account - is deliberately not distinguishable, from
        the response or from its timing.
        """
        with self._lock:
            row = self._conn.execute(
                "SELECT id, email, name, role, password_hash, disabled, language"
                " FROM app_user WHERE email = ? COLLATE NOCASE",
                (email.strip(),),
            ).fetchone()

        stored = row["password_hash"] if row else None
        # Always run a verify, even with no row, so the timing does not say
        # whether the account exists.
        if not verify_password(stored, password):
            return None
        if row["disabled"]:
            return None

        if needs_rehash(stored):
            # The only moment the plaintext is in hand to upgrade the cost.
            with self._lock:
                self._conn.execute(
                    "UPDATE app_user SET password_hash = ? WHERE id = ?",
                    (hash_password(password), row["id"]),
                )
                self._conn.commit()
            log.info("upgraded password hash cost for %s", row["email"])

        with self._lock:
            self._conn.execute(
                "UPDATE app_user SET last_login_at = ? WHERE id = ?",
                (_now().isoformat(), row["id"]),
            )
            self._conn.commit()

        return User(id=row["id"], email=row["email"], name=row["name"],
                    role=row["role"], disabled=False, language=row["language"])

    def set_language(self, user_id: str, language: str) -> None:
        """Change one person's language. Theirs only.

        No caller may pass somebody else's id from the outside — the endpoint
        does not accept one. This takes an id because the store has no idea
        who is asking; the API layer is where "yourself" is decided.
        """
        if language not in LANGUAGES:
            raise ValueError(
                f"unknown language: {language!r}; expected one of {LANGUAGES}")
        with self._lock:
            self._conn.execute(
                "UPDATE app_user SET language = ? WHERE id = ?",
                (language, user_id),
            )
            self._conn.commit()

    def change_password(self, user_id: str, current: str, new: str,
                        keep_token: str | None, before=None) -> datetime:
        """Change one person's own password; end their other sessions.

        `WrongPassword` when `current` is not the stored one, `WeakPassword`
        when `new` is too short (both before anything is written), `KeyError`
        for an unknown account. `before` runs after both checks and before the
        write - the audit entry. The session behind `keep_token` stays signed
        in; every other one of this person's is deleted in the same commit.
        """
        with self._lock:
            row = self._conn.execute(
                "SELECT password_hash FROM app_user WHERE id = ?", (user_id,)).fetchone()
        if row is None:
            raise KeyError(user_id)
        if not verify_password(row["password_hash"], current):
            raise WrongPassword("The current password is not right.")
        new_hash = hash_password(new)       # WeakPassword, before any write
        when = _now()
        with self._lock:
            if before is not None:
                before()
            self._conn.execute(
                "UPDATE app_user SET password_hash = ?, password_changed_at = ?"
                " WHERE id = ?", (new_hash, when.isoformat(), user_id))
            self._conn.execute(
                "DELETE FROM session WHERE user_id = ? AND token_hash != ?",
                (user_id, _token_hash(keep_token or "")))
            self._conn.commit()
        return when

    # -- sessions -----------------------------------------------------------

    def start_session(self, user: User, lifetime_s: float | None = None,
                      user_agent: str | None = None) -> tuple[str, datetime]:
        """Issue a token. Returned once, in plaintext, and never again.

        ``lifetime_s`` overrides the usual SESSION_HOURS ("Remember me").

        The row keeps only the hash, so a copy of the database cannot be
        turned back into a working session.
        """
        token = secrets.token_urlsafe(32)
        now = _now()
        expires = now + (timedelta(seconds=lifetime_s) if lifetime_s is not None
                         else timedelta(hours=SESSION_HOURS))
        with self._lock:
            self._conn.execute(
                "INSERT INTO session (token_hash, user_id, created_at, expires_at,"
                " public_id, user_agent, last_seen) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (_token_hash(token), user.id, now.isoformat(), expires.isoformat(),
                 secrets.token_hex(8), device_label(user_agent), now.isoformat()),
            )
            self._conn.commit()
        return token, expires

    def user_for_token(self, token: str | None) -> User | None:
        """Who is this, if anyone. Expired and disabled both mean nobody."""
        if not token:
            return None
        with self._lock:
            row = self._conn.execute(
                "SELECT u.id, u.email, u.name, u.role, u.disabled, u.language,"
                " u.password_changed_at, s.expires_at, s.last_seen"
                " FROM session s JOIN app_user u ON u.id = s.user_id"
                " WHERE s.token_hash = ?",
                (_token_hash(token),),
            ).fetchone()
        if row is None:
            return None

        try:
            expires = datetime.fromisoformat(row["expires_at"])
        except ValueError:
            return None
        if expires <= _now():
            # Tidy on read: an expired token proves nothing and the row is
            # only taking up space.
            self.end_session(token)
            return None
        if row["disabled"]:
            return None

        now = _now()
        seen = _parse_time(row["last_seen"])
        if seen is None or (now - seen).total_seconds() >= SEEN_EVERY_S:
            with self._lock:
                self._conn.execute("UPDATE session SET last_seen = ? WHERE token_hash = ?",
                                   (now.isoformat(), _token_hash(token)))
                self._conn.commit()

        return User(id=row["id"], email=row["email"], name=row["name"],
                    role=row["role"], disabled=False, language=row["language"],
                    password_changed_at=_parse_time(row["password_changed_at"]))

    def sessions_of(self, user_id: str, current_token: str | None) -> list[dict]:
        """One person's live sessions, newest first. `current` marks the caller's."""
        mine = _token_hash(current_token) if current_token else None
        with self._lock:
            rows = self._conn.execute(
                "SELECT token_hash, public_id, user_agent, created_at, last_seen"
                " FROM session WHERE user_id = ? AND expires_at > ?"
                " ORDER BY created_at DESC", (user_id, _now().isoformat())).fetchall()
        return [dict(id=r["public_id"], label=r["user_agent"] or "Unknown device",
                     created_at=_parse_time(r["created_at"]),
                     last_seen=_parse_time(r["last_seen"]),
                     current=r["token_hash"] == mine) for r in rows]

    def end_session_by_id(self, user_id: str, public_id: str,
                          current_token: str | None, before=None) -> bool:
        """Sign out one of `user_id`'s own sessions. False when it is not theirs,
        is gone, or is the caller's own (that is signing out, a different call).
        `before` runs once the session is found and before it is deleted."""
        with self._lock:
            row = self._conn.execute(
                "SELECT token_hash FROM session WHERE user_id = ? AND public_id = ?",
                (user_id, public_id)).fetchone()
            if row is None or row["token_hash"] == _token_hash(current_token or ""):
                return False
            if before is not None:
                before()
            self._conn.execute("DELETE FROM session WHERE token_hash = ?",
                               (row["token_hash"],))
            self._conn.commit()
        return True

    def end_other_sessions(self, user_id: str, current_token: str | None,
                           before=None) -> int:
        """Sign `user_id` out everywhere except the caller's session."""
        with self._lock:
            if before is not None:
                before()
            cursor = self._conn.execute(
                "DELETE FROM session WHERE user_id = ? AND token_hash != ?",
                (user_id, _token_hash(current_token or "")))
            self._conn.commit()
            return cursor.rowcount

    def end_session(self, token: str | None) -> None:
        """Sign out. Idempotent — an unknown token is already signed out."""
        if not token:
            return
        with self._lock:
            self._conn.execute("DELETE FROM session WHERE token_hash = ?",
                               (_token_hash(token),))
            self._conn.commit()

    def end_all_sessions(self, user_id: str) -> int:
        """Sign a user out everywhere. For a lost laptop, or a leaver."""
        with self._lock:
            cursor = self._conn.execute("DELETE FROM session WHERE user_id = ?",
                                        (user_id,))
            self._conn.commit()
            return cursor.rowcount

    def purge_expired(self) -> int:
        with self._lock:
            cursor = self._conn.execute("DELETE FROM session WHERE expires_at <= ?",
                                        (_now().isoformat(),))
            self._conn.commit()
            return cursor.rowcount

    # -- forgot password (spec 043) -----------------------------------------

    def find_by_email(self, email: str) -> User | None:
        """The account with this address, disabled or not, or None."""
        with self._lock:
            row = self._conn.execute(
                "SELECT id, email, name, role, disabled, language FROM app_user"
                " WHERE email = ? COLLATE NOCASE", (email.strip(),)).fetchone()
        if row is None:
            return None
        return User(id=row["id"], email=row["email"], name=row["name"], role=row["role"],
                    disabled=bool(row["disabled"]), language=row["language"])

    def recovery_ask(self, email: str, now: datetime | None = None) -> bool:
        """Count one request for a code; False when this address may not ask yet.

        One a minute, three an hour and six a day, for any typed address whether or not an
        account has it. Kept in the database, so a restart does not reset it.
        """
        now = now or _now()
        key = email_key(email)
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                self._forget_expired_recovery(now)
                row = self._conn.execute(
                    "SELECT asked FROM recovery_code WHERE email_key = ?", (key,)).fetchone()
                times = [t for t in (_parse_time(x) for x in json.loads(row["asked"]))
                         if t is not None and t > now - timedelta(days=1)] if row else []
                hour = [t for t in times if t > now - timedelta(hours=1)]
                if (times and max(times) > now - timedelta(seconds=RECOVERY_GAP_S)) \
                        or len(hour) >= RECOVERY_PER_HOUR or len(times) >= RECOVERY_PER_DAY:
                    self._conn.rollback()
                    return False
                times.append(now)
                self._conn.execute(
                    "INSERT INTO recovery_code (email_key, asked, last_asked_at)"
                    " VALUES (?, ?, ?) ON CONFLICT(email_key) DO UPDATE SET"
                    " asked = excluded.asked, last_asked_at = excluded.last_asked_at",
                    (key, json.dumps([t.isoformat() for t in times]), now.isoformat()))
                self._conn.commit()
            except BaseException:
                self._conn.rollback()
                raise
        return True

    def recovery_set_code(self, email: str, code: str, now: datetime | None = None) -> None:
        """Keep `code` (as its hash) for this address, replacing any older one."""
        now = now or _now()
        code_hash = hash_secret(code)               # slow: outside the lock
        with self._lock:
            self._conn.execute(
                "UPDATE recovery_code SET code_hash = ?, expires_at = ?, tries = 0"
                " WHERE email_key = ?",
                (code_hash, (now + timedelta(minutes=RECOVERY_MINUTES)).isoformat(),
                 email_key(email)))
            self._conn.commit()

    def reset_password(self, email: str, code: str, new_password: str, allowed,
                       before=None, now: datetime | None = None) -> User | None:
        """Set a new password with a recovery code. None means no, without saying why.

        `WeakPassword` is raised first and spends nothing. A wrong try is
        reserved before the code is checked, so two simultaneous guesses cannot
        both pass the limit of five; the code is used up in the same commit that
        changes the password, so two simultaneous right answers cannot both
        win. `allowed(user_id)` is asked at that last moment (not a website
        account); `before` is the audit entry, run just before the write. Both use
        other connections to this same file, so no transaction may be open here
        while they run: the audit entry would wait for our own lock and be lost.
        `_lock` is what keeps the check and the write together. The
        same commit ends every session of the account and lifts its sign-in lock.
        """
        new_hash = hash_password(new_password)
        now = now or _now()
        key = email_key(email)
        stored = self._recovery_try(key, code, now)
        if stored is None:
            return None
        with self._lock:
            row = self._conn.execute(
                "SELECT code_hash, expires_at FROM recovery_code WHERE email_key = ?",
                (key,)).fetchone()
            account = self._conn.execute(
                "SELECT id, email, name, role, disabled, language FROM app_user"
                " WHERE email = ? COLLATE NOCASE", (email.strip(),)).fetchone()
            if (row is None or row["code_hash"] != stored
                    or (_parse_time(row["expires_at"]) or now) <= now
                    or account is None or account["disabled"]
                    or not allowed(account["id"])):
                return None
            if before is not None:
                before()
            try:
                self._conn.execute(
                    "UPDATE app_user SET password_hash = ?, password_changed_at = ?"
                    " WHERE id = ?", (new_hash, now.isoformat(), account["id"]))
                self._conn.execute("DELETE FROM session WHERE user_id = ?", (account["id"],))
                self._conn.execute("DELETE FROM signin_lock WHERE email_key = ?",
                                   (email_key(account["email"]),))
                self._conn.execute(
                    "UPDATE recovery_code SET code_hash = NULL, expires_at = NULL, tries = 0"
                    " WHERE email_key = ?", (key,))
                self._conn.commit()
            except BaseException:
                self._conn.rollback()
                raise
        return User(id=account["id"], email=account["email"], name=account["name"],
                    role=account["role"], language=account["language"])

    def _recovery_try(self, key: str, code: str, now: datetime) -> str | None:
        """The live code's hash when `code` is it, else None. The try is counted
        before the slow check, so simultaneous guesses cannot slip past the limit."""
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                self._forget_expired_recovery(now)
                row = self._conn.execute(
                    "SELECT code_hash, expires_at, tries FROM recovery_code"
                    " WHERE email_key = ?", (key,)).fetchone()
                stored = None
                if (row is not None and row["code_hash"] and row["tries"] < RECOVERY_TRIES
                        and (_parse_time(row["expires_at"]) or now) > now):
                    stored = row["code_hash"]
                    self._conn.execute(
                        "UPDATE recovery_code SET tries = tries + 1 WHERE email_key = ?", (key,))
                self._conn.commit()
            except BaseException:
                self._conn.rollback()
                raise
        # Always one argon2 check, so a row that is not there takes as long.
        right = verify_password(stored, code if len(code) <= 64 else "")
        return stored if stored is not None and right else None

    def recovery_check(self, email: str, code: str, now: datetime | None = None) -> bool:
        """Is this the live code? It stays usable, and a right answer costs no try."""
        key = email_key(email)
        stored = self._recovery_try(key, code, now or _now())
        if stored is None:
            return False
        with self._lock:
            self._conn.execute(
                "UPDATE recovery_code SET tries = MAX(tries - 1, 0)"
                " WHERE email_key = ? AND code_hash = ?", (key, stored))
            self._conn.commit()
        return True

    def recovery_rows(self) -> list[str]:
        """Every address the recovery table holds. For tests."""
        with self._lock:
            return [r["email_key"] for r in self._conn.execute(
                "SELECT email_key FROM recovery_code ORDER BY email_key")]

    def _forget_expired_recovery(self, now: datetime) -> None:
        """Rows with no live code and no request in the last day. Caller holds the lock."""
        self._conn.execute(
            "DELETE FROM recovery_code WHERE last_asked_at <= ?"
            " AND (code_hash IS NULL OR expires_at <= ?)",
            ((now - timedelta(days=1)).isoformat(), now.isoformat()))

    # -- sign-in lockout (spec 020) -----------------------------------------
    #
    # Kept per typed email whether or not an account has it, so "locked" never
    # tells anybody which addresses are real.

    def locked_until(self, email: str, now: datetime | None = None) -> datetime | None:
        """When this address's lock lifts, or None when it is not locked."""
        now = now or _now()
        with self._lock:
            row = self._conn.execute(
                "SELECT locked_until FROM signin_lock WHERE email_key = ?",
                (email_key(email),)).fetchone()
        if row is None or not row["locked_until"]:
            return None
        until = datetime.fromisoformat(row["locked_until"])
        return until if until > now else None

    def record_failure(self, email: str, address: str | None, attempts: int = 5,
                       window: timedelta = timedelta(minutes=15),
                       lock_for: timedelta = timedelta(minutes=15),
                       now: datetime | None = None) -> datetime | None:
        """Count one wrong password. Returns the lock's end when this one locks.

        A failure while already locked is not counted and changes nothing:
        more attempts never extend a lock.
        """
        now = now or _now()
        key = email_key(email)
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                self._forget_expired_locks(now, window)
                row = self._conn.execute(
                    "SELECT failures, first_failure_at, locked_until FROM signin_lock"
                    " WHERE email_key = ?", (key,)).fetchone()
                if (row is not None and row["locked_until"]
                        and datetime.fromisoformat(row["locked_until"]) > now):
                    self._conn.rollback()
                    return None
                if (row is not None and datetime.fromisoformat(
                        row["first_failure_at"]) + window > now):
                    failures, first = row["failures"] + 1, row["first_failure_at"]
                else:
                    failures, first = 1, now.isoformat()
                until = now + lock_for if failures >= attempts else None
                self._conn.execute(
                    "INSERT OR REPLACE INTO signin_lock (email_key, failures,"
                    " first_failure_at, locked_until, last_address)"
                    " VALUES (?, ?, ?, ?, ?)",
                    (key, failures, first, until.isoformat() if until else None, address))
                self._conn.commit()
            except BaseException:
                self._conn.rollback()
                raise
        return until

    def clear_failures(self, email: str) -> None:
        """A successful sign-in starts the count again."""
        with self._lock:
            self._conn.execute("DELETE FROM signin_lock WHERE email_key = ?",
                               (email_key(email),))
            self._conn.commit()

    def unlock(self, email: str, now: datetime | None = None) -> bool:
        """Lift a lock now. True when there was one to lift."""
        now = now or _now()
        with self._lock:
            locked = self._conn.execute(
                "SELECT 1 FROM signin_lock WHERE email_key = ? AND locked_until > ?",
                (email_key(email), now.isoformat())).fetchone() is not None
            self._conn.execute("DELETE FROM signin_lock WHERE email_key = ?",
                               (email_key(email),))
            self._conn.commit()
        return locked

    def active_locks(self, now: datetime | None = None) -> dict[str, datetime]:
        """Every lock in force, by email key: for the Users page."""
        now = now or _now()
        with self._lock:
            rows = self._conn.execute(
                "SELECT email_key, locked_until FROM signin_lock"
                " WHERE locked_until > ?", (now.isoformat(),)).fetchall()
        return {r["email_key"]: datetime.fromisoformat(r["locked_until"]) for r in rows}

    def lock_rows(self) -> list[str]:
        """Every key the table holds, locked or counting. For tests."""
        with self._lock:
            return [r["email_key"] for r in self._conn.execute(
                "SELECT email_key FROM signin_lock ORDER BY email_key")]

    def _forget_expired_locks(self, now: datetime, window: timedelta) -> None:
        """Rows whose count window and lock have both passed. Caller holds the lock."""
        self._conn.execute(
            "DELETE FROM signin_lock WHERE first_failure_at <= ?"
            " AND (locked_until IS NULL OR locked_until <= ?)",
            ((now - window).isoformat(), now.isoformat()))
