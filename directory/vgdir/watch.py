"""Is a site online, and who is told when it is not (spec 033, data-model.md).

States are computed from the report's age on the directory's own clock, so a
page is never wrong while the watcher is between ticks:

    never    no report row
    online   last report < 5 minutes ago
    offline  anything older; `since` and `as_of` are the last time it was heard

The watcher only decides about MAIL: one "down" per outage, one "back" per
outage. It opens an outage when a site has been silent more than 5 minutes AND
the directory itself has been up at least 5 minutes (restart grace: right after
a restart every box looks silent, and nobody should get a mail for that).
"""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass
from datetime import datetime, timezone

from vgdir.mail import Mailer
from vgdir.store import Clock, Store

log = logging.getLogger(__name__)

SILENT_S = 5 * 60
GRACE_S = 5 * 60
TICK_S = 30


@dataclass(frozen=True)
class State:
    state: str                 # never | online | offline
    since: float | None
    as_of: float | None


def site_state(store: Store, site_id: str, now: float) -> State:
    rep = store.get_report(site_id)
    if rep is None:
        return State("never", None, None)
    received = rep["received_at"]
    if now - received <= SILENT_S:
        back = store.last_closed_outage(site_id)
        return State("online", back["back_at"] if back else rep["first_at"], received)
    outage = store.open_outage(site_id)
    return State("offline", outage["since"] if outage else received, received)


def _stamp(t: float) -> str:
    return datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


class Watcher:
    def __init__(self, store: Store, mailer: Mailer, clock: Clock) -> None:
        self.store, self.mailer, self.clock = store, mailer, clock
        self.started_at = clock()
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="vgdir-watch", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=5)

    def _run(self) -> None:
        while not self._stop.wait(TICK_S):
            try:
                self.tick()
            except Exception:
                log.exception("watcher tick failed")

    def tick(self) -> int:
        """One pass. Returns how many outages it opened."""
        now = self.clock()
        if now - self.started_at < GRACE_S:
            return 0
        opened = 0
        with self._lock:
            for site in self.store.list_sites():
                rep = self.store.get_report(site["id"])
                if rep is None or now - rep["received_at"] <= SILENT_S:
                    continue
                if self.store.start_outage(site["id"], rep["received_at"], now) < 0:
                    continue  # already open: its one down message is already out
                opened += 1
                self._mail(site, f"{site['name']} is offline",
                           f"The site \"{site['name']}\" ({site['customer'] or 'no customer set'}) "
                           f"has stopped reporting.\nLast heard from it: {_stamp(rep['received_at'])}.\n"
                           "You will get one more message when it is back.")
        return opened

    def report_received(self, site_id: str) -> bool:
        """A valid report arrived. Closes an open outage and sends the one "back" mail."""
        with self._lock:
            outage = self.store.open_outage(site_id)
            if outage is None:
                return False
            now = self.clock()
            self.store.end_outage(outage["id"], now)
            site = self.store.get_site(site_id)
            self._mail(site, f"{site['name']} is back online",
                       f"The site \"{site['name']}\" is reporting again.\n"
                       f"It was last heard from at {_stamp(outage['since'])} and is back "
                       f"at {_stamp(now)}.")
            return True

    def _mail(self, site, subject: str, body: str) -> None:
        sent: set[str] = set()
        for acc in self.store.alert_recipients(site["id"]):
            if acc.email in sent:
                continue
            sent.add(acc.email)
            try:
                self.mailer.send(acc.email, f"VisionGuard: {subject}", body)
            except Exception:
                log.exception("could not mail %s", acc.email)
