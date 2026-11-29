"""Command line: `python -m vgdir make-owner <email>` and `python -m vgdir serve`."""

from __future__ import annotations

import argparse
import os
import sys
import time

DEFAULT_APP_ORIGIN = "https://www.vision-guard.org"


def _store(db: str):
    from vgdir.store import Store

    os.makedirs(os.path.dirname(os.path.abspath(db)), exist_ok=True)
    return Store(db, time.time)


def make_owner(args: argparse.Namespace) -> int:
    from vgdir.store import Conflict

    store = _store(args.db)
    try:
        acc = store.get_account_by_email(args.email)
        if acc is None:
            acc = store.create_account("cli", args.email, args.name or args.email.split("@")[0], "owner")
        elif acc.kind != "owner":
            print(f"{args.email} is a customer account, not an owner.", file=sys.stderr)
            return 1
        token, _ = store.issue_invite("cli", acc.id)
    except Conflict as exc:
        print(str(exc), file=sys.stderr)
        return 1
    finally:
        store.close()
    print("First sign-in link (shown once, valid 24 hours, one use):")
    print(f"{args.public_url.rstrip('/')}/sign-in.html?first={token}")
    return 0


def serve(args: argparse.Namespace) -> int:
    import logging

    import uvicorn

    from vgdir import mail
    from vgdir.app import create_app

    logging.basicConfig(level=logging.INFO)
    os.makedirs(os.path.dirname(os.path.abspath(args.db)), exist_ok=True)
    public = args.public_url or f"http://{args.host}:{args.port}"
    app = create_app(args.db, mailer=mail.choose(args.mail_to_file), public_url=public,
                     app_origin=args.app_origin, insecure_cookies=args.insecure_cookies,
                     run_watcher=True)
    uvicorn.run(app, host=args.host, port=args.port, log_level="info")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="vgdir")
    sub = p.add_subparsers(dest="cmd", required=True)

    mo = sub.add_parser("make-owner", help="create an owner and print a first-sign-in link once")
    mo.add_argument("email")
    mo.add_argument("--name")
    mo.add_argument("--db", default="vgdir.sqlite")
    mo.add_argument("--public-url", default="http://127.0.0.1:8080",
                    help="the address people reach this directory at (goes into the link)")
    mo.set_defaults(fn=make_owner)

    sv = sub.add_parser("serve", help="run the directory")
    sv.add_argument("--db", required=True)
    sv.add_argument("--port", type=int, default=8080)
    sv.add_argument("--host", default="127.0.0.1")
    sv.add_argument("--mail-to-file", metavar="DIR", help="write each message as a .txt (development)")
    sv.add_argument("--app-origin", default=DEFAULT_APP_ORIGIN)
    sv.add_argument("--public-url", help="this directory's public address (default http://host:port)")
    sv.add_argument("--insecure-cookies", action="store_true",
                    help="drop the Secure flag on the session cookie (plain-http development only)")
    sv.set_defaults(fn=serve)

    args = p.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())
