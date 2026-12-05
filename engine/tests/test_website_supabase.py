"""The Supabase website link: access tokens, signing keys, the report, POST /auth/website
(spec 035, contracts/supabase.md).

Tokens are real ES256 tokens made here with `cryptography`; the project is a
fake HTTP server on 127.0.0.1 in a thread. Nothing leaves the machine.
"""

from __future__ import annotations

import base64
import json
import logging
import threading
import time
import urllib.error
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
from fastapi.testclient import TestClient

from vg.auth.store import UserStore
from vg.remote import jwt_check, report, supabase_link, ticket
from website_support import PASSWORD, SECRET, close_box, keypair, make_code, open_box

NOW = 1_790_000_000.0
SITE = "s1"
PUBLISHABLE = "sb_publishable_TEST-key_0123456789"
KID = "kid-one"


def b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


class Signer:
    """One ES256 key pair, as Supabase has: signs tokens, shows its JWK."""

    def __init__(self, kid: str = KID) -> None:
        self.kid = kid
        self.private = ec.generate_private_key(ec.SECP256R1())

    @property
    def public(self):
        return self.private.public_key()

    def jwk(self) -> dict:
        n = self.public.public_numbers()
        return {"kty": "EC", "crv": "P-256", "alg": "ES256", "use": "sig", "kid": self.kid,
                "x": b64(n.x.to_bytes(32, "big")), "y": b64(n.y.to_bytes(32, "big"))}

    def token(self, url: str, header: dict | None = None, **claims) -> str:
        head = {"alg": "ES256", "typ": "JWT", "kid": self.kid, **(header or {})}
        body = {"iss": f"{url}/auth/v1", "aud": "authenticated", "sub": "u-1",
                "exp": int(time.time()) + 3600, "email": "ali@example.com",
                "user_metadata": {"name": "Ali"},
                "app_metadata": {"vg_site": SITE, "vg_role": "it", "vg_super": False}}
        body.update(claims)
        body = {k: v for k, v in body.items() if v is not ...}      # `...` drops a claim
        signing = f"{b64(json.dumps(head).encode())}.{b64(json.dumps(body).encode())}"
        r, s = decode_dss_signature(self.private.sign(signing.encode(), ec.ECDSA(hashes.SHA256())))
        return f"{signing}.{b64(r.to_bytes(32, 'big') + s.to_bytes(32, 'big'))}"


class FakeSupabase:
    """The project: serves the JWKS and takes `rpc/report`; records everything."""

    def __init__(self, signers, report_status: int = 204, report_body: bytes = b"",
                 location: str | None = None) -> None:
        self.signers = list(signers)
        self.report_status, self.report_body, self.location = report_status, report_body, location
        self.gets: list[tuple[str, dict]] = []
        self.posts: list[tuple[str, dict, bytes]] = []
        self.elsewhere: list[str] = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):                                          # noqa: N802
                outer.gets.append((self.path, dict(self.headers)))
                if self.path == "/auth/v1/.well-known/jwks.json":
                    raw = json.dumps({"keys": [s.jwk() for s in outer.signers]}).encode()
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                else:
                    raw = b"{}"
                    self.send_response(404)
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def do_POST(self):                                         # noqa: N802
                body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                if self.path.startswith("/moved"):
                    outer.elsewhere.append(self.path)
                outer.posts.append((self.path, dict(self.headers), body))
                self.send_response(outer.report_status)
                if outer.location:
                    self.send_header("Location", outer.location)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(outer.report_body)))
                self.end_headers()
                self.wfile.write(outer.report_body)

            def log_message(self, *args):
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def code(self, site: str = SITE, secret: str = SECRET, **changes) -> str:
        return vgs_code(self.url, site=site, secret=secret, **changes)

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()


def vgs_code(url: str, key: str = PUBLISHABLE, site: str = SITE, secret: str = SECRET,
             **changes) -> str:
    body = {"v": 1, "url": url, "key": key, "site": site, "secret": secret}
    body.update(changes)
    return "vgs1." + b64(json.dumps(body).encode())


URL = "https://proj.supabase.co"
GOOD = Signer()


def keys_of(*signers):
    table = {s.kid: s.public for s in signers}
    return table.get


def check(token, now=None, keys=None, url=URL):
    return jwt_check.verify(token, url=url, keys=keys or keys_of(GOOD),
                            now=time.time() if now is None else now)


# ---------------------------------------------------------------------------
# the token check
# ---------------------------------------------------------------------------

class TestVerify:
    def test_a_good_token_gives_the_claims(self):
        got = check(GOOD.token(URL))
        assert (got.email, got.name, got.site, got.role, got.is_super) == (
            "ali@example.com", "Ali", SITE, "it", False)

    def test_the_name_falls_back_to_the_start_of_the_email(self):
        assert check(GOOD.token(URL, user_metadata={})).name == "ali"

    def test_a_google_account_names_the_person_from_full_name(self):
        # 2 Dec 2026: Google / GitHub sign-in. Google may send only full_name.
        assert check(GOOD.token(URL, user_metadata={"full_name": "Ali Hassan"})).name == "Ali Hassan"

    def test_a_github_account_without_a_name_uses_its_user_name(self):
        meta = {"name": None, "full_name": "  ", "user_name": "ali-h"}
        assert check(GOOD.token(URL, user_metadata=meta)).name == "ali-h"

    def test_unknown_key_id(self):
        with pytest.raises(jwt_check.Refused, match="signing key is not known"):
            check(Signer("other-kid").token(URL))

    def test_the_same_key_id_with_another_key_is_a_bad_signature(self):
        with pytest.raises(jwt_check.Refused, match="not signed"):
            check(Signer(KID).token(URL))

    def test_a_changed_payload_breaks_the_signature(self):
        head, body, sig = GOOD.token(URL).split(".")
        forged = GOOD.token(URL, app_metadata={"vg_site": SITE, "vg_role": "admin"}).split(".")[1]
        with pytest.raises(jwt_check.Refused, match="not signed"):
            check(f"{head}.{forged}.{sig}")

    @pytest.mark.parametrize("alg", ["none", "HS256", "RS256", "es256"])
    def test_only_es256_is_accepted(self, alg):
        with pytest.raises(jwt_check.Refused, match="ES256"):
            check(GOOD.token(URL, header={"alg": alg}))

    def test_a_token_without_a_key_id(self):
        with pytest.raises(jwt_check.Refused, match="names no signing key"):
            check(GOOD.token(URL, header={"kid": ""}))

    def test_expired(self):
        with pytest.raises(jwt_check.Refused, match="expired"):
            check(GOOD.token(URL, exp=int(NOW) - 1), now=NOW)

    def test_an_hour_and_five_minutes_ahead_is_the_most_allowed(self):
        assert check(GOOD.token(URL, exp=int(NOW) + 3900), now=NOW)
        with pytest.raises(jwt_check.Refused, match="longer than 1 hour"):
            check(GOOD.token(URL, exp=int(NOW) + 3901), now=NOW)

    def test_no_expiry_at_all(self):
        with pytest.raises(jwt_check.Refused, match="no expiry"):
            check(GOOD.token(URL, exp=...))

    def test_not_valid_yet(self):
        with pytest.raises(jwt_check.Refused, match="not valid yet"):
            check(GOOD.token(URL, nbf=int(NOW) + 60, exp=int(NOW) + 600), now=NOW)
        assert check(GOOD.token(URL, nbf=int(NOW) - 60, exp=int(NOW) + 600), now=NOW)

    def test_another_project(self):
        with pytest.raises(jwt_check.Refused, match="another project"):
            check(GOOD.token("https://other.supabase.co"))

    @pytest.mark.parametrize("aud", ["anon", "service_role", ["anon"], None, 5])
    def test_wrong_audience(self, aud):
        with pytest.raises(jwt_check.Refused, match="not for signed-in"):
            check(GOOD.token(URL, aud=aud))

    def test_the_audience_may_be_a_list(self):
        assert check(GOOD.token(URL, aud=["authenticated", "other"]))

    def test_no_email(self):
        with pytest.raises(jwt_check.Refused, match="no email"):
            check(GOOD.token(URL, email=...))

    @pytest.mark.parametrize("token", ["", "x", "a.b", "a.b.c.d", "!!.??.##", "a" * 9000, None, 5])
    def test_junk_is_refused_never_an_exception(self, token):
        with pytest.raises(jwt_check.Refused):
            check(token)

    def test_a_signature_of_the_wrong_size(self):
        head, body, sig = GOOD.token(URL).split(".")
        with pytest.raises(jwt_check.Refused, match="wrong size"):
            check(f"{head}.{body}.{b64(b'short')}")

    def test_super_must_be_a_real_true(self):
        assert check(GOOD.token(URL, app_metadata={"vg_super": True})).is_super
        for odd in ("true", 1, "yes"):
            assert not check(GOOD.token(URL, app_metadata={"vg_super": odd})).is_super


class TestAuthorise:
    def claims(self, **meta):
        return check(GOOD.token(URL, app_metadata=meta))

    def test_the_role_is_the_assigned_one_for_this_site(self):
        assert jwt_check.authorise(self.claims(vg_site=SITE, vg_role="it"), SITE) == "it"
        assert jwt_check.authorise(self.claims(vg_site=SITE, vg_role="admin"), SITE) == "admin"

    def test_another_site(self):
        with pytest.raises(jwt_check.Refused) as why:
            jwt_check.authorise(self.claims(vg_site="s2", vg_role="admin"), SITE)
        assert why.value.words == jwt_check.NOT_ASSIGNED

    def test_no_claims_at_all(self):
        with pytest.raises(jwt_check.Refused) as why:
            jwt_check.authorise(self.claims(), SITE)
        assert why.value.words == "This account is not assigned to this site."

    def test_a_site_without_a_valid_role(self):
        with pytest.raises(jwt_check.Refused):
            jwt_check.authorise(self.claims(vg_site=SITE, vg_role="root"), SITE)

    @pytest.mark.parametrize("site", ["s1", "s2", "anything"])
    def test_a_super_token_is_admin_on_any_site(self, site):
        assert jwt_check.authorise(self.claims(vg_super=True), site) == "admin"


# ---------------------------------------------------------------------------
# the link code
# ---------------------------------------------------------------------------

class TestTheCode:
    def test_a_good_code(self):
        link = report.parse_code(vgs_code(URL))
        assert (link.url, link.site, link.secret, link.key, link.kind) == (
            URL, SITE, SECRET, PUBLISHABLE, "vgs1")

    def test_the_old_code_is_still_a_vgl1(self):
        link = report.parse_code(make_code("ab" * 32, url=URL))
        assert link.kind == "vgl1" and link.key == "ab" * 32

    def test_a_trailing_slash_is_dropped(self):
        assert report.parse_code(vgs_code(URL + "/")).url == URL

    def test_the_repr_never_shows_the_secret_or_the_key(self):
        text = repr(report.parse_code(vgs_code(URL)))
        assert SECRET not in text and PUBLISHABLE not in text

    def test_http_is_only_for_this_computer(self):
        assert report.parse_code(vgs_code("http://localhost:54321"))
        assert report.parse_code(vgs_code("http://127.0.0.1:9"))
        for url in ("http://proj.supabase.co", "ftp://x.org", "https://u:p@x.org",
                    "https://x.org/?a=1", "https://x.org/#f", "https://x.org/path", "x.org"):
            with pytest.raises(report.BadCode):
                report.parse_code(vgs_code(url))

    @pytest.mark.parametrize("changes", [
        {"v": 2}, {"key": ""}, {"key": "has space"}, {"key": "a\nb"}, {"key": "k" * 300},
        {"site": ""}, {"site": "s" * 65}, {"secret": ""}, {"secret": 5}])
    def test_a_code_with_a_wrong_part(self, changes):
        with pytest.raises(report.BadCode, match="not a link code"):
            report.parse_code(vgs_code(URL, **changes))

    def test_a_code_without_an_address(self):
        with pytest.raises(report.BadCode, match="not a link code"):
            report.parse_code(vgs_code(None))

    @pytest.mark.parametrize("code", ["", "vgs1.", "vgs1.!!!", "vgs2.abc", "hello",
                                      "vgs1." + b64(b"[1,2]"), "vgs1." + b64(b"nope"), None,
                                      "vgs1." + "a" * 5000])
    def test_junk(self, code):
        with pytest.raises(report.BadCode, match="not a link code"):
            report.parse_code(code)

    def test_a_changed_code_is_a_different_or_broken_one_never_a_crash(self):
        code = vgs_code(URL)
        for i in range(5, len(code), 17):
            flipped = code[:i] + ("A" if code[i] != "A" else "B") + code[i + 1:]
            try:
                link = report.parse_code(flipped)
            except report.BadCode:
                continue
            assert link.kind == "vgs1"


# ---------------------------------------------------------------------------
# the signing keys
# ---------------------------------------------------------------------------

class Settings:
    """What `JwksStore` needs of a settings store."""

    def __init__(self):
        self.rows: dict[str, str] = {}

    def get_private(self, key):
        return self.rows.get(key)

    def put_private(self, key, value):
        self.rows[key] = value

    def delete_private(self, key):
        self.rows.pop(key, None)


LINK = report.Link(URL, SITE, SECRET, PUBLISHABLE, "vgs1")


def jwks_of(*signers) -> dict:
    return {"keys": [s.jwk() for s in signers]}


class TestJwksStore:
    def test_keys_come_from_a_fetch_and_are_kept_in_settings(self):
        settings = Settings()
        store = supabase_link.JwksStore(LINK, settings, fetch=lambda u, k: jwks_of(GOOD))
        assert store.refresh() and store.kids() == [KID]
        assert json.loads(settings.rows["supabase_jwks"])["url"] == URL
        assert check(GOOD.token(URL), keys=store.key_for)

    def test_the_cache_works_with_the_network_down_after_one_fetch(self):
        settings = Settings()
        supabase_link.JwksStore(LINK, settings, fetch=lambda u, k: jwks_of(GOOD)).refresh()

        def down(url, key):
            raise urllib.error.URLError("network is down")

        later = supabase_link.JwksStore(LINK, settings, fetch=down)    # an engine restart
        assert later.kids() == [KID]
        assert check(GOOD.token(URL), keys=later.key_for)               # no fetch needed
        assert later.refresh() is False                                 # a failure is a state...
        assert "could not be fetched" in later.problem
        assert later.kids() == [KID]                                    # ...and loses nothing

    def test_a_cache_from_another_project_is_not_used(self):
        settings = Settings()
        other = report.Link("https://other.supabase.co", SITE, SECRET, PUBLISHABLE, "vgs1")
        supabase_link.JwksStore(other, settings, fetch=lambda u, k: jwks_of(GOOD)).refresh()
        assert supabase_link.JwksStore(LINK, settings, fetch=lambda u, k: {"keys": []}).kids() == []

    def test_an_unknown_key_id_fetches_once_and_finds_a_rotated_key(self):
        calls = []
        new = Signer("kid-two")

        def fetch(url, key):
            calls.append(1)
            return jwks_of(GOOD, new)

        settings = Settings()
        supabase_link.JwksStore(LINK, settings, fetch=lambda u, k: jwks_of(GOOD)).refresh()
        store = supabase_link.JwksStore(LINK, settings, fetch=fetch)
        assert store.key_for(KID) is not None and not calls            # known: no fetch
        assert store.key_for("kid-two") is not None and len(calls) == 1

    def test_made_up_key_ids_cannot_make_it_fetch_in_a_stream(self):
        calls = []
        now = [1000.0]

        def fetch(url, key):
            calls.append(1)
            return jwks_of(GOOD)

        store = supabase_link.JwksStore(LINK, Settings(), fetch=fetch, clock=lambda: now[0],
                                        min_gap_s=30)
        assert store.key_for("nope-1") is None and store.key_for("nope-2") is None
        assert len(calls) == 1
        now[0] += 31
        store.key_for("nope-3")
        assert len(calls) == 2

    def test_a_failing_fetch_never_raises_and_a_slow_one_never_holds_a_request(self):
        def broken(url, key):
            raise RuntimeError("boom")

        assert supabase_link.JwksStore(LINK, Settings(), fetch=broken).key_for("x") is None

        release = threading.Event()

        def slow(url, key):
            release.wait(30)
            return jwks_of(GOOD)

        store = supabase_link.JwksStore(LINK, Settings(), fetch=slow)
        started = time.monotonic()
        store.refresh_waiting(wait=0.2)
        assert time.monotonic() - started < 2
        release.set()

    def test_a_list_with_one_bad_key_keeps_the_good_ones(self):
        data = {"keys": [{"kty": "EC", "crv": "P-256", "kid": "bad", "x": "!", "y": "!"},
                         {"kty": "RSA", "kid": "rsa"}, GOOD.jwk()]}
        store = supabase_link.JwksStore(LINK, Settings(), fetch=lambda u, k: data)
        store.refresh()
        assert store.kids() == [KID]

    def test_an_empty_list_does_not_wipe_the_keys(self):
        answers = [jwks_of(GOOD), {"keys": []}]
        store = supabase_link.JwksStore(LINK, Settings(), fetch=lambda u, k: answers.pop(0))
        assert store.refresh() and not store.refresh()
        assert store.kids() == [KID]

    def test_the_real_fetch_sends_the_apikey_and_nothing_else_secret(self):
        project = FakeSupabase([GOOD])
        try:
            data = supabase_link.fetch_jwks(project.url, PUBLISHABLE)
        finally:
            project.close()
        assert data["keys"][0]["kid"] == KID
        path, headers = project.gets[0]
        assert path == "/auth/v1/.well-known/jwks.json"
        headers = {k.lower(): v for k, v in headers.items()}
        assert headers["apikey"] == PUBLISHABLE and "authorization" not in headers


# ---------------------------------------------------------------------------
# the report
# ---------------------------------------------------------------------------

@pytest.fixture
def project():
    p = FakeSupabase([GOOD])
    yield p
    p.close()


def reporter(project) -> report.Reporter:
    link = report.parse_code(project.code())
    return report.Reporter(link, lambda: {"v": 1, "site_name": "Jetson"}, 60.0)


class TestTheReport:
    def test_it_calls_the_report_function_with_the_key_and_the_named_parameters(self, project):
        state = reporter(project).report_once()
        assert state.state == report.CONNECTED
        path, headers, raw = project.posts[0]
        assert path == "/rest/v1/rpc/report"
        headers = {k.lower(): v for k, v in headers.items()}
        assert headers["apikey"] == PUBLISHABLE
        assert "authorization" not in headers          # the key is not a JWT
        assert json.loads(raw) == {"p_site": SITE, "p_secret": SECRET,
                                   "p_body": {"v": 1, "site_name": "Jetson"}}

    def test_200_is_accepted_as_well(self, project):
        project.report_status = 200
        assert reporter(project).report_once().state == report.CONNECTED

    def test_a_refusal_shows_the_sentence_supabase_gave(self, project):
        project.report_status = 400
        project.report_body = json.dumps({"message": "Wrong secret for this site.",
                                          "code": "P0001"}).encode()
        state = reporter(project).report_once()
        assert state.state == report.CANNOT_REACH
        assert state.reason == "Wrong secret for this site."

    @pytest.mark.parametrize("status", [401, 403])
    def test_unauthorised_means_the_code_is_no_longer_accepted(self, project, status):
        project.report_status = status
        project.report_body = b'{"message": "Invalid API key"}'
        state = reporter(project).report_once()
        assert state.state == report.REJECTED and state.reason == "Invalid API key"

    def test_a_4xx_without_a_message_falls_back_to_the_status(self, project):
        project.report_status = 404
        state = reporter(project).report_once()
        assert state.state == report.CANNOT_REACH and "404" in state.reason

    def test_a_server_error_is_cannot_reach_not_a_crash(self, project):
        project.report_status = 503
        assert reporter(project).report_once().state == report.CANNOT_REACH

    def test_nothing_listening_is_cannot_reach(self):
        link = report.parse_code(vgs_code("http://127.0.0.1:9"))
        state = report.Reporter(link, lambda: {"v": 1}, 60.0).report_once()
        assert state.state == report.CANNOT_REACH and "cannot be reached" in state.reason

    def test_a_redirect_is_not_followed(self, project):
        project.report_status = 307
        project.location = project.url + "/moved/elsewhere"
        state = reporter(project).report_once()
        assert state.state == report.CANNOT_REACH
        assert project.elsewhere == []                  # the secret never went on

    def test_a_long_message_is_cut_and_a_non_string_ignored(self, project):
        project.report_status = 400
        project.report_body = json.dumps({"message": "x " * 500}).encode()
        assert len(reporter(project).report_once().reason) <= 200
        project.report_body = json.dumps({"message": {"a": 1}}).encode()
        assert "400" in reporter(project).report_once().reason


# ---------------------------------------------------------------------------
# the endpoints
# ---------------------------------------------------------------------------

@pytest.fixture
def users(tmp_path):
    store = UserStore(tmp_path / "auth.db")
    yield store
    store.close()


def wait_for_keys(box, count=1):
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        if box.website.jwks is not None and len(box.website.jwks.kids()) >= count:
            return
        time.sleep(0.01)
    raise AssertionError("the signing keys never arrived")


@pytest.fixture
def box(tmp_path, users, project):
    b = open_box(tmp_path, users)
    users.create_user("boss@example.com", "Boss", "admin", PASSWORD)     # a local admin
    b.project = project
    b.website.save(report.parse_code(project.code()), before=lambda: None)
    wait_for_keys(b)
    yield b
    close_box(b)


def tok(project, **claims):
    return GOOD.token(project.url, **claims)


def open_with(box, token, headers=None):
    return TestClient(box.app, headers=headers or {}).post("/auth/website", json={"token": token})


def assigned(role="it", site=SITE, **extra):
    return {"app_metadata": {"vg_site": site, "vg_role": role, "vg_super": False}, **extra}


def audit_actions(box):
    return [(e.action, e.subject) for e in box.store.audit(50)]


class TestTheEndpoint:
    def test_a_good_token_signs_in_with_the_assigned_role(self, box):
        answer = open_with(box, tok(box.project, **assigned("it")))      # signed out: no session sent
        body = answer.json()
        assert answer.status_code == 200 and body["token"] and "refused" not in body
        assert body["user"]["email"] == "ali@example.com" and body["user"]["role"] == "it"
        me = TestClient(box.app).get(
            "/auth/me", headers={"Authorization": f"Bearer {body['token']}"})
        assert me.status_code == 200 and me.json()["role"] == "it"

    def test_the_answer_has_exactly_the_shape_login_gives(self, box):
        login = TestClient(box.app).post(
            "/auth/login", json={"email": "boss@example.com", "password": PASSWORD}).json()
        site = open_with(box, tok(box.project, **assigned("admin"))).json()
        assert set(site) == set(login) and set(site["user"]) == set(login["user"])

    def test_a_token_works_again_for_its_hour(self, box):
        # Unlike a spec 033 ticket (one use), an access token is NOT single-use:
        # the person's page re-sends it, and it is good until `exp`.
        token = tok(box.project, **assigned("it"))
        assert open_with(box, token).json().get("token")
        assert open_with(box, token).json().get("token")

    def test_the_role_comes_from_the_signed_claim_only(self, box):
        body = TestClient(box.app).post(
            "/auth/website", json={"token": tok(box.project, **assigned("it")), "role": "admin"})
        assert body.status_code == 422
        assert open_with(box, tok(box.project, **assigned("it"))).json()["user"]["role"] == "it"

    def test_another_sites_token(self, box):
        assert open_with(box, tok(box.project, **assigned("admin", site="s2"))).json() == {
            "refused": jwt_check.NOT_ASSIGNED}

    def test_a_token_with_no_claims(self, box):
        assert open_with(box, tok(box.project, app_metadata={})).json() == {
            "refused": "This account is not assigned to this site."}

    @pytest.mark.parametrize("what", ["wrong kid", "bad signature", "expired", "wrong issuer",
                                      "wrong audience", "garbage"])
    def test_every_bad_token_says_the_same_thing(self, box, what):
        token = {
            "wrong kid": Signer("kid-zzz").token(box.project.url, **assigned()),
            "bad signature": Signer(KID).token(box.project.url, **assigned()),
            "expired": tok(box.project, exp=int(time.time()) - 5, **assigned()),
            "wrong issuer": GOOD.token("https://other.supabase.co", **assigned()),
            "wrong audience": tok(box.project, aud="anon", **assigned()),
            "garbage": "not-a-token",
        }[what]
        assert open_with(box, token).json() == {"refused": ticket.EXPIRED}

    def test_a_new_signing_key_is_picked_up_without_a_restart(self, box):
        new = Signer("kid-rotated")
        box.project.signers.append(new)
        box.website.jwks._last_attempt = None            # the 30 s gap has not run yet in a test
        answer = open_with(box, new.token(box.project.url, **assigned("it")))
        assert answer.json().get("token")
        assert "kid-rotated" in box.website.jwks.kids()

    def test_it_needs_no_network_once_the_keys_are_there(self, box):
        box.project.close()                              # the project is gone
        assert open_with(box, tok(box.project, **assigned("it"))).json().get("token")

    def test_a_ticket_is_not_accepted_for_this_link_and_a_token_not_for_the_old_one(self, box):
        client = TestClient(box.app)
        assert client.post("/auth/website", json={"ticket": "x.y"}).json() == {
            "refused": ticket.EXPIRED}
        _, public = keypair()
        box.website.save(report.parse_code(make_code(public, site=SITE)), before=lambda: None)
        assert open_with(box, tok(box.project, **assigned())).json() == {
            "refused": ticket.EXPIRED}

    def test_not_linked_says_so(self, box):
        box.website.forget(before=lambda: None)
        assert open_with(box, tok(box.project, **assigned())).json() == {
            "refused": ticket.NOT_LINKED}

    def test_sending_neither_or_both_is_a_422(self, box):
        client = TestClient(box.app)
        assert client.post("/auth/website", json={}).status_code == 422
        assert client.post("/auth/website", json={"ticket": "a", "token": "b"}).status_code == 422


class TestTheLocalAccount:
    def test_a_new_person_gets_an_account_from_the_claims(self, box, users):
        open_with(box, tok(box.project, **assigned("it", user_metadata={"name": "Ali Hassan"})))
        made = next(u for u in users.users() if u.email == "ali@example.com")
        assert (made.name, made.role) == ("Ali Hassan", "it")
        assert ("account.created.website", "ali@example.com") in audit_actions(box)
        assert users.authenticate("ali@example.com", "") is None   # no password works

    def test_the_account_follows_a_changed_assignment(self, box, users):
        open_with(box, tok(box.project, **assigned("it")))
        answer = open_with(box, tok(box.project, **assigned("admin")))
        assert answer.json()["user"]["role"] == "admin"
        assert next(u for u in users.users() if u.email == "ali@example.com").role == "admin"
        assert ("account.role.website", "ali@example.com") in audit_actions(box)
        assert sum(1 for u in users.users() if u.email == "ali@example.com") == 1

    def test_a_local_only_account_is_left_alone_when_the_roles_differ(self, box, users):
        # boss@ is an admin somebody made on this site: a token for it as "it" is refused
        # and the account is not touched.
        answer = open_with(box, tok(box.project, email="boss@example.com", **assigned("it")))
        assert answer.json() == {
            "refused": "This email already has a local account on this site. Ask the owner."}
        boss = next(u for u in users.users() if u.email == "boss@example.com")
        assert boss.role == "admin"
        assert users.authenticate("boss@example.com", PASSWORD) is not None   # password intact

    def test_a_local_only_account_signs_in_when_the_roles_already_match(self, box, users):
        answer = open_with(box, tok(box.project, email="Boss@Example.com", **assigned("admin")))
        assert answer.json()["user"]["email"] == "boss@example.com"
        assert users.authenticate("boss@example.com", PASSWORD) is not None

    def test_a_switched_off_account_stays_off(self, box, users):
        open_with(box, tok(box.project, **assigned("it")))
        users.set_disabled(next(u.id for u in users.users() if u.email == "ali@example.com"), True)
        assert open_with(box, tok(box.project, **assigned("it"))).json() == {
            "refused": ticket.DISABLED}

    def test_success_and_refusal_are_audited(self, box):
        open_with(box, tok(box.project, **assigned("it")))
        open_with(box, tok(box.project, email="zed@example.com", app_metadata={}))
        open_with(box, "junk")
        actions = audit_actions(box)
        assert ("signin.website", "ali@example.com") in actions
        assert ("signin.website.refused", "zed@example.com") in actions
        assert ("signin.website.refused", "ticket") in actions

    def test_the_lockout_counters_are_the_same_ones(self, box, users):
        for _ in range(5):
            open_with(box, tok(box.project, email="zed@example.com", app_metadata={}))
        assert users.locked_until("zed@example.com") is not None
        assert open_with(box, tok(box.project, email="zed@example.com", **assigned())).json() == {
            "refused": ticket.LOCKED}


class TestTheOwner:
    SUPER = {"app_metadata": {"vg_super": True}, "email": "owner@example.com",
             "user_metadata": {"name": "Mohamed"}}

    def test_a_super_token_is_admin_on_any_site(self, box):
        answer = open_with(box, tok(box.project, **self.SUPER))
        body = answer.json()
        assert body["user"]["role"] == "admin"
        auth = {"Authorization": f"Bearer {body['token']}"}
        client = TestClient(box.app, headers=auth)
        assert client.get("/auth/me").json()["role"] == "admin"
        assert client.get("/cameras").status_code != 401             # a real admin session

    def test_a_super_token_for_a_site_it_is_not_assigned_to_works_too(self, box):
        token = tok(box.project, app_metadata={"vg_super": True, "vg_site": "s9", "vg_role": "it"})
        assert open_with(box, token).json()["user"]["role"] == "admin"

    def test_the_site_keeps_no_record_of_the_visit(self, box, users, caplog):
        before = list(box.store.audit(100))
        with caplog.at_level(logging.DEBUG):
            body = open_with(box, tok(box.project, **self.SUPER)).json()
            client = TestClient(box.app, headers={"Authorization": f"Bearer {body['token']}"})
            client.get("/auth/me")
        assert [(e.action, e.subject) for e in box.store.audit(100)] == [
            (e.action, e.subject) for e in before]
        assert not any("owner@example.com" in r.getMessage() for r in caplog.records)
        assert users.count() == 1                                      # only boss@

    def test_the_owner_is_not_in_the_users_list(self, box, users):
        body = open_with(box, tok(box.project, **self.SUPER)).json()
        client = TestClient(box.app, headers={"Authorization": f"Bearer {body['token']}"})
        emails = [u["email"] for u in client.get("/users").json()]
        assert emails == ["boss@example.com"]
        assert all("owner" not in u.email for u in users.users())

    def test_signing_out_ends_the_owners_session(self, box):
        body = open_with(box, tok(box.project, **self.SUPER)).json()
        client = TestClient(box.app, headers={"Authorization": f"Bearer {body['token']}"})
        assert client.get("/auth/me").status_code == 200
        client.post("/auth/logout")
        assert TestClient(box.app, headers={"Authorization": f"Bearer {body['token']}"}
                          ).get("/auth/me").status_code == 401

    def test_the_session_does_not_outlive_the_token(self, box):
        from vg.auth import hidden

        sessions = hidden.HiddenSessions(clock=lambda: 1000.0)
        token, _ = sessions.start_session(hidden.owner(), 60)
        assert sessions.user_for_token(token) is not None
        now = [1000.0]
        later = hidden.HiddenSessions(clock=lambda: now[0])
        token, _ = later.start_session(hidden.owner(), 60)
        assert later.user_for_token(token) is not None
        now[0] = 1061.0
        assert later.user_for_token(token) is None

    def test_no_other_person_is_made_owner_by_claiming_it(self, box):
        meta = {"app_metadata": {"vg_super": "true"}}                   # not a real true
        assert open_with(box, tok(box.project, **meta)).json() == {
            "refused": jwt_check.NOT_ASSIGNED}


class TestWhoMayChangeTheLink:
    def put(self, client, code):
        return client.put("/remote/website", json={"code": code})

    def test_admin_can_save_either_kind_and_get_never_shows_a_secret(self, box, authed, project):
        client = authed(box.app, "admin")
        answer = self.put(client, project.code())
        assert answer.status_code == 200 and answer.json()["state"] == "connected"
        shown = client.get("/remote/website").text
        assert SECRET not in shown and PUBLISHABLE not in shown
        _, public = keypair()
        old = self.put(client, make_code(public, url=project.url))
        assert old.status_code == 200
        assert report.parse_code(make_code(public, url=project.url)).kind == "vgl1"

    def test_a_bad_code_is_a_400(self, box, authed):
        assert self.put(authed(box.app, "admin"), "vgs1.nonsense").status_code == 400

    def test_the_reason_from_supabase_reaches_the_status(self, box, authed, project):
        project.report_status = 400
        project.report_body = b'{"message": "That site id is not known."}'
        answer = self.put(authed(box.app, "admin"), project.code())
        assert answer.json()["state"] == "cannot_reach"
        assert answer.json()["reason"] == "That site id is not known."

    def test_the_it_role_cannot_change_it(self, box, authed, project):
        client = authed(box.app, "it")
        assert self.put(client, project.code()).status_code == 403
        assert client.delete("/remote/website").status_code == 403

    def test_signed_out_cannot(self, box, project):
        client = TestClient(box.app)
        assert self.put(client, project.code()).status_code == 401
        assert client.get("/remote/website").status_code == 401
        assert client.delete("/remote/website").status_code == 401

    def test_forget_stops_everything_and_clears_the_cached_keys(self, box, authed):
        assert authed(box.app, "admin").delete("/remote/website").json()["state"] == "not_set"
        assert box.settings.get_private("website_link") is None
        assert box.settings.get_private("supabase_jwks") is None
        assert box.website.jwks is None

    def test_the_link_and_its_keys_survive_a_restart(self, box):
        again = report.WebsiteLink(box.settings, lambda: {"v": 1}, 60.0, jwks_fetch=lambda u, k: {})
        assert again.link().kind == "vgs1" and again.jwks.kids() == [KID]

    def test_the_secret_and_the_key_are_never_logged(self, box, authed, project, caplog):
        project.report_status = 400
        project.report_body = b'{"message": "no"}'
        with caplog.at_level(logging.DEBUG):
            authed(box.app, "admin").put("/remote/website", json={"code": project.code()})
            open_with(box, "junk")
            open_with(box, tok(box.project, **assigned()))
            box.website.state()
        text = "\n".join(r.getMessage() + str(r.args) for r in caplog.records)
        assert SECRET not in text and PUBLISHABLE not in text
