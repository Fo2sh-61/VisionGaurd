"""Forgot password and Sign up on both apps' sign-in pages (specs 043 and 044).

There is no browser in this suite, so these read the page sources: they fail
when a button, a route, a translation or the older-engine rule goes missing.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
APPS = ("web", "mobile")


def read(app: str, name: str) -> str:
    return (ROOT / app / "src" / name).read_text(encoding="utf-8")


@pytest.mark.parametrize("app", APPS)
def test_sign_in_offers_both(app):
    page = read(app, "pages/Login.tsx")
    assert "navigate('/forgot-password'" in page and "t('forgot.link')" in page
    assert "navigate('/sign-up'" in page and "t('signup.link')" in page


@pytest.mark.parametrize("app", APPS)
def test_both_pages_have_a_public_route(app):
    routes = read(app, "app/routes.tsx")
    for path, page in (("/forgot-password", "<Forgot />"), ("/sign-up", "<SignUp />")):
        block = routes[routes.index(f'path="{path}"'):]
        assert page in block[:block.index("/>\n      ")] or page in block[:600]


@pytest.mark.parametrize("app", APPS)
def test_every_key_the_pages_use_is_in_both_languages(app):
    words = read(app, "i18n/v2/nursery.ts")
    english, arabic = words.split("export const ar", 1)
    for page in ("pages/Forgot.tsx", "pages/SignUp.tsx", "pages/Login.tsx"):
        for key in re.findall(r"'((?:forgot|signup)\.\w+)'", read(app, page)):
            assert f"'{key}':" in english, key
            assert f"'{key}':" in arabic, key


@pytest.mark.parametrize("app", APPS)
def test_an_older_engine_is_not_taken_for_a_sign_out(app):
    http = read(app, "services/http.ts")
    assert r"/^\/auth\/(login|forgot|reset)/.test(path)" in http
    assert "caught.status === 401) return t('forgot.needsUpdate')" in read(app, "pages/Forgot.tsx")


@pytest.mark.parametrize("app", APPS)
def test_a_box_with_no_email_sender_says_so(app):
    page = read(app, "pages/Forgot.tsx")
    assert "if (!answer.available)" in page and "t('forgot.noEmail')" in page


@pytest.mark.parametrize("app", APPS)
def test_sign_up_is_the_website_form_inside_the_app(app):
    page, frame = read(app, "pages/SignUp.tsx"), read(app, "components/SignUpFrame.tsx")
    assert "<SignUpFrame" in page and "signUpFormUrl(language, dark)" in frame
    assert "@/services" not in page + frame   # the box is told nothing, the password least of all
    # A page of another site must not be able to say "the account was made".
    assert "event.origin !== SITE || event.source !== frame.current?.contentWindow" in frame


@pytest.mark.parametrize("app", APPS)
def test_sign_up_says_who_links_the_site_and_has_a_way_out_without_the_form(app):
    page = read(app, "pages/SignUp.tsx")
    for key in ("signup.missing", "signup.create"):
        assert f"'{key}'" in page
    # One form and no page after it: sign-in says it worked.
    assert "navigate('/login', { state: { signedUp: true } })" in page
    assert "carried?.signedUp ? 'signup.done'" in read(app, "pages/Login.tsx")
    assert "setTimeout(onMissing" in read(app, "components/SignUpFrame.tsx")


@pytest.mark.parametrize("app", APPS)
def test_the_green_link_buttons_keep_their_own_text_colour(app):
    """A link takes the green of the button it sits on: the words vanished."""
    assert "color: 'var(--on-ac)'" in read(app, "pages/SignUp.tsx")


def test_the_phone_app_from_the_website_offers_sign_up_too():
    page = read("mobile", "pages/Reenter.tsx")
    assert "openDialog('up')" in page
    # A new account has no site yet: not the red "no site" fault.
    assert "signingUp.current" in page and "t('signup.done')" in page


SITE_ACCOUNT = ROOT / "website" / "account"


def test_the_form_page_uses_the_websites_own_account_code():
    page = (SITE_ACCOUNT / "embed.html").read_text(encoding="utf-8")
    assert 'data-vg-account-page="embed"' in page
    for name in ("config.js", "words.js", "vendor/supabase.js", "account.js", "embed.js"):
        assert f'src="{name}"' in page and (SITE_ACCOUNT / name).is_file()


def test_the_form_keeps_no_sign_in_and_tells_the_page_nothing_personal():
    account = (SITE_ACCOUNT / "account.js").read_text(encoding="utf-8")
    assert "persistSession: !embedded" in account
    embed = (SITE_ACCOUNT / "embed.js").read_text(encoding="utf-8")
    sent = re.findall(r"tell\('(\w+)'", embed)
    assert sorted(set(sent)) == ["done", "height", "ready"]
    assert ".email" not in embed and "token" not in embed


@pytest.mark.parametrize("app", APPS)
def test_forgot_password_is_three_small_steps_and_no_extra_link(app):
    """22 Dec 2026: "I already have a code" confused the owner. Email, code, new password."""
    page, words = read(app, "pages/Forgot.tsx"), read(app, "i18n/v2/nursery.ts")
    assert "haveCode" not in page + words
    assert "'email' | 'code' | 'password'" in page and "checkResetCode(email.trim(), code)" in page


def test_the_website_has_forgot_password_too():
    account = ROOT / "website" / "account"
    script = (account / "account.js").read_text(encoding="utf-8")
    english, arabic = (account / "words.js").read_text(encoding="utf-8").split("\n  ar: {", 1)
    assert "resetPasswordForEmail(email, { captchaToken })" in script
    assert "type: 'recovery'" in script and "updateUser({ password: ui.pass.value })" in script
    # Leaving at the new password step signs out; the sign-up form inside the app has no reset.
    assert "if (ui.mode === 'fresh') { setMode('in'); signOut(); }" in script
    assert "ui.link.hidden = embedded ||" in script
    assert "openDialog('forgot')" in (account / "page.js").read_text(encoding="utf-8")
    for key in ("forgotLink", "forgotTitle", "forgotSub", "sendCode", "codeTitle", "codeSub", "next",
                "sendAgain", "sentAgain", "freshTitle", "freshSub", "savePassword", "backToSignIn",
                "needCode", "err_otp_expired", "err_same_password"):
        assert f"    {key}: " in english and f"    {key}: " in arabic, key
