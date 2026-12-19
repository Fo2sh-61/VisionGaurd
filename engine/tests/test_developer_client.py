"""The PC side: box list, reaching a box straight or through the relay, and
the console's local server (spec 032, research R3a; P32-FR-001…005, -008).

Nothing here touches the network: the transport routes each URL into an
in-process app - the box's real API, or the real relay listener in front of it.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient

from vg import config as vgconfig
from vg.api.app import create_app
from vg.developer import client as C
from vg.remote import channel as ch
from vg.remote import gateway

LOCAL = "http://192.168.1.12:8000"
RELAY = "https://ibcc.shares.zrok.io"


@pytest.fixture
def box(user_store, dev_client, tmp_path):
    """The box's API with developer access, and the relay listener in front of it."""
    api = create_app()
    api.state.users = user_store
    signed = dev_client(api)                 # store, licence stub, throwaway key
    site = ch.SiteKey.load_or_create(tmp_path / "site_key.pem")
    relay = gateway.create_app(api, ch.Channel(site),
                               vgconfig.RemoteConfig(enabled=True, app_origin="https://a.example"))
    return {"api": TestClient(api), "relay": TestClient(relay), "key": signed.key,
            "site": site, "store": api.state.developer}


def transport_for(routes: dict[str, TestClient], down: set[str] = frozenset()):
    def transport(method, url, headers, body, timeout):
        parts = urlsplit(url)
        base = f"{parts.scheme}://{parts.netloc}"
        if base in down or base not in routes:
            raise OSError(f"{base} does not answer")
        path = parts.path + (f"?{parts.query}" if parts.query else "")
        r = routes[base].request(method, path, headers=headers, content=body)
        return r.status_code, dict(r.headers), r.content
    return transport


def reach(box, down=frozenset()):
    return C.Reach(box["key"], ec.generate_private_key(ec.SECP256R1()),
                   transport_for({LOCAL: box["api"], RELAY: box["relay"]}, set(down)))


def test_add_a_box_by_its_relay_address_reads_its_serial(box, tmp_path):
    boxes = C.Boxes(tmp_path / "boxes.json")
    added = boxes.add("IBCC", None, RELAY, reach(box))
    assert added.serial == "VG-0000-0001"
    assert added.fingerprint == box["site"].fingerprint
    assert [b.name for b in C.Boxes(tmp_path / "boxes.json").all()] == ["IBCC"]


def test_a_command_goes_straight_when_the_local_address_answers(box, tmp_path):
    boxes = C.Boxes(tmp_path / "boxes.json")
    r = reach(box)
    added = boxes.add("IBCC", LOCAL, RELAY, r)
    answer = r.call(added, "GET", "/developer/roles")
    assert answer.status == 200 and answer.via == "local"
    assert not any(e["action"] == "refused" for e in box["store"].recent(10))


def test_off_site_the_same_command_goes_through_the_relay(box, tmp_path):
    boxes = C.Boxes(tmp_path / "boxes.json")
    added = boxes.add("IBCC", LOCAL, RELAY, reach(box))
    answer = reach(box, down={LOCAL}).call(added, "GET", "/developer/log?limit=5")
    assert answer.status == 200 and answer.via == "relay"


def test_through_the_relay_the_box_logs_the_console_app(box, tmp_path):
    boxes = C.Boxes(tmp_path / "boxes.json")
    r = reach(box, down={LOCAL})
    added = boxes.add("IBCC", None, RELAY, r)
    r.call(added, "POST", "/developer/roles", b"{}", "application/json")   # 405, but signed
    entries = box["store"].recent(5)
    assert not any(e["action"] == "refused" for e in entries)


def test_a_relay_address_that_now_answers_as_another_site_is_refused(box, tmp_path):
    boxes = C.Boxes(tmp_path / "boxes.json")
    added = boxes.add("IBCC", None, RELAY, reach(box))
    added.fingerprint = "someone-else"
    with pytest.raises(C.NotThisBox):
        reach(box).call(added, "GET", "/developer/roles")


def test_nothing_answering_says_why(box, tmp_path):
    boxes = C.Boxes(tmp_path / "boxes.json")
    with pytest.raises(C.Unreachable, match="does not answer"):
        boxes.add("Nowhere", "http://10.9.9.9:8000", None, reach(box))


def test_no_key_file_refuses_before_anything_is_sent(box, tmp_path):
    boxes = C.Boxes(tmp_path / "boxes.json")
    added = boxes.add("IBCC", LOCAL, None, reach(box))
    keyless = C.Reach(None, ec.generate_private_key(ec.SECP256R1()),
                      transport_for({LOCAL: box["api"]}))
    with pytest.raises(C.Unreachable, match="no developer key file"):
        keyless.call(added, "GET", "/developer/roles")


def test_editing_an_address_to_another_box_is_refused(box, tmp_path, user_store, dev_client):
    boxes = C.Boxes(tmp_path / "boxes.json")
    added = boxes.add("IBCC", LOCAL, None, reach(box))

    class Other:
        serial = "VG-0000-0002"
        serial_problem = None

    other = create_app()
    other.state.licence = Other()
    r = C.Reach(box["key"], None, transport_for({LOCAL: box["api"],
                                                 "http://10.0.0.2:8000": TestClient(other)}))
    with pytest.raises(C.NotThisBox, match="VG-0000-0002"):
        boxes.update(added.id, r, local="10.0.0.2:8000")


def test_the_same_box_cannot_be_added_twice(box, tmp_path):
    boxes = C.Boxes(tmp_path / "boxes.json")
    boxes.add("IBCC", LOCAL, None, reach(box))
    with pytest.raises(ValueError, match="already in the list"):
        boxes.add("IBCC again", None, RELAY, reach(box))


# ------------------------------------------------------ the console's server

def _console_module():
    path = Path(__file__).resolve().parents[1] / "tools" / "dev_console.py"
    spec = importlib.util.spec_from_file_location("dev_console_under_test", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def console(box, tmp_path):
    module = _console_module()
    app = module.create_app(C.Boxes(tmp_path / "boxes.json"), reach(box),
                            dist=tmp_path / "no-dist", key_file=tmp_path / "missing.pem")
    return TestClient(app, base_url="http://127.0.0.1:8765")


HEADERS = {"X-VG-Console": "1"}


def test_the_console_adds_a_box_and_forwards_a_command(console):
    r = console.post("/local/boxes", json={"name": "IBCC", "relay": RELAY}, headers=HEADERS)
    assert r.status_code == 201, r.text
    box_id = r.json()["id"]
    r = console.get(f"/local/boxes/{box_id}/developer/roles", headers=HEADERS)
    assert r.status_code == 200 and len(r.json()) == 15
    assert r.headers["x-vg-via"] == "relay"


def test_the_console_refuses_a_page_from_anywhere_else(console):
    assert console.get("/local/boxes").status_code == 403            # no console header
    evil = TestClient(console.app, base_url="http://evil.example:8765")
    assert evil.get("/local/boxes", headers=HEADERS).status_code == 403


def test_an_unbuilt_page_says_how_to_build_it(console):
    r = console.get("/")
    assert r.status_code == 503 and "build:dev-console" in r.text


def test_the_console_says_when_the_key_file_is_missing(console):
    body = console.get("/local/key", headers=HEADERS).json()
    assert body["present"] is False and body["path"].endswith("missing.pem")


def test_requests_name_the_developer_app_not_python(monkeypatch):
    # Cloudflare (the relay since 6 Dec 2026) answers 403 to "Python-urllib".
    seen = {}

    class Answer:
        status = 200
        headers = {}

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def read(self):
            return b""

    def fake_urlopen(request, timeout):
        seen["ua"] = request.get_header("User-agent")
        return Answer()

    monkeypatch.setattr(C.urllib.request, "urlopen", fake_urlopen)
    C.urllib_transport("POST", "https://box.example/call", {}, b"x", 5.0)
    assert seen["ua"] == C.USER_AGENT
    assert "python" not in seen["ua"].lower()
