# VisionGuard directory

Website accounts, the list of sites, status reports in, "site went quiet" mail out
(spec 033). A separate program from the engine; it runs on one public server and
shares no code with `engine/vg`.

## Run it

```bash
pip install -r requirements.txt
python -m vgdir make-owner you@example.com --db data/vgdir.sqlite --public-url https://directory.example.org
python -m vgdir serve --db data/vgdir.sqlite --port 8080 --public-url https://directory.example.org
```

`make-owner` prints a first-sign-in link once (24 hours, one use). Open it, choose a
password (12 characters or more). Run it again for the same email to get a new link.

Development: add `--insecure-cookies` (plain http), `--mail-to-file mail/` (every message
becomes a `.txt` there), `--app-origin http://localhost:5173`.

## Options

| Option | Meaning |
|---|---|
| `--db FILE` | the SQLite file. The ticket key (`ticket_key.pem`) is created beside it on first run: back both up together |
| `--public-url` | this directory's public address; goes into link codes and sign-in links |
| `--app-origin` | where the console/app live (default `https://www.vision-guard.org`); used to build the Open link |
| `--mail-to-file DIR` | write mail as files instead of sending |
| `--insecure-cookies` | no `Secure` flag on the session cookie (development only) |

Mail in production: set `VGDIR_SMTP_HOST`, `VGDIR_SMTP_PORT` (587), `VGDIR_SMTP_USER`,
`VGDIR_SMTP_PASSWORD`, `VGDIR_SMTP_FROM` (STARTTLS). With none of these and no
`--mail-to-file`, alerts are logged as "NO MAIL CONFIGURED" and not delivered.

## Docker

```bash
docker build -t vgdir directory
docker run -d -p 8080:8080 -v vgdir-data:/data vgdir serve --db /data/vgdir.sqlite --host 0.0.0.0 --public-url https://directory.example.org
docker run --rm -v vgdir-data:/data vgdir make-owner you@example.com --db /data/vgdir.sqlite --public-url https://directory.example.org
```

Put it behind HTTPS (a reverse proxy or tunnel): the session cookie is `Secure`.

## Tests

`python -m pytest directory` from the repository root.
