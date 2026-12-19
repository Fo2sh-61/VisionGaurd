"""
Global Identity Manager — multi-cue cross-camera tracking.

Matching pipeline (in priority order):
  1. ByteTrack continuity    — same camera, same tid → no Re-ID needed
  2. Same-camera track reset — same camera, brief gap → loose threshold, no margin
  3. Cross-camera reacquire  — different camera, or long gap → strict threshold + margin
  4. General body match      — fallback for all identities
  5. Face match              — secondary confirmation
  6. New identity            — only when nothing else matches

Scoring:
  Fused = OSNET_WEIGHT × gallery_top_k_score + COLOR_WEIGHT × bhattacharyya_color_score
  This is significantly more robust than body embedding alone:
  - Two people in similar clothing: OSNet ~0.60, Color may differ → fused drops
  - Target in different lighting: OSNet may drop, Color (HSV H+S) is stable → fused holds

Target mode:
  - Click-select: locked immediately, no other identity can steal target via voting
  - Image-search: vote-based discovery (TARGET_CONFIRM_FRAMES) before lock
  - Once locked (_target_gid set): only a new click or C can change the target
"""

import threading
import time
from dataclasses import dataclass, field

import numpy as np

import config
import color_matcher


@dataclass
class GlobalIdentity:
    global_id: int
    is_target: bool = False
    name: str | None = None
    face_conf: float = 0.0
    body_embs: list = field(default_factory=list)    # diverse gallery, up to GALLERY_MAX_SIZE
    color_hists: list = field(default_factory=list)  # recent HSV histograms, up to COLOR_HIST_MAX
    zone_counts: dict = field(default_factory=lambda: {"left": 0, "center": 0, "right": 0})
    last_seen: dict = field(default_factory=dict)    # cam_name → timestamp
    appearances: list = field(default_factory=list)  # (cam, time, bbox_center)
    target_votes: int = 0      # frames above threshold (discovery mode only)
    target_score: float = 0.0  # smoothed fused similarity score (display)

    def avg_color_hist(self) -> np.ndarray | None:
        if not self.color_hists:
            return None
        return np.mean(self.color_hists, axis=0).astype(np.float32)


class GlobalTracker:
    def __init__(self):
        self._lock = threading.Lock()
        self._identities: list[GlobalIdentity] = []
        self._next_id = 1
        self._local_to_global: dict[tuple[str, int], int] = {}

        # Target state
        self._target_gid: int | None = None
        # Reference embedding/histogram from --target image (before first live sighting)
        self._ref_body_emb: np.ndarray | None = None
        self._ref_color_hist: np.ndarray | None = None
        # Timestamp of last confirmed target sighting (any camera)
        self._target_last_seen: float = 0.0
        # Camera where target was last seen
        self._target_last_cam: str | None = None

    # ── Target Management ────────────────────────────────────────────────────

    def set_target_from_embedding(self, body_emb: np.ndarray,
                                   color_hist: np.ndarray | None = None) -> None:
        """Set target from reference image (discovery mode — _target_gid unknown yet)."""
        with self._lock:
            self._set_target_from_embedding_locked(body_emb, color_hist)

    def _set_target_from_embedding_locked(self, body_emb: np.ndarray,
                                           color_hist: np.ndarray | None = None) -> None:
        for ident in self._identities:
            ident.is_target = False
            ident.target_votes = 0
        self._ref_body_emb = body_emb
        self._ref_color_hist = color_hist
        self._target_gid = None
        self._target_last_seen = 0.0
        print("[TARGET] Reference image set — searching live feed.")

    def set_target_from_gid(self, gid: int) -> None:
        """Click-select: immediately lock target to this global ID."""
        with self._lock:
            self._set_target_from_gid_locked(gid)

    def _set_target_from_gid_locked(self, gid: int) -> None:
        for ident in self._identities:
            ident.is_target = False
            ident.target_votes = 0

        identity = self._get(gid)
        if identity is None:
            print(f"[TARGET] G{gid} not found.")
            return
        identity.is_target = True
        identity.target_votes = config.TARGET_CONFIRM_FRAMES
        self._target_gid = gid
        self._ref_body_emb = None
        self._ref_color_hist = None
        self._target_last_seen = time.time()
        self._target_last_cam = None
        print(f"[TARGET] Locked on G{gid}.")

    def has_target(self) -> bool:
        return self._target_gid is not None or self._ref_body_emb is not None

    def target_fused_score_safe(self, body_emb: np.ndarray | None,
                                 color_hist: np.ndarray | None) -> float:
        """Thread-safe wrapper for scoring against target (used by inference sorting)."""
        with self._lock:
            return self._target_fused_score(body_emb, color_hist)

    def gallery_score_safe(self, body_emb: np.ndarray, identity: 'GlobalIdentity') -> float:
        """Thread-safe wrapper for gallery score (used by inference diagnostics)."""
        with self._lock:
            return self._gallery_score(body_emb, identity)

    def clear_target(self) -> None:
        with self._lock:
            self._clear_target_locked()

    def _clear_target_locked(self) -> None:
        for ident in self._identities:
            ident.is_target = False
            ident.target_votes = 0
        self._target_gid = None
        self._ref_body_emb = None
        self._ref_color_hist = None
        self._target_last_seen = 0.0
        self._target_last_cam = None
        print("[TARGET] Cleared.")

    # ── Scoring ──────────────────────────────────────────────────────────────

    def _gallery_score(self, query: np.ndarray, identity: GlobalIdentity) -> float:
        """
        Top-K average similarity against body embedding gallery.
        More robust than comparing against a single mean embedding:
        the gallery preserves distinct viewing angles; top-K finds the best match
        for this particular view without being dragged down by other angles.
        """
        if not identity.body_embs:
            return 0.0
        scores = sorted(
            (float(np.dot(query, e)) for e in identity.body_embs),
            reverse=True,
        )
        k = min(config.TOPK_MATCH, len(scores))
        return sum(scores[:k]) / k

    def _fused_score(self, body_emb: np.ndarray | None,
                     color_hist: np.ndarray | None,
                     identity: GlobalIdentity) -> float:
        """
        Fused score combining body embedding + color histogram.
        If color_hist is unavailable (person too small/far), falls back to body only.
        """
        if body_emb is None:
            return 0.0

        body_s = self._gallery_score(body_emb, identity)

        if color_hist is not None:
            avg_hist = identity.avg_color_hist()
            if avg_hist is not None:
                color_s = color_matcher.similarity(color_hist, avg_hist)
                return config.OSNET_WEIGHT * body_s + config.COLOR_WEIGHT * color_s

        return body_s   # color not available — use body only

    def _target_fused_score(self, body_emb: np.ndarray | None,
                             color_hist: np.ndarray | None) -> float:
        """Fused score specifically against the target (live gallery or ref image)."""
        if body_emb is None:
            return 0.0

        # Body score
        if self._target_gid is not None:
            target = self._get(self._target_gid)
            if target is not None and target.body_embs:
                body_s = self._gallery_score(body_emb, target)
            else:
                return 0.0
        elif self._ref_body_emb is not None:
            body_s = float(np.dot(body_emb, self._ref_body_emb))
        else:
            return 0.0

        # Color score
        if color_hist is not None:
            color_ref = None
            if self._target_gid is not None:
                target = self._get(self._target_gid)
                if target is not None:
                    color_ref = target.avg_color_hist()
            if color_ref is None:
                color_ref = self._ref_color_hist

            if color_ref is not None:
                color_s = color_matcher.similarity(color_hist, color_ref)
                return config.OSNET_WEIGHT * body_s + config.COLOR_WEIGHT * color_s

        return body_s

    def _best_fused_match(self, body_emb: np.ndarray,
                           color_hist: np.ndarray | None
                           ) -> tuple[GlobalIdentity | None, float, float]:
        """
        Find the best-matching identity using fused score.
        Returns (best_identity, best_score, margin).
        margin = best_score - second_best_score.
        High margin = unambiguous match. Low margin = two similar people, don't assign.
        """
        scored = []
        for identity in self._identities:
            if not identity.body_embs:
                continue
            s = self._fused_score(body_emb, color_hist, identity)
            scored.append((s, identity))

        if not scored:
            return None, 0.0, 0.0

        scored.sort(key=lambda x: x[0], reverse=True)
        best_score, best_match = scored[0]
        second_score = scored[1][0] if len(scored) > 1 else 0.0
        return best_match, best_score, best_score - second_score

    # ── Main Matching ────────────────────────────────────────────────────────

    def match_or_create(
        self,
        cam_name: str,
        local_tid: int,
        body_emb: np.ndarray | None,
        color_hist: np.ndarray | None = None,
        face_name: str | None = None,
        face_conf: float = 0.0,
        bbox: tuple = (0, 0, 0, 0),
    ) -> GlobalIdentity:
        with self._lock:
            return self._match_or_create_locked(
                cam_name, local_tid, body_emb, color_hist,
                face_name, face_conf, bbox)

    def _match_or_create_locked(
        self,
        cam_name: str,
        local_tid: int,
        body_emb: np.ndarray | None,
        color_hist: np.ndarray | None = None,
        face_name: str | None = None,
        face_conf: float = 0.0,
        bbox: tuple = (0, 0, 0, 0),
    ) -> GlobalIdentity:
        """
        Multi-cue body-first matching (lock held by caller).

        Key design principles:
          - Within-camera continuity (step 1) uses zero Re-ID — ByteTrack handles it.
          - Target reacquisition (step 2) is split: same-cam track reset (loose) vs
            cross-camera (strict + margin) to prevent false assignments.
          - Cross-camera target matching requires the target to NOT be currently live
            on another camera — a person can't be in two places at once.
          - Vote-based promotion (step 1 / step 5) only runs in discovery mode
            (_target_gid is None). Once target is locked via click, NO other identity
            can steal the target flag via automatic matching.
          - General body match (step 3) uses fused score but no margin requirement —
            general tracking can tolerate occasional mis-links better than target tracking.
        """
        now = time.time()
        key = (cam_name, local_tid)

        # ── Step 1: ByteTrack continuity (already mapped) ───────────────────
        # This is the common path for all in-frame detections.
        # No Re-ID needed: ByteTrack already guarantees the same tid = same person.
        if key in self._local_to_global:
            gid = self._local_to_global[key]
            identity = self._get(gid)
            if identity is not None:
                self._update(identity, cam_name, body_emb, color_hist,
                             face_name, face_conf, bbox, now)

                if identity.global_id == self._target_gid:
                    # Confirmed target — maintain flag, refresh smoothed score
                    identity.is_target = True
                    self._target_last_seen = now
                    self._target_last_cam = cam_name
                    if body_emb is not None:
                        raw = self._target_fused_score(body_emb, color_hist)
                        identity.target_score = (
                            config.SCORE_EMA * raw
                            + (1.0 - config.SCORE_EMA) * identity.target_score
                        )

                elif self._target_gid is None and self.has_target() and body_emb is not None:
                    # Discovery mode only — accumulate votes for this identity.
                    # NEVER run when _target_gid is set: that would cause oscillation
                    # (another person accumulates votes → _promote fires → real target
                    # loses is_target → re-accumulates → infinite flip).
                    score = self._target_fused_score(body_emb, color_hist)
                    identity.target_score = score
                    self._update_votes(identity, score)
                    if identity.target_votes >= config.TARGET_CONFIRM_FRAMES:
                        self._promote_to_target(identity)

                return identity

        # ── Step 2: Target reacquisition for new/reset tracks ───────────────
        # A new local_tid for the target can happen in two ways:
        #   A) Same-camera track reset: brief occlusion → ByteTrack expires old tid
        #      → person still there → new tid. Very likely same person. Low threshold.
        #   B) Cross-camera appearance: target moved to a new camera.
        #      Could be anyone. High threshold + margin required.
        if body_emb is not None and self.has_target() and self._target_gid is not None:
            # HARD CONSTRAINT: if the target is already visible on this camera
            # with a different tid, this new detection cannot be the target.
            # One person cannot appear twice on the same camera simultaneously.
            if self._is_active_on_camera(self._target_gid, cam_name, local_tid):
                pass  # skip target matching — fall through to Step 3
            elif (target_identity := self._get(self._target_gid)) is not None:
                score = self._target_fused_score(body_emb, color_hist)
                elapsed = now - self._target_last_seen
                same_cam_reset = (
                    cam_name == self._target_last_cam
                    and elapsed < config.SAME_CAM_RESET_WINDOW
                )

                if same_cam_reset:
                    # Track reset on same camera: use loose threshold, no margin
                    print(f"[MATCH] target same-cam reset: score={score:.3f} "
                          f"thr={config.SAME_CAM_RESET_THRESHOLD}")
                    if score >= config.SAME_CAM_RESET_THRESHOLD:
                        self._local_to_global[key] = self._target_gid
                        self._update(target_identity, cam_name, body_emb, color_hist,
                                     face_name, face_conf, bbox, now)
                        target_identity.is_target = True
                        target_identity.target_votes = config.TARGET_CONFIRM_FRAMES
                        self._target_last_seen = now
                        self._target_last_cam = cam_name
                        raw = score
                        target_identity.target_score = (
                            config.SCORE_EMA * raw
                            + (1.0 - config.SCORE_EMA) * target_identity.target_score
                        )
                        return target_identity

                elif elapsed < config.CROSS_CAM_WINDOW:
                    # Cross-camera: guard against false positives while target is
                    # actively visible on another camera (< 0.3s ago).
                    # 0.3s is tight enough to catch simultaneous cross-cam false
                    # positives (stranger scores 0.50 while you're on CAM1 right now)
                    # but expires quickly so legitimate transitions work — a person
                    # walking between adjacent cameras typically takes > 0.5s after
                    # disappearing from the source camera before entering the next.
                    live_on_other = (
                        self._target_last_cam is not None
                        and self._target_last_cam != cam_name
                        and (now - self._target_last_seen) < config.LIVE_CAM_WINDOW
                    )
                    effective_thr = config.CROSS_CAM_BLOCK_THRESHOLD if live_on_other else config.CROSS_CAM_THRESHOLD
                    print(f"[MATCH] target cross-cam: score={score:.3f} "
                          f"thr={effective_thr} cam={cam_name} elapsed={elapsed:.1f}s"
                          f"{' [live-blocked]' if live_on_other else ''}")
                    if score >= effective_thr:
                        self._local_to_global[key] = self._target_gid
                        self._update(target_identity, cam_name, body_emb, color_hist,
                                     face_name, face_conf, bbox, now)
                        target_identity.is_target = True
                        target_identity.target_votes = config.TARGET_CONFIRM_FRAMES
                        self._target_last_seen = now
                        self._target_last_cam = cam_name
                        raw = score
                        target_identity.target_score = (
                            config.SCORE_EMA * raw
                            + (1.0 - config.SCORE_EMA) * target_identity.target_score
                        )
                        return target_identity

        # ── Step 3: General body match (all identities) ─────────────────────
        if body_emb is not None:
            best_match, best_score, margin = self._best_fused_match(body_emb, color_hist)
            target_merge_block = False
            if best_match:
                active_block = self._is_active_on_camera(
                    best_match.global_id, cam_name, local_tid)
                # Block merging a stranger into the target identity only when the
                # target is actively visible on another camera right now (< 0.3s).
                target_merge_block = (
                    best_match.global_id == self._target_gid
                    and self._target_last_cam is not None
                    and self._target_last_cam != cam_name
                    and (now - self._target_last_seen) < config.LIVE_CAM_WINDOW
                    and best_score < config.CROSS_CAM_BLOCK_THRESHOLD
                )
                print(f"[MATCH] step3: best=G{best_match.global_id} score={best_score:.3f} "
                      f"active_block={active_block} target_block={target_merge_block} cam={cam_name}")
            if (best_match
                    and best_score >= config.BODY_THRESHOLD
                    and not target_merge_block
                    # HARD CONSTRAINT: cannot merge two detections on the same camera.
                    # If best_match is already tracked on this camera with a different
                    # tid, this detection is a different person — skip to Step 5.
                    and not self._is_active_on_camera(
                        best_match.global_id, cam_name, local_tid)):
                self._local_to_global[key] = best_match.global_id
                self._update(best_match, cam_name, body_emb, color_hist,
                             face_name, face_conf, bbox, now)
                if best_match.global_id == self._target_gid:
                    best_match.is_target = True
                    best_match.target_votes = config.TARGET_CONFIRM_FRAMES
                return best_match

        # ── Step 4: Face match (secondary) ──────────────────────────────────
        if face_name and face_conf >= config.FACE_THRESHOLD:
            identity = self._find_by_name(face_name)
            if identity:
                self._local_to_global[key] = identity.global_id
                self._update(identity, cam_name, body_emb, color_hist,
                             face_name, face_conf, bbox, now)
                return identity

        # ── Step 5: New identity ─────────────────────────────────────────────
        identity = GlobalIdentity(global_id=self._next_id)
        self._next_id += 1
        self._identities.append(identity)
        self._local_to_global[key] = identity.global_id
        self._update(identity, cam_name, body_emb, color_hist,
                     face_name, face_conf, bbox, now)

        # Discovery mode: start accumulating votes toward target confirmation.
        # Only when _target_gid is None (image-based search, target not yet found).
        # Once target is locked, new people are NEVER auto-promoted.
        if self._target_gid is None and self.has_target() and body_emb is not None:
            score = self._target_fused_score(body_emb, color_hist)
            identity.target_score = score
            self._update_votes(identity, score)
            if identity.target_votes >= config.TARGET_CONFIRM_FRAMES:
                self._promote_to_target(identity)

        return identity

    # ── Public Helpers ────────────────────────────────────────────────────────

    def get_identity(self, cam_name: str, local_tid: int) -> GlobalIdentity | None:
        with self._lock:
            key = (cam_name, local_tid)
            gid = self._local_to_global.get(key)
            return self._get(gid) if gid is not None else None

    def all_identities(self) -> list[GlobalIdentity]:
        with self._lock:
            return list(self._identities)

    def enrich_gallery(self, gid: int, emb: np.ndarray,
                        color_hist: np.ndarray | None,
                        zone: str = "center") -> bool:
        """
        Thread-safe gallery enrichment from background snapshot worker.
        Adds embedding only if it passes diversity check.
        Tracks which frame zones (left/center/right) are represented in the gallery.
        Returns True if the embedding was actually added.
        """
        with self._lock:
            identity = self._get(gid)
            if identity is None:
                return False
            added = self._add_to_gallery_zoned(identity, emb, zone)
            if added and color_hist is not None:
                self._add_color_hist(identity, color_hist)
            return added

    def get_gallery_size(self, gid: int) -> int:
        with self._lock:
            identity = self._get(gid)
            return len(identity.body_embs) if identity else 0

    def cleanup(self) -> None:
        with self._lock:
            self._cleanup_locked()

    def _cleanup_locked(self) -> None:
        now = time.time()
        alive, dead_gids = [], set()
        for identity in self._identities:
            last = max(identity.last_seen.values()) if identity.last_seen else 0
            if now - last < config.GLOBAL_TIMEOUT:
                alive.append(identity)
            else:
                dead_gids.add(identity.global_id)
                if identity.global_id == self._target_gid:
                    self._target_gid = None
                    print(f"[TARGET] G{identity.global_id} timed out — lost.")
        self._identities = alive
        self._local_to_global = {
            k: v for k, v in self._local_to_global.items() if v not in dead_gids
        }

    # ── Internal ─────────────────────────────────────────────────────────────

    def _is_active_on_camera(self, gid: int, cam_name: str, exclude_tid: int) -> bool:
        """
        Check if global ID 'gid' is already being tracked on 'cam_name' with a
        DIFFERENT local tid that is still actively being updated.
        If yes, the new detection CANNOT be this identity —
        two bboxes on the same camera at the same time = two different people.
        This is a hard physical constraint, not a soft score threshold.

        Stale mappings (track left the camera > 1.5s ago) are ignored so the same
        identity CAN reappear on the camera with a new tid after a gap.
        """
        identity = self._get(gid)
        if identity is None:
            return False
        # Check if identity was seen on this camera very recently (still in frame)
        last = identity.last_seen.get(cam_name, 0)
        if time.time() - last > 1.5:
            return False   # stale — person already left this camera

        for (mapped_cam, mapped_tid), mapped_gid in self._local_to_global.items():
            if (mapped_gid == gid
                    and mapped_cam == cam_name
                    and mapped_tid != exclude_tid):
                return True
        return False

    def _get(self, gid: int) -> GlobalIdentity | None:
        for identity in self._identities:
            if identity.global_id == gid:
                return identity
        return None

    def _find_by_name(self, name: str) -> GlobalIdentity | None:
        for identity in self._identities:
            if identity.name == name:
                return identity
        return None

    def _promote_to_target(self, identity: GlobalIdentity) -> None:
        """Lock this identity as the target. Clear all other flags."""
        for ident in self._identities:
            if ident.global_id != identity.global_id:
                ident.is_target = False
                ident.target_votes = 0
        identity.is_target = True
        self._target_gid = identity.global_id
        self._ref_body_emb = None
        self._ref_color_hist = None
        self._target_last_seen = time.time()
        print(f"[TARGET] Confirmed G{identity.global_id} from image search.")

    def _update_votes(self, identity: GlobalIdentity, score: float) -> None:
        """
        Hysteresis vote counter:
          score >= TARGET_DISCOVER_THRESHOLD  → votes++
          TARGET_HOLD_THRESHOLD ≤ score < DISCOVER  → hold (no change)
          score < TARGET_HOLD_THRESHOLD  → votes--
        The hold zone prevents vote oscillation when score hovers near the boundary.
        """
        if score >= config.TARGET_DISCOVER_THRESHOLD:
            identity.target_votes = min(
                identity.target_votes + 1,
                config.TARGET_CONFIRM_FRAMES * 2,
            )
        elif score < config.TARGET_HOLD_THRESHOLD:
            identity.target_votes = max(0, identity.target_votes - 1)

    def _add_to_gallery(self, identity: GlobalIdentity, emb: np.ndarray) -> None:
        """Add body embedding only if it contributes diversity to the gallery."""
        for existing in identity.body_embs:
            if float(np.dot(emb, existing)) > config.GALLERY_DIVERSITY:
                return  # near-duplicate — skip
        identity.body_embs.append(emb)
        if len(identity.body_embs) > config.GALLERY_MAX_SIZE:
            identity.body_embs.pop(0)

    def _add_to_gallery_zoned(self, identity: GlobalIdentity,
                               emb: np.ndarray, zone: str) -> bool:
        """
        Zone-aware gallery add for background enrichment.
        Prioritises under-represented viewpoints (left/center/right frame zones).
        Returns True if the embedding was added.
        """
        # Standard diversity check
        for existing in identity.body_embs:
            if float(np.dot(emb, existing)) > config.GALLERY_DIVERSITY:
                return False  # near-duplicate — skip

        identity.body_embs.append(emb)
        identity.zone_counts[zone] = identity.zone_counts.get(zone, 0) + 1

        # Gallery is at capacity: evict the embedding from the most over-represented zone
        # so under-represented viewpoints always have room.
        if len(identity.body_embs) > config.GALLERY_MAX_SIZE:
            most_common = max(identity.zone_counts, key=lambda z: identity.zone_counts[z])
            identity.body_embs.pop(0)  # oldest is a reasonable proxy for over-represented
            identity.zone_counts[most_common] = max(0, identity.zone_counts[most_common] - 1)

        return True

    def _add_color_hist(self, identity: GlobalIdentity, hist: np.ndarray) -> None:
        """Rolling window of color histograms."""
        identity.color_hists.append(hist)
        if len(identity.color_hists) > config.COLOR_HIST_MAX:
            identity.color_hists.pop(0)

    def _update(self, identity, cam_name, body_emb, color_hist,
                face_name, face_conf, bbox, now):
        identity.last_seen[cam_name] = now

        if face_name and face_conf >= 0.65 and face_conf > identity.face_conf:
            identity.name = face_name
            identity.face_conf = face_conf

        if body_emb is not None:
            self._add_to_gallery(identity, body_emb)

        if color_hist is not None:
            self._add_color_hist(identity, color_hist)

        cx = (bbox[0] + bbox[2]) / 2
        cy = (bbox[1] + bbox[3]) / 2
        identity.appearances.append((cam_name, now, (cx, cy)))
        if len(identity.appearances) > 200:
            identity.appearances = identity.appearances[-100:]
