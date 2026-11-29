# Quickstart: prove it works

Everything below runs on the dev PC. No rented server is needed until the last step.

## 1. Run the directory

```powershell
cd directory
python -m vgdir --db .\dev.sqlite --mail-to-file .\mail-out   # mails are written to files, none sent
```

Create the owner once: `python -m vgdir make-owner you@example.com`. Open the printed
address, sign in, create a site "Gate house" and copy its **link code**.

## 2. Link a box and see it in the list

```powershell
.\dev.ps1 up -Clip -AllowSystemPython
```

In the console: Settings → Remote access → Website link → paste the code. System Health shows
**Connected, last report HH:MM**. Within one minute the owner's box list shows the site Online
with its version, licence and cameras down.
**Expected**: the row matches System Health on the box. A report captured from the wire has
exactly the keys in [contracts/report.md](contracts/report.md) and nothing else (SC-005).

## 3. Offline alert

Stop the engine (`.\dev.ps1 down`). After 5 minutes the list says **Offline since HH:MM**,
the values show "as of HH:MM", and one file appears in `mail-out` for the owner and one for
each person marked for alerts. Start the engine: one "back online" file. No second "down".
**Also**: restart the *directory* while the box is running. For 5 minutes it must send nothing.

## 4. Customer sign-in and Open

Owner creates a customer account and gives it access to "Gate house". On the box, make an
account with the same email (as an administrator does today). Open the first-sign-in link,
set a password, sign in at the directory: the site shows **Online** with an Open button.
**Expected**: Open lands in the console, signed in as that box account with that account's
role, no password typed.
Then check the refusals: a customer whose email has no box account; a disabled box account;
the same ticket used twice; a ticket after 60 seconds; a ticket for another site.

## 5. No internet

Disconnect the box from the internet (leave the site network): console, cameras, recording
and on-site sign-in all keep working (SC-006). The directory shows it Offline after 5 minutes.
The directory switched off: the same, and the box's System Health says it cannot reach the
website since HH:MM.

## 6. Checks before calling it done

```powershell
python -m pytest engine
python -m pytest directory
python -m pyflakes engine/vg engine/tools engine/tests directory
cd web; npx.cmd tsc -b --force
cd ..\mobile; npx.cmd tsc -b --force
```

Counts must not drop from the baseline in [context.md](context.md). By eye (ask Mohamed):
the Open flow on a real phone through the real relay, and the three pages.
