# Quickstart: check the licence screens

## Automated
```powershell
python -m pytest engine/tests/test_delivery_history.py
python -m pytest engine            # count must not drop
python -m pyflakes engine/vg engine/tools engine/tests
python tools/check_parity.py
cd web; npx.cmd tsc -b --force
```

## By eye (clip, never -Mock)
1. `.\dev.ps1 up -Clip -AllowSystemPython -DevSignIn admin` — Free: chip "Free", Car plates and Work stations under a folded "Pro features", no banner.
2. Open Car plates: locked page, "Enter activation code", "Request a key" (email pre-filled with serial).
3. Make a key (`python engine/tools/make_licence_key.py make --serial <serial> --kind pro --until <~20 days ahead>`), paste it: dialog says Pro until that date; chip turns gold; Car plates in the menu; banner "ends in N days".
4. Paste it again → "already active"; change one letter → "this key is damaged"; a key for `VG-0000-0001` → names that serial.
5. Settings › What was sent: latest 5 of N; full page filters and "Show 20 more · N left" match counts; delete one → Undo restores it.
6. `-DevSignIn it`: no chip button, no Pro group, no Plan page (sent home), no delete controls.
7. Arabic: serial and dates stay left to right.
