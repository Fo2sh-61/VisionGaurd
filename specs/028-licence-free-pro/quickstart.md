# Quickstart: check the licence works

## Automated

```powershell
python -m pytest engine/tests/test_licence_keys.py engine/tests/test_licence_state.py engine/tests/test_licence_gating.py
python -m pytest engine          # count must not drop
python -m pyflakes engine/vg engine/tools engine/tests
cd web; npx tsc -b --force
```

## By hand on the dev PC

1. One-time, owner only — make the signing key (kept outside the repo, back it up):
   `python engine/tools/make_licence_key.py new-signing-key`
   It writes `%USERPROFILE%\.visionguard\licence-signing.key` and prints the public key line for
   `engine/vg/licence/keys.py`.
2. `.\dev.ps1 up -Clip -AllowSystemPython -DevSignIn admin`, then `GET /licence`: plan `free`,
   serial `VG-…`, `placesAllowed` 10, `vehicles` and `stations` `not_in_plan`. System Health:
   "Plate reading — not in the Free plan".
3. Make a key: `python engine/tools/make_licence_key.py make --serial VG-XXXX-XXXX --kind pro --until 2027-12-31`.
4. `POST /licence/activate {"key": "…"}` → `activated`; within seconds plate reading runs on the
   clip's gate camera, no restart.
5. Paste the same key again → `unchanged`. Change one letter → `damaged`.
6. Make a key for `VG-0000-0000` → `other_box` with that serial.

## On the new Jetson (when it arrives)

`GET /licence` shows a serial (device-tree path works). Make its own key; keys from the dev PC
must be refused there.
