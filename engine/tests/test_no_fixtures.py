"""Nothing invented ever reaches a screen.

The rule these defend is constitution rule 4: **never show anything untrue.**
If something is unavailable, say so plainly with a reason.

`LiveStore` once subclassed the fixture store, which left a trap. Ten live
methods called `super()` when their own data was missing, so a page showed
measured numbers and then, the moment a camera dropped off or a model failed
to load, silently showed invented ones instead. It now subclasses `StoreBase`
(no fixtures) and the fixture double lives in `fixture_store.py`, tests only.

Intermittent is worse than permanent here. A page that is always fake gets
noticed and distrusted. A page that is real until the moment it matters gets
believed.

So: outside demo mode, an unavailable capability returns *empty*, and the
reason travels to `/system/capabilities` for the screen to show. Empty plus a
stated reason is honest. Invented rows are not, however plausible they look.
"""

from __future__ import annotations

import pytest

from vg.api import schemas as S


# -- the ten that used to switch -------------------------------------------
#
# Each is a live method whose own data source is absent. None of them may
# answer with something MockStore made up.

@pytest.mark.parametrize("call, what", [
    (lambda s: s.intrusion_cameras(), "intrusion cameras"),
    (lambda s: s.areas(), "areas"),
    (lambda s: s.people(), "the people directory"),
    (lambda s: s.groups(), "groups"),
])
def test_an_absent_subsystem_returns_nothing_not_fixtures(bare_live_store, call, what):
    assert call(bare_live_store) == [], f"{what} fell back to fixtures"


def test_attendance_without_recognition_is_empty_not_invented(bare_live_store):
    result = bare_live_store.attendance("group", "Everyone", "2026-08-19")
    assert result.present == 0 and result.late == 0
    assert result.days == [] or result.days is None or len(result.days) == 0


def test_track_without_tracking_is_empty_not_invented(bare_live_store):
    result = bare_live_store.track(
        S.TrackQuery(who="Anyone", date="2026-08-19"),
        actor="tester",
    )
    assert result.path == []


def test_site_does_not_borrow_fixture_areas(bare_live_store):
    """`site()` used MockStore as a template and kept its `areas` list."""
    assert bare_live_store.site().areas == []


def test_history_and_group_do_not_fall_back_to_fixtures(bare_live_store):
    """The last two screens that did.

    Both names below are MockStore's own fixtures, so a fall-through returns
    a full page about a child who does not attend this school rather than
    None. What the real ones do instead is in test_person_history.py.
    """
    assert bare_live_store.history("Layla Ahmed") is None
    assert bare_live_store.group("Grade 8") is None


# -- the list the screen checks --------------------------------------------


def test_every_capability_declares_itself(bare_live_store):
    """No capability may be silent about which it is."""
    caps = bare_live_store.capabilities()
    assert caps, "the capability list is empty"
    for cap in caps:
        assert cap.state in (S.DataState.LIVE, S.DataState.UNAVAILABLE)


def test_an_unavailable_capability_says_why(bare_live_store):
    """Rule 4: say so plainly, *with a reason*. Empty alone is not enough."""
    unavailable = [c for c in bare_live_store.capabilities()
                   if c.state == S.DataState.UNAVAILABLE]
    assert unavailable, "nothing is running, so something must be unavailable"
    for cap in unavailable:
        assert cap.reason, f"{cap.key} is unavailable and does not say why"
        assert len(cap.reason) > 10, f"{cap.key}'s reason is not a sentence"


def test_a_live_capability_offers_no_excuse(live_ish_store):
    """A working capability with a reason attached would read as broken."""
    for cap in live_ish_store.capabilities():
        if cap.state == S.DataState.LIVE:
            assert cap.reason is None, f"{cap.key} is live but explains itself"


def test_there_is_no_invented_data_state():
    """VG serves no fixtures, so there is no state that says "invented"."""
    assert {s.value for s in S.DataState} == {"live", "unavailable"}


def test_the_test_double_never_reports_itself_live():
    """The double serves fixtures on purpose. It must not pass for live."""
    from fixture_store import MockStore

    caps = MockStore().capabilities()
    assert caps, "MockStore must declare its capabilities too"
    assert all(c.state == S.DataState.UNAVAILABLE and c.reason for c in caps), \
        "fixtures reported themselves as live"


# -- the list and the data must never contradict each other ----------------


def test_nothing_unavailable_still_returns_rows(bare_live_store):
    """The worst outcome of this change would be a page arguing with itself.

    A banner reading "not available" above three invented breaches is worse
    than either half alone: the rows are the part people believe, and the
    banner just makes the page look buggy rather than empty.

    So for every capability the engine admits it cannot serve, the method that
    serves it must come back with nothing.
    """
    store = bare_live_store
    getters = {
        "breaches": lambda: store.breaches(30),
        "weapons": lambda: store.weapons(None, None),
        "users": lambda: store.users(),
        "attention": lambda: store.attention(),
        "people": lambda: store.people(),
        "groups": lambda: store.groups(),
        "track": lambda: store.track(
            S.TrackQuery(who="Anyone", date="2026-08-19"), actor="t").path,
        "attendance": lambda: store.attendance(
            "group", "Everyone", "2026-08-19").records,
    }

    for cap in store.capabilities():
        if cap.state != S.DataState.UNAVAILABLE or cap.key not in getters:
            continue
        rows = getters[cap.key]()
        assert rows == [], (
            f"{cap.key} is reported unavailable but still returned "
            f"{len(rows)} row(s) - the page would contradict its own banner"
        )


def test_the_audit_trail_is_real_even_though_it_is_unavailable(bare_live_store):
    """`audit` is the one capability flagged unavailable that still has rows.

    It is marked unavailable because it does not survive a restart, not
    because it is invented — what is in there really happened this session,
    and rule 11 requires a track search to be written before its result
    returns. Dropping those rows to satisfy a tidy rule would delete a real
    audit trail, so this pins the exception on purpose.
    """
    store = bare_live_store
    before = len(store.audit(100))
    store.track(S.TrackQuery(who="Someone", date="2026-08-19"), actor="tester")
    after = store.audit(100)

    assert len(after) == before + 1, "a search that found nothing was not logged"
    assert after[-1].action == "track.search"


# -- spec 038: empty start ---------------------------------------------------


def test_the_live_store_carries_no_fixture_state(bare_live_store):
    """The fixture lists left with `MockStore`; none may creep back."""
    for name in ("_zones", "_breaches", "_weapons", "_attention", "_sources",
                 "_people", "_rng", "_site", "_seed_hours", "_follow",
                 "_follow_audit"):
        assert not hasattr(bare_live_store, name), f"LiveStore.{name} is back"
    assert not [n for n in dir(bare_live_store) if n.startswith("_build_")]


def test_the_live_store_does_not_inherit_the_fixture_double():
    from fixture_store import MockStore
    from vg.api.live import LiveStore
    from vg.api.store import StoreBase

    assert issubclass(LiveStore, StoreBase)
    assert not issubclass(LiveStore, MockStore)
    # Ask is shared on purpose: one orchestration, whichever store is mounted.
    assert LiveStore.ask is StoreBase.ask


def test_the_default_store_is_bare_and_live_not_fixtures():
    """A process that never called set_store serves nothing invented."""
    from vg.api import app as app_module
    from vg.api.live import LiveStore

    app_module.set_store(None)
    try:
        store = app_module.get_store()
        assert isinstance(store, LiveStore)
        assert store.people() == []
        assert store.zones() == []
        assert store.site().areas == []
    finally:
        app_module.set_store(None)


def test_no_product_module_imports_the_fixture_store():
    """Fixtures exist only under engine/tests."""
    import pathlib
    import re

    engine = pathlib.Path(__file__).resolve().parents[1]
    offenders = [
        str(path.relative_to(engine))
        for folder in ("vg", "tools")
        for path in (engine / folder).rglob("*.py")
        if re.search(r"fixture_store|import[^\n]*MockStore|MockStore\(",
                     path.read_text(encoding="utf-8", errors="ignore"))
    ]
    assert offenders == [], f"fixtures referenced from product code: {offenders}"

