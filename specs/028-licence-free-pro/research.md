# Research: Free and Pro licence

## 1. Key format

- **Decision**: binary payload `version(1) kind(1) serial(4) until(2: days since 2020-01-01)` = 8
  bytes, plus a 64-byte Ed25519 signature over it; base32 without padding, prefixed `VGK1-`,
  shown in groups of 4. About 120 characters. Reading ignores case, spaces, dashes and line breaks.
- **Rationale**: owner chose a long pasted key that cannot be forged (16 Nov). Ed25519 has the
  shortest standard signature; base32 survives WhatsApp/email case changes and look-alike letters.
- **Alternatives**: the design's 16-character code (needs a secret on the box — rejected by owner);
  JSON payload (≈200 characters); base64 (shorter but case-sensitive).

## 2. Serial

- **Decision**: raw id = Jetson `/proc/device-tree/serial-number` (fallback
  `/sys/firmware/devicetree/base/serial-number`, strip NUL), Windows `MachineGuid` from
  `HKLM\SOFTWARE\Microsoft\Cryptography` (`KEY_WOW64_64KEY`). Serial = first 4 bytes of
  SHA-256(raw) as `VG-XXXX-XXXX`. Anything else: `(None, reason)`; never `/etc/machine-id` or MAC.
- **Rationale**: owner chose hardware (16 Nov). Hashing hides the raw board id and gives a short
  readable form. 32 bits is enough to bind a key to a box; the signature, not the serial, is the
  security.
- **Unverified**: the new Jetson board exposes the device-tree path (true for Orin today). Checked
  on the board when it arrives.

## 3. Crypto library

- **Decision**: `cryptography` (`hazmat.primitives.asymmetric.ed25519`), added to
  `engine/requirements.txt`. Box only verifies; the tool signs.
- **Rationale**: already installed (50.0.1, via google-auth/pywebpush); aarch64 wheels exist.
- **Alternatives**: PyNaCl (not installed); hand-written Ed25519 (never).

## 4. Where the gate goes

- **Decision**: one extra condition in `LiveStore._apply_features` plus `reconcile_all()`; pause by
  `FeatureWorker.unwatch()`.
- **Rationale**: it is already the only mapping from camera features to workers; `unwatch` is
  idempotent, non-blocking, and leaves stores and history alone.
- **Alternatives**: filter the roster in `app.py` at boot — rejected: a worker with no cameras is
  never built, so a later Pro key could not start it.

## 5. Periodic check

- **Decision**: daemon thread, `while not stop.wait(3600)`, copy of `_start_counts`; also checked
  lazily on every read.
- **Rationale**: SC-003 needs the state to change with nobody reading it; reads stay current
  between ticks.

## 6. Refusal shape

- **Decision**: `ValueError` subclasses → existing 422 / bulk per-camera payload; sentence carries
  the numbers.
- **Alternatives**: a structured 409 body (no precedent; `api.ts` reads `detail` as a string).

## 7. Ask "not in your plan"

- **Decision**: check after `find()` routes the question, before the role check; skip the token
  spend only for this refusal; tag the four `/vehicles/*` menu rows `feature="vehicles"`.
- **Rationale**: filtering the menu by plan would change the grammar and prompt, break the prompt
  cache and invalidate the measured accuracy. Other refusals keep costing what they cost
  (`test_a_failed_parse_still_counts_its_tokens`).
