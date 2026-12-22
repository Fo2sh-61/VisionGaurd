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
def test_sign_up_makes_nothing_here_and_says_who_links_the_site(app):
    page = read(app, "pages/SignUp.tsx")
    assert "accountUrl(language)" in page and "consoleUrl(language)" in page
    assert "t('signup.step2')" in page
    assert "@/services" not in page          # it calls the box for nothing


def test_the_sign_up_button_keeps_its_own_text_colour():
    """`a:hover` turns a link the same green as this button: the words vanished."""
    assert "color: 'var(--on-ac)'" in read("web", "pages/SignUp.tsx")
