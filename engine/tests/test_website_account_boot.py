"""website/account/boot.js: when the full sign-in code loads.

Regression (2 Dec 2026): coming back from Google with ?code=… the home page loaded nothing,
because boot.js only loaded the sign-in code on a click or an existing session. The account
was made at Supabase, the person landed signed out, and the code sat unused in the address.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

BOOT = Path(__file__).resolve().parents[2] / "website" / "account" / "boot.js"
NODE = shutil.which("node")

# Runs boot.js with just enough of a browser around it, and reports which files it asked for.
HARNESS = r"""
const fs = require('fs');
const [file, search, hash, keys] = process.argv.slice(1);
const asked = [];
const store = {}; JSON.parse(keys).forEach(k => { store[k] = 'x'; });
global.localStorage = store;
global.location = { search, hash };
global.document = {
  currentScript: { src: 'http://site/account/boot.js' },
  addEventListener() {},
  createElement() { return {}; },
  head: { appendChild(s) { asked.push(s.src.split('/').pop()); setTimeout(() => s.onload && s.onload(), 0); } },
};
global.window = { VGAccount: { init() {} } };
eval(fs.readFileSync(file, 'utf8'));
setTimeout(() => console.log(JSON.stringify(asked)), 50);
"""

pytestmark = pytest.mark.skipif(NODE is None, reason="node is not installed")


def asked(search: str = "", hash_: str = "", keys: tuple[str, ...] = ()) -> list[str]:
    out = subprocess.run([NODE, "-e", HARNESS, str(BOOT), search, hash_, json.dumps(list(keys))],
                         capture_output=True, text=True, timeout=30, check=True)
    return json.loads(out.stdout)


def test_a_signed_out_visitor_downloads_nothing_more():
    assert asked() == []


def test_an_existing_session_loads_the_sign_in_code():
    assert asked(keys=("sb-abc-auth-token",))[-1] == "account.js"


def test_back_from_google_or_github_with_a_code_loads_it():
    assert asked(search="?code=0f3e")[-1] == "account.js"


@pytest.mark.parametrize("search,hash_", [("?error=access_denied", ""), ("", "#error=server_error")])
def test_back_with_a_refusal_loads_it_too_so_it_can_say_so(search, hash_):
    assert asked(search=search, hash_=hash_)[-1] == "account.js"


def test_other_query_words_do_not_load_it():
    assert asked(search="?lang=ar&ref=ad") == []
