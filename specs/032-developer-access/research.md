# Research: Developer access

Each entry: decision, why, what else was weighed.

## R1. Where the console lives (revised 26 Nov)

- **Decision**: A local program on the owner's PC, `engine/tools/dev_console.py`, on `127.0.0.1` only. It serves a page built by a second Vite entry into `web/dist-dev/`, which nothing copies to a box. Boxes have no developer page.
- **Why**: Mohamed: "Developer console is only set up on my developer PC; it can't be opened through the Jetson on site."
- **Rejected**: A hidden `/developer` page in the site console unlocked by a pasted key (first plan): it sat on every customer's box, and the key had to be pasted.

## R2. Signed commands instead of keys and sessions

- **Decision**: One Ed25519 key pair just for developer access, separate from the licence pair. The private half is `~/.visionguard/developer_signing_key.pem`, made by `make_developer_key.py new-signing-key`; the public half is built into the engine as `DEV_PUBLIC_KEY_HEX`. Each command carries `Authorization: Bearer vgd_<base64url(body ‖ signature)>`, where the body is version (1) · box serial (4) · Unix time (8) · nonce (16) · SHA-256 of `METHOD ␠ path?query ␠ SHA-256(request body)` (32).
- **The box accepts it only if**: the signature checks against `DEV_PUBLIC_KEY_HEX`; the serial is this box's; the time is within ±300 s of the box's clock; the nonce is not in `developer_nonce` (it is then stored, and rows older than 10 minutes are swept); the content hash matches this exact request. Any failure → 401 with a one-line reason; nothing runs.
- **Why**: Nothing to paste, nothing that expires by hand. A captured command cannot be replayed, re-aimed at another box, or have its body swapped. The token rides in `Authorization`, the one header the relay passes through.
- **Rejected**: A long-lived token stored on the PC (a password that never ends); reusing the licence key pair (one leak would break both).

## R3. Permission rule

- **Decision**: In `auth/deps.py`, `GET /developer/whoami` (serial, box time, whether a developer public key is built in) needs nothing. Every other `/developer/*` needs a valid developer signature, and a user token there is a 401. A `vgd_` token on any other path is a 401. The middleware checks it, by path, like every other permission.

## R3a. Reaching a box from the PC

- **Box list**: `~/.visionguard/boxes.json`: `[{id, name, serial, local: "http://192.168.1.12:8000"|null, relay: "https://ibcc.shares.zrok.io"|null, fingerprint|null, added_at}]`. Adding a box calls `whoami` (and `/hello` for a relay address) and stores the serial and site fingerprint it answers with. Later the fingerprint must match, or the console refuses: "this address now answers as a different site".
- **Local**: plain HTTP to `<local>/developer/...`.
- **Relay**: the console's own P-256 app key (`~/.visionguard/dev_app_key.pem`, made on first use) seals each call with `remote/channel.py::seal_request`, posts it to `<relay>/call` with header `skip_zrok_interstitial: 1`, and opens the answer with `open_response`. The gateway accepts any app key; the developer signature inside is what grants access.
- **Which one**: the local address if one is saved and answers within 2 s, else the relay. The panel shows which.

## R4. The developer log and the site's history

- **Decision**: `developer_log` table (when, action, detail, where the command came from: local or relay app ID), written before each action, read only through `GET /developer/log`. The site's audit list is never written with a developer name. A password reset writes the site entry `account.password_reset` with actor "—" (P32-FR-050).
- **Why**: The site audit lives in RAM (`MockStore._log`), and the developer log must survive restarts and reboots.

## R5. Plan, features, camera limit and IT pages

- **Decision**: One `developer_setting` row per key, JSON value: `plan` (`{plan, until}` or absent), `camera_limit`, `feature_modes` (`{feature: plan|on|off}`), `it_hidden` (list of page IDs), `tuning`, `ask`. `Licence.snapshot()` reads a provider the developer store gives it. A plan override replaces the key-derived plan and end date. `included()` and `places_allowed` honour feature modes and the camera limit. The site sees the resulting plan, never the override.
- **Feature names**: design → engine: Attendance→`attendance`, Counting→`counting`, Car plates→`vehicles`, Restricted zones→`intrusion`, Work stations→`stations`, Alerts→`alerts`, Ask→`ask`.
- **Per-camera features**: written straight to the camera rows through the existing camera update path, which already applies without a restart. A camera feature whose box mode is off is skipped by the worker. "box off" is computed on read.
- **IT pages**: the design's five switches (Cameras, Restricted zones, Work stations, Car plates, System Health) are pages IT sees today. A switch turned off hides that page from IT: `/auth/me` carries `hiddenPages`, the sidebar and routes drop it, and the server refuses IT reads of the page's own data (`/stations`, `/vehicles`, `/zones`, `/system/health`). The camera list stays readable because Home needs it; only the Cameras page and `/cameras/wall` are hidden for it.
- **Apply**: `POST /developer/apply` takes the whole section at once and applies it in one step. Nothing is written before then.

## R6. Machine readings

- **Decision**: Memory, disk and uptime from psutil. Graphics-chip use: NVML when present (dev PC); on Jetson, the first readable `/sys/devices/platform/**/gpu*/load` (per-mille). Temperature: the highest `/sys/class/thermal/thermal_zone*/temp`. Memory breakdown: the Ask server's process RSS (found by its port), the engine's own RSS with its children, system = used minus those two, free = available. Anything unreadable → `null` plus a reason.
- **Log**: the tail of the engine log file: `VG_LOG_FILE` if set, else `~/.local/state/visionguard/engine.log`, else "No log file on this machine". "Errors only" filters lines with ERROR, Traceback, failed or exception.

## R7. Files through the relay

- **Decision**: `parts.py` keeps a file under `engine/data/developer/parts/<id>` and serves or receives it in 4 MB parts (`GET /developer/files/{id}/parts/{n}`, `PUT /developer/uploads/{id}/parts/{n}`). Each part carries its SHA-256, and the whole file is checked at the end. Bundle, backup and update all use it. On the site network the same calls work and are just quicker.
- **Why**: `MAX_ENVELOPE = 8 MB` in `remote/gateway.py`; a backup with faces or an update with `web/dist` is bigger.

## R8. Restart, reboot, update, rollback, restore

- **Decision**: All five need the engine to stop, so they go to `tools/vg-helper.sh`, started with `sudo -n systemd-run --unit=vg-helper-<n> --collect <script> <action> <args>`. Systemd runs it outside the engine's process tree, so it outlives the engine stop. Restart and reboot are plain `sudo -n systemctl restart visionguard` / `systemctl reboot` from the helper, after a 2 s delay so the answer reaches the panel first.
- **Update package**: `make_developer_key.py package-update <sha>` (or the console's Version section, which calls the same code on the PC) builds `git archive <sha>` plus the built `web/dist`, writes a `manifest.json` (sha, line, made_at, requirements hash, files' SHA-256), and signs the manifest with the developer key. `web/dist-dev` is never included. The box checks the signature and every hash before anything changes, and refuses if the requirements hash differs from the installed one ("needs new packages: install over SSH").
- **Install**: the helper stops the service, copies the tracked files of the running version to `~/visionguard-releases/previous/`, lays the new files over `~/visionguard` (leaving `.venv`, `engine/data/`, `engine/.env`, `engine/engine.yaml` and `models/*.engine` untouched), starts the service and waits up to 120 s for `/healthz`. If it never comes up, it puts `previous` back and starts that. Either way it writes `engine/data/developer/helper-result.json`, which the Version section shows.
- **Rollback by hand**: the helper's `rollback` action does the same swap the other way.
- **No systemd or no passwordless sudo** (dev PC, or sudo removed): each of these actions answers 409 "Not on this machine: <reason>", and its button is disabled with that reason.

## R9. Backup, restore, clear

- **Backup**: a zip of a consistent SQLite copy (`sqlite3` backup API) of `visionguard.db`, the face gallery files, `engine/.env` (so restore keeps phones paired and the email sender) and a manifest (serial, version, made_at). Clips are left out. Built under `engine/data/developer/parts/`, downloaded in parts.
- **Restore**: check the zip and its manifest serial against this box, then hand it to the helper's `restore`, which stops the service, swaps the files in (keeping the replaced ones in `~/visionguard-releases/before-restore/`) and starts it again.
- **Clear test data**: delete event, clip and attendance rows and clip files, but never accounts, cameras, settings or any weapon alert and its clip. Return counts per kind.

## R10. Models, tuning, load, measurement, Ask

- **Models**: list the `models:` entries with their `.engine` or `.pt` file, precision (from the build settings) and size. Rebuild runs `engine/tools/build_engines.py --only <name>` as a background job, one at a time. Face (SFace, OpenCV) and Ask (llama.cpp) have no engine form and say so.
- **Tuning**: face match, person and plate thresholds, stored in `developer_setting.tuning` and pushed to the running workers; shipped values come from `engine.yaml`.
- **Load per camera**: the camera's existing `fps` (1–15), through the existing camera update path.
- **Measure camera limit**: a 10-minute job that samples the workers' own measured busy time per analysed picture at today's settings. It works out how many cameras like today's average fit before the graphics chip or processor reaches 85%, and stores `{limit, measured_at, basis}`. With no camera running it refuses: "No camera is running to measure."
- **Ask**: graphics chip or processor = the local server's GPU layers (all or 0); restarting Ask restarts its server. The Free daily allowance overrides `ask.daily_tokens`.

## R11. Site setup and email

- **Decision**: Site name, time zone and working hours are existing `site_setting` keys. Add `language` (ar|en) and `history_days`. The Gmail address and app password are written into `engine/.env` (replacing those two lines, keeping every other byte) and into `os.environ`, which the email provider reads on every send, so no restart is needed. The password is never returned. "Send a test email" sends to the Gmail address itself.

## R12. Roles table

- **Decision**: `GET /developer/roles` returns the design's 15 rows. A test checks that the Admin and IT columns agree with `requires_admin()` for one representative path per row.
