# Quickstart: checking developer access

## On the owner's PC, once

```powershell
python engine/tools/make_developer_key.py new-signing-key      # writes ~/.visionguard/developer_signing_key.pem; prints the public half
```

Put the printed public half into `DEV_PUBLIC_KEY_HEX` in
`engine/vg/developer/signing.py` and commit it (the public half is not secret).
Every box installed after that accepts this PC's commands.

## Start the console

```powershell
cd web; npm run build:dev-console; cd ..
.\launch-dev-console.ps1          # starts the local server on 127.0.0.1 and opens the page
```

## Checks

1. **Unit tests**: `python -m pytest engine -k developer`, then the whole suite (count must not drop below 3,115 passed), `npx tsc -b --force` in `web`, and pyflakes.
2. **Own engine**: `.\dev.ps1 up -Clip -AllowSystemPython`; in the console, Add box → name "This PC", local `http://127.0.0.1:8000`. Expect it in the list with its serial; opening it shows Plan & features. Machine shows memory and disk; Restart, Update, Rollback and Restore are disabled with "Not on this machine: no systemd service".
3. **Refusals** (tests, plus one by hand): a command signed by another key, one for another serial, one 6 minutes old, the same command sent twice, and one whose body was changed after signing. Each answers 401 with its own reason, and the box's developer log shows the refusal.
4. **Apply**: switch Car plates to On on a Free box, leave without applying: unchanged. Apply: the vehicle gate page opens for an Admin, and the site's Plan page still says Free.
5. **Hidden from the site**: sign in to the site console as Admin, then as IT. Walk every page and the phone app: nothing mentions developer. `/audit` holds no developer entries. `web/dist` contains no `devconsole` file.
6. **Jetson through the relay** (Mohamed's go-ahead; from outside the site network, e.g. a phone hotspot): Add box → name "IBCC", relay `https://ibcc.shares.zrok.io`. It shows serial `VG-…`. Download the support bundle in under 3 minutes (SC-001). The zip holds no `.env` and no `.db`.
7. **Update and rollback** (Jetson): Version → package and install the current commit → the version row changes. Then a commit with a deliberate start-up error → install → within 5 minutes the previous version runs again and Version says "rolled back" (SC-003).
8. **Backup round trip** (Jetson): download a backup, enrol one face, restore it: that face is gone, and accounts sign in as before (SC-006).
9. **Restart**: Restart engine → about 20 seconds later the box answers again, and the console never asked for anything.
