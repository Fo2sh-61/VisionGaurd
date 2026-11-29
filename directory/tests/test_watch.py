from __future__ import annotations

from vgdir.watch import GRACE_S, SILENT_S, site_state


def setup_site(world):
    world.make_account("owner@x.org", "owner")
    cust = world.make_account("cust@x.org")
    quiet = world.make_account("quiet@x.org")
    site_id, secret = world.make_site()
    world.store.grant("t", cust.id, site_id, True)
    world.store.grant("t", quiet.id, site_id, False)
    return site_id, secret


def test_never_reported_is_not_offline_and_sends_nothing(world):
    site_id, _ = setup_site(world)
    world.clock.advance(3600)
    assert site_state(world.store, site_id, world.clock()).state == "never"
    assert world.d.watcher.tick() == 0 and world.mail.sent == []


def test_offline_after_five_minutes_and_one_down_mail(world):
    site_id, secret = setup_site(world)
    world.clock.advance(GRACE_S)
    world.report(secret)
    last_heard = world.clock.t
    world.clock.advance(SILENT_S - 1)
    assert site_state(world.store, site_id, world.clock()).state == "online"
    assert world.d.watcher.tick() == 0
    world.clock.advance(2)
    st = site_state(world.store, site_id, world.clock())
    assert st.state == "offline" and st.as_of == last_heard and st.since == last_heard
    assert world.d.watcher.tick() == 1
    assert sorted(world.mail.to("is offline")) == ["cust@x.org", "owner@x.org"]  # not quiet@
    for _ in range(5):
        world.clock.advance(30)
        assert world.d.watcher.tick() == 0
    assert len(world.mail.to("is offline")) == 2


def test_restart_grace_sends_nothing(world):
    setup_site(world)
    _, secret = world.make_site("Second", "B")
    world.report(secret)
    world.d.watcher.started_at = world.clock.t + 10 * 60   # the directory has only just restarted
    world.clock.advance(10 * 60 + 10)                       # the box looks silent for 10 minutes
    assert world.d.watcher.tick() == 0
    assert world.mail.sent == []
    world.clock.advance(GRACE_S)                            # grace over and still silent: it counts
    assert world.d.watcher.tick() == 1


def test_back_mail_once_when_a_report_arrives(world):
    site_id, secret = setup_site(world)
    world.clock.advance(GRACE_S)
    world.report(secret)
    world.clock.advance(SILENT_S + 60)
    world.d.watcher.tick()
    world.clock.advance(120)
    world.report(secret)
    assert sorted(world.mail.to("back online")) == ["cust@x.org", "owner@x.org"]
    world.report(secret)
    world.report(secret)
    assert len(world.mail.to("back online")) == 2
    assert site_state(world.store, site_id, world.clock()).state == "online"


def test_flapping_gives_one_down_and_one_back_per_outage(world):
    site_id, secret = setup_site(world)
    world.clock.advance(GRACE_S)
    world.report(secret)
    world.clock.advance(SILENT_S + 30)
    for _ in range(4):
        world.d.watcher.tick()
        world.clock.advance(30)
    world.report(secret)
    world.report(secret)
    assert len(world.mail.to("is offline")) == 2 and len(world.mail.to("back online")) == 2
    world.clock.advance(SILENT_S + 30)                      # a second outage is a new pair
    world.d.watcher.tick()
    world.d.watcher.tick()
    world.report(secret)
    assert len(world.mail.to("is offline")) == 4 and len(world.mail.to("back online")) == 4
    assert len(world.store.outage_rows(site_id)) == 2


def test_a_silent_blip_inside_five_minutes_sends_nothing(world):
    _, secret = setup_site(world)
    world.clock.advance(GRACE_S)
    for _ in range(10):
        world.report(secret)
        world.clock.advance(SILENT_S - 10)
        world.d.watcher.tick()
    assert world.mail.sent == []


def test_offline_row_keeps_last_known_values_with_as_of(world):
    site_id, secret = setup_site(world)
    owner = world.signed_in("owner@x.org")
    world.report(secret)
    heard = world.clock.t
    world.clock.advance(SILENT_S + 60)
    row = owner.get("/boxes").json()[0]
    assert row["state"] == "offline"
    assert row["version"] == "0.1.0+a0e4526" and row["cameras"]["configured"] == 12
    assert row["as_of"] == row["since"] and row["as_of"]["utc"].endswith("Z")
    assert row["licence"]["plan"] == "pro" and row["licence"]["days_left"] > 0
    assert world.store.get_report(site_id)["received_at"] == heard
    sites = owner.get("/sites").json()[0]
    assert sites["state"] == "offline" and sites["can_open"] is False


def test_never_row_has_nulls_not_zeros(world):
    setup_site(world)
    row = world.signed_in("owner@x.org").get("/boxes").json()[0]
    assert row["state"] == "never" and row["since"] is None and row["as_of"] is None
    assert row["version"] is None and row["licence"] is None and row["cameras"] is None


def test_mail_failure_is_not_retried_into_duplicates(world):
    _, secret = setup_site(world)
    world.clock.advance(GRACE_S)
    world.report(secret)

    def broken(*a):
        raise OSError("smtp down")

    world.mail.send = broken
    world.clock.advance(SILENT_S + 30)
    assert world.d.watcher.tick() == 1
    assert world.d.watcher.tick() == 0
