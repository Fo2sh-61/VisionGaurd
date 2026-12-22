"""The developer app's Accounts section (spec 035, T010): server side.

A fake Supabase runs in a thread; the real project is never called.
"""

from __future__ import annotations

import base64
import hashlib
import importlib.util
import json
import logging
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient

from vg.developer import accounts as A

KEY = "sb_secret_TESTKEY_0123456789abcdef"
HEADERS = {"X-VG-Console": "1"}
PASS = "Typed-by-him-1"
U1 = "11111111-1111-1111-1111-111111111111"
U2 = "22222222-2222-2222-2222-222222222222"


class FakeSupabase:
    def __init__(self):
        self.users = {
            U1: {"id": U1, "email": "ana@example.com", "created_at": "2026-11-01T10:00:00Z",
                 "last_sign_in_at": "2026-11-20T10:00:00Z", "user_metadata": {"name": "Ana"},
                 "app_metadata": {"provider": "email", "keep": 1}},
            U2: {"id": U2, "email": "bo@example.com", "created_at": "2026-11-02T10:00:00Z",
                 "last_sign_in_at": None, "user_metadata": {}, "app_metadata": {}},
        }
        self.tables = {"site": [{"id": "s1", "name": "School", "secret_hash": "x",
                                 "created_at": "2026-11-01"}, {"id": "s2", "name": "Mall",
                                                               "secret_hash": "y", "created_at": "2026-11-02"}],
                       "assignment": [], "alert_recipient": [], "audit": []}
        self.calls: list[tuple[str, str]] = []
        self.fail = lambda method, path: False
        self.bearer_needed = False
        self.seen_headers: list[dict] = []

    # --- the HTTP face
    def start(self):
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):  # silence
                pass

            def _send(self, status, data):
                raw = json.dumps(data).encode() if data is not None else b""
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def _go(self, method):
                n = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(n)) if n else None
                fake.seen_headers.append(dict(self.headers))
                if self.headers.get("apikey") != KEY:
                    return self._send(401, {"message": "bad key"})
                if fake.bearer_needed and self.headers.get("Authorization") != f"Bearer {KEY}":
                    return self._send(401, {"message": "no bearer"})
                url = urlparse(self.path)
                fake.calls.append((method, url.path))
                if fake.fail(method, url.path):
                    # a careless server that echoes the key back: it must never reach the page
                    return self._send(500, {"message": f"boom, your key was {KEY}"})
                status, data = fake.route(method, url.path, parse_qs(url.query), body)
                self._send(status, data)

            def do_GET(self): self._go("GET")
            def do_POST(self): self._go("POST")
            def do_PUT(self): self._go("PUT")
            def do_DELETE(self): self._go("DELETE")

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        return f"http://127.0.0.1:{self.server.server_address[1]}"

    def stop(self):
        self.server.shutdown()
        self.server.server_close()

    # --- the behaviour
    def route(self, method, path, query, body):
        if path == "/auth/v1/admin/users" and method == "GET":
            page, per = int(query["page"][0]), int(query["per_page"][0])
            rows = list(self.users.values())
            return 200, {"users": rows[(page - 1) * per: page * per]}
        if path == "/auth/v1/admin/users" and method == "POST":
            if any(u["email"] == body["email"] for u in self.users.values()):
                return 422, {"msg": "A user with this email address has already been registered"}
            uid = f"99999999-0000-0000-0000-{len(self.users):012d}"
            self.users[uid] = {"id": uid, "app_metadata": {}, "created_at": "2026-12-22T00:00:00Z", **body}
            return 200, {k: v for k, v in self.users[uid].items() if k != "password"}
        if path.startswith("/auth/v1/admin/users/"):
            user = self.users.get(path.rsplit("/", 1)[1])
            if user is None:
                return 404, {"message": "User not found"}
            if method == "GET":
                return 200, user
            if method == "DELETE":
                del self.users[user["id"]]
                for table in ("assignment", "alert_recipient"):  # on delete cascade
                    self.tables[table] = [r for r in self.tables[table] if r["user_id"] != user["id"]]
                return 200, {}
            if "password" in body:
                user["password"] = body["password"]
                return 200, {"id": user["id"]}
            meta = {k: v for k, v in body["app_metadata"].items() if v is not None}
            user["app_metadata"] = meta  # replace, like the worst case
            return 200, user
        if path.startswith("/rest/v1/"):
            return self.rest(method, path.rsplit("/", 1)[1], query, body)
        return 404, {"message": "no route"}

    def _match(self, row, query):
        for col, vals in query.items():
            if col in ("select", "order", "on_conflict"):
                continue
            op, _, val = vals[0].partition(".")
            if op == "eq" and str(row.get(col)) != val:
                return False
            if op == "neq" and str(row.get(col)) == val:
                return False
        return True

    def rest(self, method, table, query, body):
        rows = self.tables[table]
        if method == "GET":
            out = [r for r in rows if self._match(r, query)]
            select = query.get("select", ["*"])[0]
            if select != "*":
                cols = select.split(",")
                out = [{c: r.get(c) for c in cols} for r in out]
            return 200, out
        if method == "DELETE":
            self.tables[table] = [r for r in rows if not self._match(r, query)]
            return 204, None
        if method == "POST":
            keys = (query.get("on_conflict") or [""])[0].split(",") if "on_conflict" in query else []
            if table == "site" and any(r["id"] == body["id"] for r in rows):
                return 409, {"message": "duplicate key"}
            if keys:
                for r in rows:
                    if all(r.get(k) == body.get(k) for k in keys):
                        r.update(body)
                        return 201, [r]
            rows.append(dict(body))
            return 201, [body]
        return 405, None


@pytest.fixture
def fake():
    f = FakeSupabase()
    f.url = f.start()
    yield f
    f.stop()


@pytest.fixture
def key_file(tmp_path):
    p = tmp_path / "supabase_secret.key"
    p.write_text(KEY + "\n")
    return p


@pytest.fixture
def acc(fake, key_file, tmp_path):
    return A.Accounts(key_file, tmp_path / "none.json", base_url=fake.url)


def _audit_actions(fake):
    return [(r["action"], r["subject"]) for r in fake.tables["audit"]]


# ---------------------------------------------------------------- reading

def test_lists_every_user_across_pages(fake, acc):
    for n in range(230):
        uid = f"{n:08d}-0000-0000-0000-000000000000"
        fake.users[uid] = {"id": uid, "email": f"u{n}@example.com", "created_at": "2026-10-01T00:00:00Z",
                           "user_metadata": {}, "app_metadata": {}}
    rows = acc.list_accounts()
    assert len(rows) == 232
    pages = [c for c in fake.calls if c == ("GET", "/auth/v1/admin/users")]
    assert len(pages) == 3  # 100 + 100 + 32


def test_list_shows_assignment_alerts_and_owner(fake, acc):
    fake.users[U2]["app_metadata"] = {"vg_super": True}
    fake.tables["assignment"].append({"user_id": U1, "site_id": "s1", "role": "admin"})
    fake.tables["alert_recipient"].append({"user_id": U1, "site_id": "s1"})
    by_id = {a["id"]: a for a in acc.list_accounts()}
    assert by_id[U1]["assignment"] == {"siteId": "s1", "role": "admin", "alert": True}
    assert by_id[U1]["name"] == "Ana" and by_id[U2]["assignment"] is None
    assert by_id[U2]["isSuper"] is True and by_id[U1]["isSuper"] is False


def test_sites_list_never_carries_the_hash(acc):
    assert all(set(s) == {"id", "name", "createdAt"} for s in acc.list_sites())


# ---------------------------------------------------------------- changing

def test_assign_writes_audit_first_then_changes(fake, acc):
    acc.assign(U1, "s1", "admin")
    first_write = next(c for c in fake.calls if c[0] != "GET")
    assert first_write == ("POST", "/rest/v1/audit")
    assert _audit_actions(fake) == [("assign", U1)]
    assert fake.tables["assignment"] == [{"user_id": U1, "site_id": "s1", "role": "admin"}]
    meta = fake.users[U1]["app_metadata"]
    assert meta["vg_site"] == "s1" and meta["vg_role"] == "admin" and meta["keep"] == 1


def test_change_that_fails_still_has_its_audit_row(fake, acc):
    fake.fail = lambda m, p: p == "/rest/v1/assignment" and m == "POST"
    with pytest.raises(A.AccountsError):
        acc.assign(U1, "s1", "it")
    assert _audit_actions(fake) == [("assign", U1)]
    assert fake.tables["assignment"] == [] and "vg_site" not in fake.users[U1]["app_metadata"]


def test_when_the_audit_fails_nothing_else_is_done(fake, acc):
    fake.fail = lambda m, p: p == "/rest/v1/audit"
    with pytest.raises(A.AccountsError, match="nothing was changed"):
        acc.assign(U1, "s1", "admin")
    assert fake.tables["assignment"] == [] and "vg_site" not in fake.users[U1]["app_metadata"]
    writes = [c for c in fake.calls if c[0] != "GET"]
    assert writes == [("POST", "/rest/v1/audit")]


@pytest.mark.parametrize("make", [
    lambda a: a.unassign(U1), lambda a: a.set_super(U1, True),
    lambda a: a.create_site("s9", "Nine"), lambda a: a.add("Cy", "cy@example.com", PASS, "s1", "admin"),
    lambda a: a.new_password(U1, PASS), lambda a: a.delete(U1)])
def test_every_kind_of_change_stops_when_audit_fails(fake, acc, make):
    fake.tables["assignment"].append({"user_id": U1, "site_id": "s1", "role": "it"})
    fake.fail = lambda m, p: p == "/rest/v1/audit"
    with pytest.raises(A.AccountsError, match="nothing was changed"):
        make(acc)
    assert [c for c in fake.calls if c[0] != "GET"] == [("POST", "/rest/v1/audit")]
    assert len(fake.tables["assignment"]) == 1 and len(fake.tables["site"]) == 2
    assert set(fake.users) == {U1, U2} and "password" not in fake.users[U1]


def test_one_site_per_person(fake, acc):
    acc.assign(U1, "s1", "admin")
    fake.tables["alert_recipient"].append({"user_id": U1, "site_id": "s1"})
    acc.assign(U1, "s2", "it")
    assert fake.tables["assignment"] == [{"user_id": U1, "site_id": "s2", "role": "it"}]
    assert fake.tables["alert_recipient"] == []  # the old site's tick goes with the move
    assert fake.users[U1]["app_metadata"]["vg_site"] == "s2"


def test_assign_refuses_bad_role_unknown_site_and_unknown_user(fake, acc):
    for args in [(U1, "s1", "owner"), (U1, "nope", "admin"), ("33333333-3333-3333-3333-333333333333", "s1", "it"),
                 ("not-an-id", "s1", "it")]:
        with pytest.raises(A.AccountsError):
            acc.assign(*args)
    assert fake.tables["audit"] == []


def test_unassign_clears_claims_rows_and_keeps_other_keys(fake, acc):
    acc.assign(U1, "s1", "admin")
    acc.alert(U1, "s1", True)
    acc.unassign(U1)
    meta = fake.users[U1]["app_metadata"]
    assert "vg_site" not in meta and "vg_role" not in meta and meta["keep"] == 1
    assert fake.tables["assignment"] == [] and fake.tables["alert_recipient"] == []
    assert [a for a, _ in _audit_actions(fake)] == ["assign", "alert-on", "unassign"]


def test_alert_tick_needs_assignment_and_toggles(fake, acc):
    with pytest.raises(A.AccountsError, match="assigned"):
        acc.alert(U1, "s1", True)
    acc.assign(U1, "s1", "admin")
    acc.alert(U1, "s1", True)
    acc.alert(U1, "s1", True)  # twice: still one row
    assert fake.tables["alert_recipient"] == [{"user_id": U1, "site_id": "s1"}]
    acc.alert(U1, "s1", False)
    assert fake.tables["alert_recipient"] == []


def test_super_on_and_off(fake, acc):
    acc.set_super(U2, True)
    assert fake.users[U2]["app_metadata"]["vg_super"] is True
    acc.set_super(U2, False)
    assert fake.users[U2]["app_metadata"]["vg_super"] is False
    assert [a for a, _ in _audit_actions(fake)] == ["super-on", "super-off"]


def test_create_site_link_code_and_hash_only_stored(fake, acc):
    made = acc.create_site("s3", "Clinic")
    code = made["linkCode"]
    assert code.startswith("vgs1.") and "=" not in code
    raw = code[5:]
    body = json.loads(base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4)))
    assert set(body) == {"v", "url", "key", "site", "secret"}
    assert body["v"] == 1 and body["site"] == "s3" and len(body["secret"]) >= 32
    assert body["key"] == A.DEFAULT_PUBLISHABLE
    row = next(r for r in fake.tables["site"] if r["id"] == "s3")
    assert row["secret_hash"] == hashlib.sha256(body["secret"].encode()).hexdigest()
    stored = json.dumps(fake.tables)
    assert body["secret"] not in stored and code not in stored
    assert _audit_actions(fake) == [("create-site", "s3")]


def test_create_site_refuses_duplicate_and_bad_id(fake, acc):
    with pytest.raises(A.AccountsError, match="already a site"):
        acc.create_site("s1", "Again")
    with pytest.raises(A.AccountsError):
        acc.create_site("Bad Id", "x")
    with pytest.raises(A.AccountsError):
        acc.create_site("s5", "  ")
    assert fake.tables["audit"] == []


# ---------------------------------------------------------------- add, new password, delete (045)

def test_add_makes_a_ready_account_and_assigns_it(fake, acc):
    made = acc.add(" Cy ", " CY@Example.com ", PASS, "s1", "admin")
    user = fake.users[made["id"]]
    assert user["email"] == made["email"] == "cy@example.com" and user["email_confirm"] is True
    assert user["user_metadata"] == {"name": "Cy"} and user["password"] == PASS
    assert made["warning"] is None
    assert fake.tables["assignment"] == [{"user_id": made["id"], "site_id": "s1", "role": "admin"}]
    assert _audit_actions(fake) == [("add-account", "cy@example.com"), ("assign", made["id"])]


def test_add_without_a_site_assigns_nothing(fake, acc):
    made = acc.add("Cy", "cy@example.com", PASS)
    assert fake.tables["assignment"] == [] and fake.users[made["id"]]["app_metadata"] == {}


def test_add_refuses_before_writing_anything(fake, acc):
    for args, kind in [(("", "cy@example.com", PASS), "invalid"), (("Cy", "cy", PASS), "invalid"),
                       (("Cy", "cy@example.com", "short"), "invalid"),
                       (("Cy", "cy@example.com", PASS, "nope", "admin"), "invalid"),
                       (("Cy", "cy@example.com", PASS, "s1", "owner"), "invalid"),
                       (("Ana", "ANA@example.com", PASS), "conflict")]:
        with pytest.raises(A.AccountsError) as err:
            acc.add(*args)
        assert err.value.kind == kind
    assert [c for c in fake.calls if c[0] != "GET"] == []


def test_add_when_they_signed_up_a_moment_ago(fake, acc, monkeypatch):
    monkeypatch.setattr(acc, "_users", lambda: [])
    with pytest.raises(A.AccountsError, match="already an account"):
        acc.add("Ana", "ana@example.com", PASS)


def test_add_says_so_when_only_the_site_step_fails(fake, acc):
    fake.fail = lambda m, p: p == "/rest/v1/assignment" and m == "POST"
    made = acc.add("Cy", "cy@example.com", PASS, "s1", "it")
    assert "not assigned" in made["warning"] and KEY not in made["warning"]
    assert made["id"] in fake.users


def test_the_typed_password_is_set_exactly_and_kept_nowhere(fake, acc, caplog):
    """22 Dec 2026: the owner types it; it used to be made for them."""
    caplog.set_level(logging.DEBUG)
    typed = " two words 12 "
    assert acc.new_password(U1, typed) is None
    assert fake.users[U1]["password"] == typed and fake.users[U1]["app_metadata"]["keep"] == 1
    made = acc.add("Cy", "cy@example.com", PASS)
    kept = json.dumps(fake.tables) + json.dumps(acc.list_accounts()) + json.dumps(made) + caplog.text
    assert typed not in kept and PASS not in kept
    assert _audit_actions(fake) == [("new-password", U1), ("add-account", "cy@example.com")]


@pytest.mark.parametrize("bad", ["", "seven77"])
def test_a_short_password_changes_nothing(fake, acc, bad):
    with pytest.raises(A.AccountsError, match="at least 8"):
        acc.new_password(U1, bad)
    assert [c for c in fake.calls if c[0] != "GET"] == []


def test_a_password_never_comes_back_in_an_error(fake, acc):
    real = fake.route
    fake.route = lambda m, p, q, b: ((422, {"msg": f"bad {b['password']}"}) if isinstance(b, dict)
                                     and "password" in b else real(m, p, q, b))
    for go in (lambda: acc.new_password(U1, PASS), lambda: acc.add("Cy", "cy@example.com", PASS)):
        with pytest.raises(A.AccountsError) as err:
            go()
        assert PASS not in str(err.value) and "[password]" in str(err.value)


def test_delete_removes_the_account_and_its_site(fake, acc):
    acc.assign(U1, "s1", "admin")
    acc.alert(U1, "s1", True)
    acc.delete(U1)
    assert U1 not in fake.users and U2 in fake.users
    assert fake.tables["assignment"] == [] and fake.tables["alert_recipient"] == []
    assert _audit_actions(fake)[-1] == ("delete-account", U1)
    with pytest.raises(A.AccountsError, match="does not exist"):
        acc.delete(U1)


def test_an_owner_cannot_be_deleted_by_mistake(fake, acc):
    acc.set_super(U2, True)
    with pytest.raises(A.AccountsError, match="developer access"):
        acc.delete(U2)
    acc.set_super(U2, False)
    acc.delete(U2)
    assert U2 not in fake.users


# ---------------------------------------------------------------- the key

def test_missing_key_file_says_where(tmp_path):
    acc = A.Accounts(tmp_path / "nope.key", tmp_path / "none.json", base_url="http://127.0.0.1:1")
    with pytest.raises(A.AccountsError) as err:
        acc.list_accounts()
    assert f"Supabase secret key not found at {tmp_path / 'nope.key'}" in str(err.value)
    assert err.value.kind == "no_key"


def test_malformed_key_file_is_named_without_echoing_it(tmp_path):
    p = tmp_path / "k"
    p.write_text("something-secret-but-wrong")
    acc = A.Accounts(p, tmp_path / "none.json", base_url="http://127.0.0.1:1")
    with pytest.raises(A.AccountsError) as err:
        acc.list_sites()
    assert "something-secret" not in str(err.value) and "sb_secret_" in str(err.value)


def test_new_key_style_alone_then_bearer_fallback(fake, acc):
    acc.list_sites()
    assert "Authorization" not in fake.seen_headers[0]
    fake.bearer_needed = True
    other = A.Accounts(acc._key_file, acc._config_file, base_url=fake.url)
    assert other.list_sites()
    assert fake.seen_headers[-1]["Authorization"] == f"Bearer {KEY}"


def test_secret_key_never_in_errors_or_logs(fake, acc, caplog):
    caplog.set_level(logging.DEBUG)
    fake.fail = lambda m, p: True
    with pytest.raises(A.AccountsError) as err:
        acc.list_accounts()
    assert KEY not in str(err.value) and "[key]" in str(err.value)
    assert KEY not in caplog.text


# ---------------------------------------------------------------- the routes

def _console_module():
    path = Path(__file__).resolve().parents[1] / "tools" / "dev_console.py"
    spec = importlib.util.spec_from_file_location("dev_console_accounts_under_test", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def console(acc, tmp_path):
    from vg.developer import client as C

    module = _console_module()
    app = module.create_app(C.Boxes(tmp_path / "boxes.json"), None, dist=tmp_path / "no-dist",
                            key_file=tmp_path / "missing.pem", accounts=acc)
    return TestClient(app, base_url="http://127.0.0.1:8765")


def test_routes_list_assign_unassign_and_never_show_the_key(fake, console, caplog):
    caplog.set_level(logging.DEBUG)
    seen = []
    r = console.get("/local/accounts", headers=HEADERS)
    seen.append(r.text)
    assert r.json()["state"] == "ok" and len(r.json()["accounts"]) == 2
    for path, body in [("assign", {"user_id": U1, "site_id": "s1", "role": "admin"}),
                       ("alert", {"user_id": U1, "site_id": "s1", "on": True}),
                       ("end-developer", {"user_id": U2}),
                       ("unassign", {"user_id": U1})]:
        r = console.post(f"/local/accounts/{path}", json=body, headers=HEADERS)
        assert r.status_code == 200, r.text
        seen.append(r.text)
    made = console.post("/local/sites", json={"id": "s7", "name": "Seven"}, headers=HEADERS)
    assert made.status_code == 201 and made.json()["linkCode"].startswith("vgs1.")
    sites = console.get("/local/sites", headers=HEADERS)
    assert "linkCode" not in sites.text and "secret" not in sites.text
    seen += [made.text, sites.text]
    assert all(KEY not in t for t in seen) and KEY not in caplog.text


def test_routes_answer_problems_as_payload_or_plain_detail(fake, console, tmp_path, acc):
    dup = console.post("/local/sites", json={"id": "s1", "name": "x"}, headers=HEADERS)
    assert dup.status_code == 409 and "already a site" in dup.json()["detail"]
    fake.fail = lambda m, p: p == "/rest/v1/audit"
    bad = console.post("/local/accounts/end-developer", json={"user_id": U1}, headers=HEADERS)
    assert bad.status_code == 502 and "nothing was changed" in bad.json()["detail"]
    assert KEY not in bad.text
    assert console.post("/local/accounts/frobnicate", json={}, headers=HEADERS).status_code == 404
    # no key file: still 200, with the state and a plain sentence
    acc._key_file = tmp_path / "gone.key"
    r = console.get("/local/accounts", headers=HEADERS)
    assert r.status_code == 200 and r.json()["state"] == "no_key"
    assert "not found at" in r.json()["message"] and "accounts" not in r.json()


def test_unreachable_is_payload_with_since(console, acc):
    acc._base_url = "http://127.0.0.1:9"  # nothing listens
    first = console.get("/local/accounts", headers=HEADERS)
    again = console.get("/local/accounts", headers=HEADERS)
    assert first.status_code == 200 and first.json()["state"] == "unreachable"
    assert first.json()["since"] and first.json()["since"] == again.json()["since"]


def test_routes_add_new_password_and_delete(fake, console):
    made = console.post("/local/accounts/add", headers=HEADERS, json={
        "name": "Cy", "email": "cy@example.com", "password": PASS, "site_id": "s2", "role": "it"})
    assert made.status_code == 200 and made.headers["cache-control"] == "no-store"
    uid = made.json()["id"]
    assert fake.tables["assignment"] == [{"user_id": uid, "site_id": "s2", "role": "it"}]
    again = console.post("/local/accounts/new-password", json={"user_id": uid, "password": "Another-one-1"}, headers=HEADERS)
    assert again.status_code == 200 and fake.users[uid]["password"] == "Another-one-1"
    assert "Another-one-1" not in again.text and PASS not in made.text
    assert again.headers["cache-control"] == "no-store"
    assert "password" not in console.get("/local/accounts", headers=HEADERS).text.lower()
    assert console.post("/local/accounts/delete", json={"user_id": uid}).status_code == 403
    assert console.post("/local/accounts/delete", json={"user_id": uid}, headers=HEADERS).status_code == 200
    assert uid not in fake.users


def test_the_browser_never_keeps_an_old_page(acc, tmp_path):
    """22 Dec 2026: with no Cache-Control the browser kept showing the page from before an update."""
    from vg.developer import client as C

    (tmp_path / "dev-console.html").write_text("<p>new</p>")
    app = _console_module().create_app(C.Boxes(tmp_path / "boxes.json"), None, dist=tmp_path,
                                       key_file=tmp_path / "missing.pem", accounts=acc)
    page = TestClient(app, base_url="http://127.0.0.1:8765").get("/")
    assert page.status_code == 200 and page.headers["cache-control"] == "no-cache"


def test_the_window_rebuilds_a_page_older_than_its_source(tmp_path):
    import os

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
    import dev_console_window as W

    (tmp_path / "src").mkdir()
    source, page = tmp_path / "src" / "a.tsx", tmp_path / "page.html"
    source.write_text("x")
    assert W.stale(page, tmp_path)               # not built yet
    page.write_text("x")
    os.utime(source, (1000, 1000))
    assert not W.stale(page, tmp_path)
    os.utime(source, (page.stat().st_mtime + 5,) * 2)
    assert W.stale(page, tmp_path)


def test_developer_access_can_be_taken_away_but_not_given(fake, console):
    """22 Dec 2026: the roles are Manager and Teacher, and one developer. No "Make owner"."""
    fake.users[U2]["app_metadata"] = {"vg_super": True}
    assert console.post("/local/accounts/super", json={"user_id": U1, "on": True}, headers=HEADERS).status_code == 404
    r = console.post("/local/accounts/end-developer", json={"user_id": U2, "on": True}, headers=HEADERS)
    assert r.status_code == 200 and fake.users[U2]["app_metadata"]["vg_super"] is False
    pages = Path(__file__).resolve().parents[2] / "web" / "src" / "devconsole"
    shown = "".join(p.read_text(encoding="utf-8") for p in pages.rglob("*.tsx"))
    for gone in ("Make owner", "OWNER", "'Admin'", ">Admin<", ">ADMIN<", ">IT<", "'IT'"):
        assert gone not in shown, gone


def test_routes_refuse_other_pages(console):
    assert console.get("/local/accounts").status_code == 403
    assert console.post("/local/sites", json={}).status_code == 403


def test_every_refusal_kind_is_a_state_the_page_knows():
    """2 Dec 2026: Supabase without the spec 035 tables answered 404, the engine sent
    state "refused", the page's state list lacked it, and Accounts drew a blank page with
    no reason. Every kind AccountsError can carry must be in the page's AccountsState."""
    import re
    import inspect

    src = inspect.getsource(A)
    # the kind is the second argument: AccountsError(message, "kind", 502)
    kinds = set(re.findall(r'"(\w+)",\s*\d{3}\)', src)) | {"refused"}
    doc = re.search(r"``kind``:(.*)", A.AccountsError.__doc__ or "").group(1)
    kinds |= set(re.findall(r"``(\w+)``", doc))
    types_ts = (Path(__file__).resolve().parents[2] / "web" / "src" / "devconsole" / "types.ts").read_text(encoding="utf-8")
    line = re.search(r"export type AccountsState = ([^;]+);", types_ts).group(1)
    page_states = set(re.findall(r"'(\w+)'", line))
    assert kinds <= page_states, f"page does not know: {sorted(kinds - page_states)}"
