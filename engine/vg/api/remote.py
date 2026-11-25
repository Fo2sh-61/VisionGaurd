"""Telling a remote request apart, and the limits it gets (spec 020).

**Remote means "came through the relay".** The relay listener
(`vg/remote/gateway.py`) builds each inner request itself and marks it with
`request.state.vg_remote`. Nothing on the wire can set that mark, so a device
cannot claim to be on the site network - unlike an address or a forwarded-for
header, which the 17 Oct (VPN) version had to trust.

Two limits live here, both applied by the engine itself so a screen that ignores
them still gets only what they allow (ported from the 17 Oct version):

* `SnapshotPacer`: a remote camera tile gets one picture per interval. One that
  asks early **waits its turn** and then gets a new picture, so the screen never
  sees a slowed refresh as a fault.
* `StreamSlots`: each remote account may hold a few live views at once. A view
  whose viewer vanished (the phone lost signal without closing) frees its place
  once it has sent nothing for 15 seconds.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from fastapi import Request


def is_remote(request: Request) -> bool:
    """Did this request come through the relay?"""
    return bool(getattr(request.state, "vg_remote", False))


def where_from(request: Request) -> str:
    """Where a request came from, for the audit: never a guess."""
    if is_remote(request):
        return "through the relay"
    address = request.client.host if request.client else None
    return f"from {address or 'an unknown address'} (site network)"


class SnapshotPacer:
    """One remote picture per interval per (session, camera, width).

    A request sooner than `EARLY` x the interval after the last one waits until
    its turn, then gets a new picture. It never gets an error for being early:
    a tile whose refresh was slowed must not look like a broken camera.

    The waits run on FastAPI's worker threads (the snapshot route is a plain
    `def`), so more than `max_waiting` on one session is refused: a runaway
    screen cannot tie up the server's threads.
    """

    EARLY = 0.8

    def __init__(self, max_waiting: int = 4,
                 clock: Callable[[], float] = time.monotonic,
                 sleep: Callable[[float], object] = time.sleep):
        self._max_waiting = max_waiting
        self._clock = clock
        self._sleep = sleep
        self._next: dict[tuple[str, str, int], float] = {}
        self._waiting: dict[str, int] = {}
        self._lock = threading.Lock()

    def waiting(self, session: str) -> int:
        with self._lock:
            return self._waiting.get(session, 0)

    def wait_turn(self, session: str, camera: str, width: int, interval: float) -> bool:
        """Block until this request's turn. False: too many already waiting."""
        key = (session, camera, width)
        with self._lock:
            now = self._clock()
            self._forget_before(now - 60)
            due = self._next.get(key, now)
            if due <= now:
                self._next[key] = now + interval * self.EARLY
                return True
            if self._waiting.get(session, 0) >= self._max_waiting:
                return False
            self._waiting[session] = self._waiting.get(session, 0) + 1
            # The turn after this one, so two early requests queue in order.
            self._next[key] = due + interval * self.EARLY
        try:
            self._sleep(due - now)
        finally:
            with self._lock:
                left = self._waiting.get(session, 1) - 1
                if left:
                    self._waiting[session] = left
                else:
                    self._waiting.pop(session, None)
        return True

    def _forget_before(self, cutoff: float) -> None:
        for key in [k for k, due in self._next.items() if due < cutoff]:
            del self._next[key]


@dataclass(eq=False)
class Slot:
    account: str
    last_sent: float
    open: bool = field(default=True)


class StreamSlots:
    """Each remote account's open live views, so a limit can be held."""

    IDLE_S = 15.0

    def __init__(self, clock: Callable[[], float] = time.monotonic):
        self._clock = clock
        self._slots: list[Slot] = []
        self._lock = threading.Lock()

    def _prune(self) -> None:
        cutoff = self._clock() - self.IDLE_S
        for slot in [s for s in self._slots if s.last_sent < cutoff]:
            slot.open = False
            self._slots.remove(slot)

    def open(self, account: str, limit: int) -> Slot | None:
        """A place for one more live view, or None when the account is full."""
        with self._lock:
            self._prune()
            if sum(1 for s in self._slots if s.account == account) >= limit:
                return None
            slot = Slot(account=account, last_sent=self._clock())
            self._slots.append(slot)
            return slot

    def touch(self, slot: Slot) -> bool:
        """A frame went out. False: this view was freed and must stop."""
        with self._lock:
            self._prune()
            if not slot.open:
                return False
            slot.last_sent = self._clock()
            return True

    def close(self, slot: Slot) -> None:
        with self._lock:
            slot.open = False
            if slot in self._slots:
                self._slots.remove(slot)

    def count(self, account: str) -> int:
        with self._lock:
            self._prune()
            return sum(1 for s in self._slots if s.account == account)
