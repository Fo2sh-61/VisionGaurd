"""Who belongs to whom: a person's profile and an adult's links to children.

Spec 038, slice 3. Two sidecar tables in the gallery's own database file:

- `person_extra`: room, family, relation and phones of one person.
- `person_link`: an authorised adult and a child they may collect, with an
  optional last valid day.

Both reference `person(id) ON DELETE CASCADE`. Removing a person from the
gallery erases their profile and every link that mentions them in the same
delete (N3-FR-002); nothing here has to remember to. That only works on a
connection with `foreign_keys=ON`, which `db.connect` sets on every one.

**`valid_until` is the last valid day, inclusive, in the site's local date.**
A permission that "ended on 30 Jun" still works on 30 Jun and reads "permission
ended" from 1 Jul. It is a calendar date with no time of day and no zone: an
instant would move the day depending on who reads it. `link()` refuses a
`datetime` for that reason.

This file holds no face, no picture and no number a person did not type.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from vg import db
from vg.identity.gallery import SCHEMA as PERSON_SCHEMA

SCHEMA = """
CREATE TABLE IF NOT EXISTS person_extra (
    person_id   TEXT PRIMARY KEY REFERENCES person(id) ON DELETE CASCADE,
    room_id     TEXT,
    family      TEXT,
    relation    TEXT,
    phones      TEXT NOT NULL DEFAULT '[]'
);

CREATE TABLE IF NOT EXISTS person_link (
    adult_id    TEXT NOT NULL REFERENCES person(id) ON DELETE CASCADE,
    child_id    TEXT NOT NULL REFERENCES person(id) ON DELETE CASCADE,
    valid_until DATE,
    created_at  TEXT NOT NULL,
    PRIMARY KEY (adult_id, child_id)
);
CREATE INDEX IF NOT EXISTS idx_person_link_child ON person_link(child_id);
"""

RELATIONS = ("mother", "father", "grandparent", "aunt", "uncle", "sibling",
             "nanny", "driver", "other")

FAMILY_MAX = 80
ROOM_ID_MAX = 80
PHONES_MAX = 5
PHONE_MAX = 30
FIELDS = ("room_id", "family", "relation", "phones")


class LinkError(ValueError):
    """A profile or link that cannot be saved. The message is a sentence."""


@dataclass(frozen=True)
class Extra:
    person_id: str
    room_id: str | None = None
    family: str | None = None
    relation: str | None = None
    phones: tuple[str, ...] = ()


@dataclass(frozen=True)
class Link:
    adult_id: str
    child_id: str
    valid_until: date | None = None

    def ended_on(self, today: date) -> bool:
        """Is today past the last valid day?"""
        return self.valid_until is not None and today > self.valid_until


def as_date(value) -> date | None:
    """A `date`, an ISO `YYYY-MM-DD` string or None. Never an instant."""
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        raise LinkError("The end of a permission is a day, not a time.")
    if isinstance(value, date):
        return value
    try:
        text = str(value).strip()
        if len(text) != 10:
            raise ValueError(text)
        return date.fromisoformat(text)
    except ValueError:
        raise LinkError("The end of a permission is a day, like 2026-06-30.") \
            from None


def _clean(changes: dict) -> dict:
    """The profile fields, trimmed and checked. Raises `LinkError`."""
    unknown = set(changes) - set(FIELDS)
    if unknown:
        raise LinkError(f"Not a profile field: {', '.join(sorted(unknown))}.")
    out: dict = {}
    for key, value in changes.items():
        if key == "phones":
            phones = [str(p).strip() for p in (value or []) if str(p).strip()]
            if len(phones) > PHONES_MAX:
                raise LinkError(f"At most {PHONES_MAX} phone numbers.")
            if any(len(p) > PHONE_MAX for p in phones):
                raise LinkError(f"A phone number can be at most {PHONE_MAX} characters.")
            out[key] = phones
            continue
        text = None if value is None else str(value).strip() or None
        if key == "relation" and text is not None and text not in RELATIONS:
            raise LinkError(f"Relation is one of: {', '.join(RELATIONS)}.")
        if key == "family" and text is not None and len(text) > FAMILY_MAX:
            raise LinkError(f"The family name can be at most {FAMILY_MAX} characters.")
        if key == "room_id" and text is not None and len(text) > ROOM_ID_MAX:
            raise LinkError("That room is not valid.")
        out[key] = text
    return out


def clean_profile(changes: dict) -> dict:
    """The profile fields checked and trimmed, without saving anything: lets a
    caller refuse a bad value before it writes its audit entry. Raises
    `LinkError`."""
    return _clean(changes)


class PersonLinks:
    """Profiles and adult-to-child links, beside the gallery."""

    def __init__(self, database: Path | str) -> None:
        self.path = Path(database)
        self._lock = threading.RLock()
        self._conn = db.connect(self.path)
        # `person` first, so the references have something to point at even
        # when this store is opened before the gallery.
        self._conn.executescript(PERSON_SCHEMA)
        self._conn.executescript(SCHEMA)
        # Added later (Settings > Parents): older files get the columns here.
        have = {r["name"] for r in self._conn.execute("PRAGMA table_info(person_extra)")}
        for column, ddl in (("language", "TEXT NOT NULL DEFAULT 'en'"),
                            ("paused", "INTEGER NOT NULL DEFAULT 0")):
            if column not in have:
                self._conn.execute(f"ALTER TABLE person_extra ADD COLUMN {column} {ddl}")
        self._conn.commit()

    # -- profile ---------------------------------------------------------------

    def extra(self, person_id: str) -> Extra:
        """The profile; an empty one when nothing was saved."""
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM person_extra WHERE person_id = ?",
                (person_id,)).fetchone()
        return _to_extra(row) if row else Extra(person_id)

    def extras(self) -> dict[str, Extra]:
        with self._lock:
            rows = self._conn.execute("SELECT * FROM person_extra").fetchall()
        return {r["person_id"]: _to_extra(r) for r in rows}

    def set_extra(self, person_id: str, **changes) -> Extra:
        """Change only the fields given (`room_id`, `family`, `relation`,
        `phones`). A value of None clears a field. `LinkError` when the person
        does not exist or a value is not valid."""
        clean = _clean(changes)
        with self._lock:
            if not self._exists(person_id):
                raise LinkError("That person does not exist.")
            current = self.extra(person_id)
            merged = {
                "room_id": current.room_id, "family": current.family,
                "relation": current.relation, "phones": list(current.phones),
            }
            merged.update(clean)
            self._conn.execute(
                "INSERT INTO person_extra (person_id, room_id, family, "
                "relation, phones) VALUES (?, ?, ?, ?, ?) "
                "ON CONFLICT(person_id) DO UPDATE SET room_id=excluded.room_id, "
                "family=excluded.family, relation=excluded.relation, "
                "phones=excluded.phones",
                (person_id, merged["room_id"], merged["family"],
                 merged["relation"], json.dumps(merged["phones"])))
            self._conn.commit()
        return self.extra(person_id)

    def messages_of(self, person_id: str) -> tuple[str, bool]:
        """`(language, paused)` for messages to this person; `("en", False)`
        when nothing was saved."""
        with self._lock:
            row = self._conn.execute(
                "SELECT language, paused FROM person_extra WHERE person_id = ?",
                (person_id,)).fetchone()
        return (row["language"], bool(row["paused"])) if row else ("en", False)

    def set_messages(self, person_id: str, language: str | None = None,
                     paused: bool | None = None) -> None:
        """Change the language ("en" or "ar") and/or the paused flag. `LinkError`
        when the person does not exist or the language is not one of the two."""
        if language is not None and language not in ("en", "ar"):
            raise LinkError("The language is en or ar.")
        with self._lock:
            if not self._exists(person_id):
                raise LinkError("That person does not exist.")
            self._conn.execute(
                "INSERT OR IGNORE INTO person_extra (person_id) VALUES (?)",
                (person_id,))
            if language is not None:
                self._conn.execute(
                    "UPDATE person_extra SET language = ? WHERE person_id = ?",
                    (language, person_id))
            if paused is not None:
                self._conn.execute(
                    "UPDATE person_extra SET paused = ? WHERE person_id = ?",
                    (1 if paused else 0, person_id))
            self._conn.commit()

    # -- links -----------------------------------------------------------------

    def link(self, adult_id: str, child_id: str, valid_until=None,
             now: datetime | None = None) -> Link:
        """Let `adult_id` collect `child_id`, until the end of `valid_until`
        (a day, inclusive) or with no end. Saving again changes the end date.
        `LinkError` unless the first is an `Adult` and the second a `Child`."""
        until = as_date(valid_until)
        with self._lock:
            if self._type(adult_id) != "Adult":
                raise LinkError("Only an authorised adult can be linked to a child.")
            if self._type(child_id) != "Child":
                raise LinkError("An adult can only be linked to a child.")
            self._conn.execute(
                "INSERT INTO person_link (adult_id, child_id, valid_until, "
                "created_at) VALUES (?, ?, ?, ?) "
                "ON CONFLICT(adult_id, child_id) DO UPDATE SET "
                "valid_until=excluded.valid_until",
                (adult_id, child_id, until.isoformat() if until else None,
                 (now or datetime.now(timezone.utc)).isoformat()))
            self._conn.commit()
        return Link(adult_id, child_id, until)

    def unlink(self, adult_id: str, child_id: str) -> bool:
        with self._lock:
            cursor = self._conn.execute(
                "DELETE FROM person_link WHERE adult_id = ? AND child_id = ?",
                (adult_id, child_id))
            self._conn.commit()
        return cursor.rowcount > 0

    def link_of(self, adult_id: str, child_id: str) -> Link | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM person_link WHERE adult_id = ? AND child_id = ?",
                (adult_id, child_id)).fetchone()
        return _to_link(row) if row else None

    def children_of(self, adult_id: str) -> list[Link]:
        """What an adult may collect."""
        return self._links("adult_id", adult_id)

    def adults_of(self, child_id: str) -> list[Link]:
        """Who may collect a child."""
        return self._links("child_id", child_id)

    def links_for_child(self, child_id: str) -> dict[str, date | None]:
        """`adult_id -> last valid day` for the adults linked to this child.
        An adult missing from it is not linked at all."""
        return {k.adult_id: k.valid_until for k in self.adults_of(child_id)}

    def all_links(self) -> list[Link]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM person_link ORDER BY adult_id, child_id"
            ).fetchall()
        return [_to_link(r) for r in rows]

    def ending(self, today: date, days: int = 30) -> list[Link]:
        """Links whose last valid day falls from today to `days` days on,
        soonest first. A permission that already ended is not "ending"."""
        last = today + timedelta(days=max(0, days))
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM person_link WHERE valid_until IS NOT NULL "
                "AND valid_until >= ? AND valid_until <= ? "
                "ORDER BY valid_until, adult_id, child_id",
                (today.isoformat(), last.isoformat())).fetchall()
        return [_to_link(r) for r in rows]

    # -- plumbing --------------------------------------------------------------

    def _links(self, column: str, person_id: str) -> list[Link]:
        with self._lock:
            rows = self._conn.execute(
                f"SELECT * FROM person_link WHERE {column} = ? "
                "ORDER BY adult_id, child_id", (person_id,)).fetchall()
        return [_to_link(r) for r in rows]

    def _type(self, person_id: str) -> str | None:
        row = self._conn.execute(
            "SELECT type FROM person WHERE id = ?", (person_id,)).fetchone()
        return row["type"] if row else None

    def _exists(self, person_id: str) -> bool:
        return self._type(person_id) is not None

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def __enter__(self) -> "PersonLinks":
        return self

    def __exit__(self, *exc) -> None:
        self.close()


def _to_extra(row: sqlite3.Row) -> Extra:
    try:
        phones = tuple(str(p) for p in json.loads(row["phones"] or "[]"))
    except ValueError:
        phones = ()
    return Extra(row["person_id"], row["room_id"], row["family"],
                 row["relation"], phones)


def _to_link(row: sqlite3.Row) -> Link:
    try:
        until = date.fromisoformat(row["valid_until"]) if row["valid_until"] else None
    except ValueError:
        # Unreadable is "ended", never "no end": fail closed.
        until = date.min
    return Link(row["adult_id"], row["child_id"], until)
