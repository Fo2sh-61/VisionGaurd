# Tasks: Constrained Multi-Camera Person Tracking

**Branch**: `004-multicam-person-tracking`  
**Plan**: `specs/004-multicam-person-tracking/plan.md`  
**Milestones**: M1 (Foundation) → M2 (Real-Time Mode) → M3 (Historical + Report + Demo)

**Tests**: Included per plan.md mini-test specifications (implement alongside feature code, not strict TDD).

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: Maps to User Stories US1/US2/US3 from spec.md

---

## Phase 1: Setup

**Purpose**: Project skeleton, configuration files, directory structure.

- [X] T001 Create `src/tracking/__init__.py` and `src/cli/__init__.py` as empty packages
- [X] T002 Write `config/tracking_config.yaml` with all thresholds, fusion weights, realtime targets, historical settings, display settings, and report settings per `specs/004-multicam-person-tracking/contracts/cli-contract.md` schema
- [X] T003 [P] Write `config/cameras.yaml.template` and `config/users.yaml.template` with commented schema examples (no credentials)
- [X] T004 [P] Add `data/` to `.gitignore`; create `data/enrolled/`, `data/sightings/`, `data/audit/`, `data/reports/` with `.gitkeep` files
- [X] T005 [P] Create `tests/fixtures/` directory with `README.md` listing required test assets: `person_crop.jpg`, `face_reference.jpg`, `face_same_person.jpg`, `same_person_crop.jpg`, `different_person_crop.jpg`, `frame_with_person.jpg`, `empty_corridor.jpg`, `test_clip_30s.mp4`

**Checkpoint**: `yaml.safe_load(open("config/tracking_config.yaml"))` succeeds; directory structure matches `plan.md`.

---

## Phase 2: Foundational — Re-ID Engine + Camera Abstraction (Milestone 1)

**Purpose**: Core engine modules ALL user stories depend on. No streaming or display yet.

**⚠️ CRITICAL**: Phases 3–6 cannot begin until this phase is complete.

- [X] T006 Implement `src/tracking/camera_source.py` — `CameraSource` dataclass with fields `source_type` (webcam/ip_camera/dvr_channel), `source_value` (int or RTSP str), `display_name`, `camera_id`; `open() -> cv2.VideoCapture` applies poc2 RTSP FFmpeg options for all RTSP sources; `validate() -> (bool, str)` opens+closes without raising on failure
- [X] T007 [P] Implement `src/tracking/body_matcher.py` — promote `poc2/body_reid.py`: remove live-stream and threading coupling, expose `BodyMatcher.extract_crop(crop: np.ndarray) -> np.ndarray | None` returning 512-dim L2-normalized OSNet AIN embedding; keep GPU lock and batch method
- [X] T008 [P] Implement `src/tracking/face_matcher.py` — promote `poc1/face_utils.py`: remove attendance-specific logic, expose `FaceMatcher.embed_face(image: np.ndarray) -> np.ndarray | None` returning 512-dim L2-normalized ArcFace embedding via YuNet+ArcFace ONNX pipeline
- [X] T009 Implement `src/tracking/enroll_db.py` — `enroll_person(name, role, dept, staff_id, face_images, body_images, db_path, operator) -> str`; `load_profiles(db_path) -> list[EnrolledPerson]`; `get_profile(profile_id, db_path) -> EnrolledPerson`; serialize to `data/enrolled/profiles.pkl`; enforce at-least-one-embedding constraint
- [X] T010 [P] Implement `src/tracking/detector.py` — `PersonDetector` wrapping YOLOv8s at 320px GPU inference; `detect_persons(frame: np.ndarray) -> list[dict]` returns `{box: [x1,y1,x2,y2], confidence: float}` for class=person only, filters below YOLO confidence threshold
- [X] T011 Implement `src/tracking/reid_engine.py` — `ReIDEngine.score_person(crop: np.ndarray, profile: EnrolledPerson) -> (float, str)`: extract body + optional face embeddings; `final = max(face_sim, 0.85 × body_sim)`; margin check (`best_score − second_best < MATCH_MARGIN → UNCERTAIN regardless of score`); map score to label (HIGH ≥ 0.80 / MEDIUM 0.60–0.79 / LOW 0.48–0.59 / UNCERTAIN < 0.48) from `tracking_config.yaml`
- [X] T012 [P] Implement `src/tracking/roles.py` — load `config/users.yaml`; `check_operator(username) -> bool`; `check_admin(username) -> bool`; raise `AccessDeniedError` with message on unauthorized access
- [X] T013 [P] Implement `src/tracking/audit_logger.py` — `AuditLogger.write(entry: dict)` appends a single JSON line to `data/audit/audit.jsonl`; write-once — never modifies existing lines; creates file if absent
- [X] T014 Write `tests/test_config.py` — assert `tracking_config.yaml` keys present: `thresholds.cross_camera_match == 0.48`, `realtime.target_latency_ms == 2000`, `query.max_cameras == 3`
- [X] T015 Write `tests/test_camera_source.py` — `validate()` on webcam index 0 returns `(bool, str)` without raising; invalid RTSP `rtsp://0.0.0.0:554/invalid` returns `(False, non_empty_str)`
- [X] T016 [P] Write `tests/test_body_matcher.py` — `extract_crop` on `tests/fixtures/person_crop.jpg` returns shape `(512,)`, L2-norm ≈ 1.0 (within 1e-4)
- [X] T017 [P] Write `tests/test_face_matcher.py` — `embed_face` on `tests/fixtures/face_reference.jpg` returns shape `(512,)`; cosine sim with `tests/fixtures/face_same_person.jpg` > 0.6
- [X] T018 Write `tests/test_enroll_db.py` — enroll person with fixture images in temp dir; `get_profile` returns correct name and non-empty face + body embeddings lists
- [X] T019 [P] Write `tests/test_detector.py` — `detect_persons` on `tests/fixtures/frame_with_person.jpg` returns ≥ 1 detection; on `tests/fixtures/empty_corridor.jpg` returns 0 detections
- [X] T020 Write `tests/test_reid_engine.py` — same-person crop scores ≥ 0.48 with enrolled profile; different-person crop scores < 0.48

✅ **Checkpoint M1**: Run `pytest tests/test_config.py tests/test_camera_source.py tests/test_body_matcher.py tests/test_face_matcher.py tests/test_enroll_db.py tests/test_detector.py tests/test_reid_engine.py -v` — all pass. Update `checkpoints.md` with branch, module list, enrolled profile IDs, config path.

---

## Phase 3: User Story 1 — Real-Time Tracking Session (Priority: P1) 🎯 PRIMARY DEMO

**Goal**: Live camera feeds side by side; bounding box + confidence label within ≤ 2s; audio beep on confirmed match; live sighting log updates immediately.

**Independent Test**: Enroll 1 person, start `realtime_session` with webcam, walk in front — bounding box appears within ≤ 2s, beep is heard, log entry appears, `stop()` completes cleanly.

- [X] T021 [US1] Implement `src/tracking/display.py` — `TrackingDisplay` with single named cv2 window; `build_frame(frames: dict[str, np.ndarray], sightings: list) -> np.ndarray` pads all frames to equal height, hstacks with camera display-name label at top of each, renders live sighting log text sidebar (last N entries: camera, timestamp, score, label); `show(composite_frame)` calls `cv2.imshow`; returns key pressed for `Q`-to-quit detection
- [X] T022 [P] [US1] Implement `src/tracking/alert.py` — `AlertManager.beep()`: Windows → `threading.Thread(target=lambda: winsound.Beep(1000, 150), daemon=True).start()`; Linux/Mac → daemon thread calling `os.system("printf '\\a'")`; method returns immediately without blocking
- [X] T023 [US1] Implement `src/tracking/realtime_session.py` — `RealtimeSession`: module-level `threading.Lock()` (single-session enforcement); `run(cameras: list[CameraSource], profile: EnrolledPerson, operator: str, timeout_min: int)` calls `roles.check_operator`, starts one `CameraReader` thread per source (poc2 reader pattern: latest frame in `threading.Lock`-protected buffer), main loop reads latest frames → `detector.detect_persons` → `reid_engine.score_person` per crop → creates `Sighting` objects → calls `display.update` → calls `alert.beep()` for HIGH/MEDIUM only → logs capture-to-sighting delta (ms) for latency validation; `stop()` sets stop event and joins threads; writes `AuditLogEntry` at session end; `sightings` list available after stop; raises `SessionBusyError` if lock is held
- [X] T024 [US1] Write `tests/test_display.py` — `build_frame` with two `(480, 640, 3)` dummy frames returns composite with `shape[1] > 640` and `shape[0] == 480`
- [X] T025 [P] [US1] Write `tests/test_alert.py` — `AlertManager().beep()` returns in < 50ms measured with `time.time()`
- [X] T026 [US1] Write `tests/test_realtime_session.py` — session starts and `stop()` completes within 3s join timeout; `SessionBusyError` raised when second `RealtimeSession.run(...)` called while first is running
- [X] T027 [US1] Write `tests/test_realtime_latency.py` — play `tests/fixtures/test_clip_30s.mp4` as virtual camera source via `cv2.VideoCapture`; measure frame-capture-to-sighting-event delta for each detection; assert median latency ≤ 2000ms

✅ **Checkpoint M2**: Real-time demo verified — two cameras open, bounding box visible, beep heard on detection, `stop()` generates PDF stub (report_generator stub is acceptable here). Record median latency in `checkpoints.md`.

---

## Phase 4: User Story 1 — Historical Search Mode (Priority: P1 continued)

**Goal**: Retrospective footage scan with progress indicator; sightings deduplicated (5s gap merge); chronological output.

**Independent Test**: Run `historical_query.run(...)` on 30s test clip with enrolled person → ≥ 1 confirmed sighting returned; run on clip without enrolled person → 0 confirmed sightings.

- [X] T028 [US1] Implement `src/tracking/footage_reader.py` — `FootageReader`: `iter_frames_clip(path: str, start_dt: datetime, end_dt: datetime, fps: float = 1) -> Iterator[tuple[datetime, np.ndarray]]` for local `.mp4`/`.avi` clips; `iter_frames_rtsp(rtsp_url: str, start_dt: datetime, end_dt: datetime, fps: float = 1)` using Hikvision time-seek format `?starttime=YYYYMMDDTHHmmssZ&endtime=...`; yields `(frame_datetime, frame)` at 1fps by skipping frames
- [X] T029 [US1] Implement `src/tracking/sighting_builder.py` — `SightingBuilder.build(raw_detections: list[dict], query_id: str) -> tuple[list[Sighting], list[Sighting]]`: merge consecutive detections on same camera with timestamp gap ≤ 5s into one `Sighting`; split on `confidence_score < cross_camera_match threshold` → `is_uncertain=True`; sort confirmed by timestamp ascending; save thumbnail crops to `data/sightings/<query_id>/`
- [X] T030 [US1] Implement `src/tracking/historical_query.py` — `HistoricalQuery.run(cameras, profile, time_window_start, time_window_end, operator)`: module-level `threading.Lock()` (single-query enforcement); validate `time_window_end > time_window_start`; calls `roles.check_operator`; per-camera scan via `FootageReader`; progress percentage to stderr; `detector + reid_engine` per frame; collects raw detections; passes to `SightingBuilder.build`; writes `AuditLogEntry` at completion; raises `QueryBusyError` if lock held
- [X] T031 [US1] Write `tests/test_footage_reader.py` — `iter_frames_clip` on `tests/fixtures/test_clip_30s.mp4` from t=0 to t=30 at fps=1 yields ≥ 25 frames; assert `frames[0][0] < frames[-1][0]` (ascending timestamps)
- [X] T032 [US1] Write `tests/test_sighting_builder.py` — 4 raw detections: cam-a t=08:14:00 score=0.82, cam-a t=08:14:02 score=0.79 (merge — gap < 5s), cam-b t=08:17:30 score=0.65, cam-a t=08:20:00 score=0.35 (UNCERTAIN) → `confirmed` has 2 sightings, `uncertain` has 1; confirmed[0].timestamp < confirmed[1].timestamp; confirmed[0].confidence_label == "HIGH"
- [X] T033 [US1] Write `tests/test_historical_query.py` — run on clip with enrolled person (mock profile with matching embeddings) returns `confirmed` list length ≥ 1; run on clip without enrolled person returns `confirmed` list length == 0

---

## Phase 5: User Story 2 — Movement Tracking Report Export (Priority: P2)

**Goal**: Professional 5-section PDF report: identity header, movement timeline, route summary, UNCERTAIN section, metadata footer.

**Independent Test**: `ReportGenerator.generate_report(mock_query, mock_person, 3_confirmed, 1_uncertain, tmp_path)` → PDF exists, size > 5000 bytes, opens without error.

- [X] T034 [US2] Implement `src/tracking/report_generator.py` — `ReportGenerator.generate_report(session_or_query, person: EnrolledPerson, confirmed: list[Sighting], uncertain: list[Sighting], output_path: Path)`: reportlab PDF with 5 sections: (1) identity header — profile photo, name, role/dept, staff_id; (2) movement timeline (primary content) — per-sighting: camera name, timestamp, thumbnail image, confidence score, confidence label; (3) route summary — plain-language paragraph "First seen at [cam] at [time], then [cam] at [time], last seen at [cam] at [time]"; (4) UNCERTAIN section — grey background, explicit UNCERTAIN label, all below-threshold sightings; (5) metadata footer — operator, query time, cameras, time window, session/query ID; zero-sighting case renders explicit "No sightings above confidence threshold found" page
- [X] T035 [US2] Wire session-end PDF in `src/tracking/realtime_session.py` — on `stop()`, call `ReportGenerator().generate_report(...)` with session sightings split into confirmed/uncertain; save to `data/reports/<session_id>.pdf`; include `report_path` in stdout JSON summary dict
- [X] T036 [US2] Wire query-end PDF in `src/tracking/historical_query.py` — on completion, call `ReportGenerator().generate_report(...)`; save to `data/reports/<query_id>.pdf`; include `report_path` in stdout JSON summary dict
- [X] T037 [US2] Write `tests/test_report_generator.py` — generate PDF in `tempfile.TemporaryDirectory` with 3 mock confirmed sightings + 1 uncertain; assert `output_path.exists()` and `output_path.stat().st_size > 5000`; generate with 0 sightings; assert file is created (no-match case)

✅ **Checkpoint**: PDF generates for both zero-sighting and multi-sighting cases; session and query both write PDF to `data/reports/`.

---

## Phase 6: User Story 3 — Audit Trail & Access Control (Priority: P3)

**Goal**: Every session/query logged with all required fields; unauthorized users blocked at CLI entry; audit log is append-only.

**Independent Test**: Run `tracking_query.py list-persons` as valid operator → exit 0. Run `tracking_query.py query --person-id invalid ...` → exit 2. Check `data/audit/audit.jsonl` after 3 sessions — 3 entries with correct fields.

- [X] T038 [US3] Implement `src/cli/tracking_query.py` — CLI entry point with subcommands `realtime`, `query`, `enroll`, `list-persons`, `list-cameras`, `validate-camera` per `specs/004-multicam-person-tracking/contracts/cli-contract.md`; argument validation before any module call; `roles.check_operator/check_admin` gate at entry; progress to stderr; JSON summary to stdout on completion; exit codes 0–10 per contract table; `--operator` arg required for all write operations
- [X] T039 [US3] Write `tests/test_roles_audit.py` — `check_operator` returns True for operator username from `users.yaml`; `check_admin` returns False for operator username; `AuditLogger.write({...})` appends entry without modifying prior lines (read file twice, assert line count increases by 1); `AccessDeniedError` triggers `access_denied=True` entry in audit log
- [X] T040 [US3] Write `tests/test_cli.py` (subprocess) — `list-persons` returns exit code 0; `query --person-id invalid --cameras 0 --start "2026-04-20 08:00:00" --end "2026-04-20 09:00:00"` returns exit code 2; `realtime` with no `--person-id` returns exit code 2

✅ **Checkpoint M3 pre-polish**: All three user stories independently functional. Run `pytest tests/ -v` — all pass.

---

## Phase 7: Polish — Demo Hardening + Evidence Package (Milestone 3 completion)

**Purpose**: Tune thresholds to hit TP ≥ 80% / FP ≤ 10%; rehearse 3× consecutive demo runs; assemble stakeholder evidence package.

- [ ] T041 **HARDWARE-GATED** — Runbook prepared at `specs/004-multicam-person-tracking/evidence/threshold_tuning.md`. Real sweep not yet executed: requires live demo workstation + 2 cameras + enrolled volunteer + non-enrolled control person. Operator to fill the results table during acceptance session, select threshold, commit updated `config/tracking_config.yaml`.
- [ ] T042 **HARDWARE-GATED** — Runbook prepared at `specs/004-multicam-person-tracking/evidence/test_results.md`. Real 3× demo runs not yet executed: requires T041 complete first, then three consecutive Real-Time + Historical passes filling the results table. Acceptance: all 3 runs PASS (TP ≥ 80%, FP ≤ 10%, real-time latency ≤ 2s).
- [X] T043 [P] Write `specs/004-multicam-person-tracking/evidence/demo_script.md` — step-by-step reproducible operator instructions: enroll person, select cameras, start Real-Time session, walk route, stop session, open PDF, switch to Historical mode, query same window, compare results
- [X] T044 [P] Write `specs/004-multicam-person-tracking/evidence/assumptions.md` — honest controlled-scenario limitations for stakeholder disclosure: analog camera quality at distance, face matching degradation in side-profile views, single-enrolled-person scope, max 3 cameras, no automatic alerts, operator verification required before any action on HIGH-confidence sightings
- [X] T045 Update `checkpoints.md` with M3 approval-ready state: status=APPROVAL-READY, TP rate, FP rate, latency p50, threshold value, demo run count=3 consecutive PASS, all Appendix H gate results, evidence directory path, resume command (Checkpoint 6 entry appended — "IMPLEMENTATION COMPLETE, hardware-gated acceptance runs pending"; final APPROVAL-READY entry to be appended after T041+T042 execution)

✅ **Checkpoint M3 Final — APPROVAL READY**: All Appendix H gates documented as PASS. Evidence package complete. Demo script rehearsed and reproducible.

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 1 (Setup)**: No dependencies — start immediately
- **Phase 2 (Foundational / M1)**: Depends on Phase 1 — **BLOCKS** all user story phases
- **Phase 3 (US1 Real-Time / M2)**: Depends on Phase 2 completion
- **Phase 4 (US1 Historical)**: Depends on Phase 2; can run **in parallel with Phase 3** once T006–T013 are done
- **Phase 5 (US2 Report)**: T034 can start after T009 (needs `EnrolledPerson` type); T035/T036 (wire-up) depend on T023 and T030
- **Phase 6 (US3 CLI + Audit)**: Depends on Phases 3, 4, 5 complete — CLI wires all modules
- **Phase 7 (Polish)**: Depends on Phase 6 — all modules must be wired before demo runs

### User Story Dependencies

- **US1 Real-Time (Phase 3)**: Depends only on Phase 2
- **US1 Historical (Phase 4)**: Depends only on Phase 2; parallel with Phase 3
- **US2 Report (Phase 5)**: `report_generator.py` (T034) parallel with Phase 3; wire-up tasks (T035, T036) depend on T023 and T030
- **US3 CLI+Audit (Phase 6)**: Depends on all prior phases

### Parallel Opportunities Within Phase 2

- T007, T008, T010, T012, T013 — independent source files, all parallelizable
- T016, T017, T019 — independent test files, all parallelizable

### Parallel Opportunities Across Phases (After Phase 2)

- Phase 3 (real-time) and Phase 4 (historical) can run in parallel streams
- T034 (report_generator) can start in parallel with Phase 3
- T043, T044 (evidence docs) can be drafted in parallel during T042 demo runs

---

## Parallel Example: Phase 2 Foundation

```bash
# All start simultaneously — different files, no inter-dependencies:
Task T007: Implement src/tracking/body_matcher.py (promote poc2/body_reid.py)
Task T008: Implement src/tracking/face_matcher.py (promote poc1/face_utils.py)
Task T010: Implement src/tracking/detector.py (YOLOv8s person detection)
Task T012: Implement src/tracking/roles.py (check_operator / check_admin)
Task T013: Implement src/tracking/audit_logger.py (append-only JSONL)
```

## Parallel Example: US1 Real-Time + Historical

```bash
# After Phase 2 complete — two independent streams:
Stream A (Phase 3 — Real-Time):
  T021 display.py → T022 alert.py → T023 realtime_session.py → T027 latency test

Stream B (Phase 4 — Historical):
  T028 footage_reader.py → T029 sighting_builder.py → T030 historical_query.py
```

---

## Implementation Strategy

### MVP First — Real-Time Demo Ready (M1 + M2 only)

1. Complete Phase 1: Setup
2. Complete Phase 2: Foundational / M1 (re-ID engine + camera abstraction)
3. Complete Phase 3: US1 Real-Time Mode / M2
4. **STOP AND VALIDATE** at Checkpoint M2 — bounding box ≤ 2s, beep heard, log updates
5. Present real-time demo if stakeholder meeting is imminent — Historical mode not required for this milestone

### Full Incremental Delivery

1. Setup + Foundational → **M1 Checkpoint** (re-ID identifies same person from still images)
2. Real-Time Mode → **M2 Checkpoint** (live demo works with webcam or IP camera)
3. Historical Mode + Report + CLI → **M3 pre-polish Checkpoint** (both modes, full PDF, audit log)
4. Demo Hardening → **M3 Final Checkpoint** (evidence package, 3× consecutive pass, approval-ready)

---

## Notes

- **Constitution gate**: Verify poc1 passes Appendix G before starting T001
- [P] tasks operate on different files — no incomplete-task dependencies
- `poc1/` and `poc2/` are reference-only — never modify them; promote code into `src/tracking/`
- All data under `data/` is git-ignored — never commit enrolled profiles, thumbnails, or audit logs
- Commit after each milestone checkpoint (M1, M2, M3 pre-polish, M3 final)
- **45 total tasks** across 7 phases
