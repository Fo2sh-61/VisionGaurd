# Tasks: Website sign-in and box list

Four parallel streams, files do not overlap. Contracts: [contracts/](contracts/).

## A. Directory service (`directory/`)
- [ ] T001 `vgdir/store.py`: tables in data-model.md, password hashing copied from the engine, first-sign-in invites, sessions (hash only), audit written first
- [ ] T002 `vgdir/app.py`: endpoints of directory-api.md, report intake (bearer secret, whitelist enforced), `/sites`, `/boxes` (owner only), ticket minting, lockout
- [ ] T003 `vgdir/watch.py` + `mail.py`: 5-minute offline rule, one down and one back message per outage, 5-minute wait after its own start; mail to files in dev, SMTP in production
- [ ] T004 `python -m vgdir` command line (`make-owner`, run), Dockerfile, README (how to run anywhere)
- [ ] T005 `directory/tests/`: store, report intake (key set == whitelist), watcher (restart grace, flapping), tickets, access (customer cannot read `/boxes`)

## B. Box side (engine)
- [ ] T006 `remote/report.py`: whitelisted report once a minute, state object (not_set/connected/cannot_reach/rejected), never blocks shutdown
- [ ] T007 `remote/ticket.py` + `POST /auth/website` + `/remote/website` GET/PUT/DELETE per box-endpoints.md; `website_link` setting; `website:` config block; System Health row
- [ ] T008 `engine/tests/test_website_*.py`: payload keys, ticket accept/refuse cases, replay, lockout, secret never returned, health stays 200

## C. Apps (web + mobile)
- [ ] T009 `/open` route: read `#/open?link=…&ticket=…`, clean the address bar first, pair, `POST /auth/website`, sign in or show the plain refusal
- [ ] T010 "Website link" card in Settings → Remote access (admin): code field, state, remove; wording in i18n; parity kept

## D. Pages and website
- [ ] T011 `directory/static/`: sign-in, my sites (Online / Offline since / Never reported, Open only when online), owner box list (as-of labels, licence ending soon highlighted); words in one file
- [ ] T012 `website/`: a "Sign in" link (EN and AR); nothing is published

## E. Review (me)
- [ ] T013 Read every changed file; full engine suite; `pytest directory`; pyflakes; both `tsc`; parity
- [ ] T014 Hand-over: what the owner runs, where the directory is hosted (open), what only eyes can confirm
