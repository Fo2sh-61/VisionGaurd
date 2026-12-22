"""Google / GitHub from the box's own sign-in page (spec 047).

The website's side is faked; nothing leaves the machine.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from vg.auth.store import UserStore
from vg.remote.box_signin import PATH, PER_DEVICE, PER_MINUTE, BoxSignin, _call, is_own, own_names
from vg.remote.report import Link
from website_support import close_box, open_box

ROOT = Path(__file__).resolve().parents[2]
ID = "0123456789abcdef" * 2
HOME = "https://www.vision-guard.org"
LINK = Link(url="https://p.example", site="s1", secret="box-secret-1", key="sb_pub", kind="vgs1")
NAMES = {"localhost", "127.0.0.1", "192.168.1.10", "100.64.0.9", "vgbox", "vgbox.local", "8.8.4.4"}


@pytest.mark.parametrize("back", [
    "http://192.168.1.10:8000/", "http://localhost:5173/", "http://127.0.0.1:8100/",
    "http://vgbox.local:8000/", "http://vgbox:8000/app/", "http://100.64.0.9:8000/", f"{HOME}/console/", f"{HOME}/app/"])
def test_its_own_addresses_are_its_own(back):
    assert is_own(back, HOME, NAMES)


@pytest.mark.parametrize("back", [
    "http://8.8.4.4/", "http://evil.example/", "http://192.168.1.66:8000/", "http://192.168.1.10.evil.example/",
    "http://192.168.1.10@evil.example/", "http://evil.example/192.168.1.10/",
    "http://192.168.1.10:8000/?next=x", "http://192.168.1.10:8000/#x", "javascript:alert(1)",
    "//evil.example/", "http://192.168.1.10:8000", "http://localhost:x/", f"{HOME}/other/",
    "https://www.vision-guard.org.evil.example/console/", "http://www.vision-guard.org/console/",
    "http://localhost\\@evil.example/", "http://localhost/\nx", "", "http://localhost/" + "a" * 200])
def test_an_address_that_is_not_this_box_is_refused(back):
    called = []
    box = BoxSignin(call=lambda *a: called.append(a) or 200, names=lambda: NAMES)
    assert box.start(LINK, ID, back, HOME) == "address"
    assert called == []


def test_this_machine_knows_its_own_names():
    assert {"localhost", "127.0.0.1"} <= own_names()


def test_the_website_is_told_the_address_and_each_refusal_has_a_reason():
    seen, status = [], [200]
    box = BoxSignin(call=lambda *a: seen.append(a) or status[0], names=lambda: NAMES)
    back = "http://192.168.1.10:8000/"
    assert box.start(LINK, ID, back, HOME) is None
    assert seen == [(LINK, ID, back)]
    for code, reason in ((401, "refused"), (404, "refused"), (429, "too_many"), (302, "refused")):
        status[0] = code
        assert box.start(LINK, ID, back, HOME) == reason
    assert box.start(None, ID, back, HOME) == "not_linked"
    old = Link(url="https://p.example", site="s1", secret="x", key="ab" * 32)
    assert box.start(old, ID, back, HOME) == "not_linked"

    def down(*_):
        raise OSError("no internet")
    assert BoxSignin(call=down, names=lambda: NAMES).start(LINK, ID, back, HOME) == "offline"


def test_a_stream_of_starts_is_not_passed_on():
    now, called = [0.0], []
    box = BoxSignin(call=lambda *a: called.append(a) or 200, names=lambda: NAMES, clock=lambda: now[0])
    one = [box.start(LINK, ID, "http://localhost/", HOME, "one") for _ in range(PER_DEVICE + 3)]
    assert one == [None] * PER_DEVICE + ["too_many"] * 3
    assert box.start(LINK, ID, "http://localhost/", HOME, "two") is None     # not everybody
    now[0], _ = 61.0, called.clear()
    answers = [box.start(LINK, ID, "http://localhost/", HOME, str(i)) for i in range(PER_MINUTE + 5)]
    assert answers.count(None) == PER_MINUTE == len(called)
    assert set(answers[PER_MINUTE:]) == {"too_many"}
    now[0] = 122.0
    assert box.start(LINK, ID, "http://localhost/", HOME) is None


def test_no_answer_from_the_network_is_offline_not_a_crash():
    dead = Link(url="http://127.0.0.1:9", site="s1", secret="x", key="k", kind="vgs1")
    assert BoxSignin(names=lambda: NAMES).start(dead, ID, "http://localhost/", HOME) == "offline"
    assert PATH.endswith("/signin_open") and callable(_call)


@pytest.fixture()
def box(tmp_path):
    users = UserStore(tmp_path / "users.db")
    ns = open_box(tmp_path, users)
    yield ns
    close_box(ns)
    users.close()


def test_the_page_is_told_whether_it_can_and_asks_without_being_signed_in(box):
    from vg.api import app as app_module
    client = TestClient(box.app, base_url="http://localhost:8000")
    box.app.state.users.create_user("a@example.com", "Ali", "admin", "a-long-enough-test-password")
    assert client.get("/setup").json()["websiteSignIn"] is False
    body = {"id": ID, "back": "http://localhost:8000/"}
    assert client.post("/auth/website/start", json=body).json() == {"reason": "not_linked"}

    app_module._website(type("R", (), {"app": box.app})())._link = LINK
    seen = []
    box.app.state.box_signin = BoxSignin(call=lambda *a: seen.append(a) or 200, names=lambda: NAMES)
    assert client.get("/setup").json()["websiteSignIn"] is True
    # An address nobody can be sent back to: the buttons are not offered there.
    assert client.get("/setup", headers={"host": "box.example.com"}).json()["websiteSignIn"] is False
    answer = client.post("/auth/website/start", json=body)
    assert answer.status_code == 200 and answer.json() == {"reason": None}
    assert seen[0][1:] == (ID, "http://localhost:8000/")
    assert LINK.secret not in answer.text and not answer.cookies
    assert client.post("/auth/website/start", json={**body, "back": "http://evil.example/"}).json() \
        == {"reason": "address"}
    for bad in ({"id": "short", "back": "http://localhost/"}, {"id": ID}, {**body, "more": 1}):
        assert client.post("/auth/website/start", json=bad).status_code == 422


def test_the_database_gives_the_address_only_to_an_assigned_person():
    sql = (ROOT / "supabase" / "migrations" / "005_box_signin.sql").read_text(encoding="utf-8")
    opened, back = sql.split("function public.signin_back", 1)
    assert "perform public.vg_check_secret(p_site, p_secret)" in opened
    assert "a.user_id = auth.uid() and a.site_id = b.site_id" in back
    assert "delete from public.box_signin" in back                     # works once
    assert "revoke all on function public.signin_back(text) from public, anon;" in back
    assert "enable row level security" in opened


def test_the_website_page_never_takes_the_return_address_from_its_own_address():
    js = (ROOT / "website" / "account" / "box.js").read_text(encoding="utf-8")
    going = re.findall(r"location\.(?:replace|assign)\((.*)\)", js)
    assert going == ["back + '#/open?box=' + id + '&token=' + token"]
    assert "const back = boxAddress(answer.data);" in js
    assert "innerHTML" not in js and "window.sessionStorage" in js


@pytest.mark.parametrize("back,ok", [
    ("http://192.168.1.10:8000/", True), ("http://vgbox.local/", True), ("http://100.64.0.9/", True),
    ("https://www.vision-guard.org/console/", True), ("http://localhost:5173/", True),
    ("https://evil.example/", False), ("http://8.8.4.4/", False), ("http://1.2/", False),
    ("http://192.168.1.10.evil.example/", False), ("https://www.vision-guard.org/x", False),
    ("http://134744072/", False)])
def test_the_database_itself_takes_only_a_box_kind_of_address(back, ok):
    """Whoever holds a box holds its secret and can ask without the engine."""
    sql = (ROOT / "supabase" / "migrations" / "005_box_signin.sql").read_text(encoding="utf-8")
    rule = "".join(re.findall(r"'([^']*)'", sql.split("p_back, '') !~ (")[1].split("or length")[0]))
    assert bool(re.search(rule, back)) is ok


@pytest.mark.parametrize("app", ["web", "mobile"])
def test_only_the_tab_that_started_it_can_finish_it(app):
    page = (ROOT / app / "src" / "pages" / "Open.tsx").read_text(encoding="utf-8")
    assert page.index("claimWebsiteSignIn(open.box)") < page.index("await signInWithWebsite(credential)")


@pytest.mark.parametrize("app", ["web", "mobile"])
def test_a_late_401_does_not_undo_a_sign_in(app):
    """The first /auth/me, sent before the sign-in, was answered after it: the
    person was signed in and shown the sign-in page until they refreshed."""
    http = (ROOT / app / "src" / "services" / "http.ts").read_text(encoding="utf-8")
    ends = http.split("function sessionRefused(")[1].split("\n}\n")[0]
    assert ends.index("if (currentToken() !== sent) return;") < ends.index("setSessionToken(null)")
    assert http.count("onUnauthorised?.()") == 1                       # every 401 goes that way
