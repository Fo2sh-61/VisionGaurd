"""Record a camera to disk, started and stopped by a person.

Deliberately **not** a rolling buffer. Holding the last thirty seconds of every
camera in memory so a clip can reach backwards costs that memory all day, on
every camera, whether or not anybody ever presses the button. This records from
the moment it is asked to and no earlier, which is the honest thing the button
can promise: what you see after pressing record is what you get.

The consequence has to be said plainly on screen rather than discovered: a
weapon detection that has already happened is not in the video. The recording
starts when you press it.

Three things this must never do:

**Stall ingest.** It reads from a `Subscription`, which drops old frames rather
than growing, so a slow disk costs frames in the recording and nothing else.

**Run forever.** A recording nobody stopped fills the disk overnight — roughly
10 GB a camera. There is a hard limit, and hitting it is recorded as the reason
the recording ended rather than looking like a normal stop.

**Claim a file it did not write.** A camera that goes dark the moment recording
starts produces no frames and therefore no file. That comes back as a failure
with a reason, not as a saved recording of nothing.
"""

from __future__ import annotations

import logging
import shutil
import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

import cv2

from vg.clock import Clock, clock_for
from vg.ingest import encoder
from vg.ingest.framebus import FrameBus

log = logging.getLogger(__name__)

#: A recording nobody stopped ends itself. Ten minutes is long enough to follow
#: an incident through a building and short enough that forgetting costs a file
#: rather than a disk.
MAX_SECONDS = 600.0

#: If no frame arrives in this long, the camera is dark and there is nothing to
#: record. Ending with that reason beats a recording indicator that never stops.
NO_FRAMES_SECONDS = 15.0

#: Which codec a recording ends up in is decided by `ingest.encoder`, which the
#: archive exporter shares. It used to be decided here, in a private copy of
#: the same list, and the copy asked OpenCV for H.264 without naming a backend
#: — which on Windows always fell through to mp4v and would not play in the
#: console. The manual check watches a clip in the browser precisely to catch
#: the machine where the fallback happened.

#: How many frames to watch before deciding the camera's real rate. An mp4's
#: frame rate is fixed when the file is created and cannot be changed
#: afterwards, so it has to be measured first rather than assumed.
MEASURE_FRAMES = 10
MEASURE_SECONDS = 1.0

#: Bounds on the measured rate. A camera cannot honestly be under 1 fps here,
#: and above 60 the file gets large for no visible gain.
MIN_FPS = 1.0
MAX_FPS = 60.0

#: Only used when a recording ends before its rate could be measured - one or
#: two frames and then stop. Never a configured value: `fps` in engine.yaml is
#: the ANALYTICS rate, how often models run, and using it as a video frame rate
#: is what once turned two seconds of webcam into a twenty-five second file in
#: slow motion.
FALLBACK_FPS = 15.0

#: Free space always left on the disk (owner's choice, 8 Dec 2026). A
#: recording is refused below it, and a running one stops when it is reached,
#: so a recording can never fill the box the engine and its models live on.
RESERVE_BYTES = 10 * 1024**3

#: How often a running recording looks at the free space.
SPACE_CHECK_SECONDS = 5.0


def free_bytes(directory: Path) -> int:
    """Free space on the disk holding `directory` (made if missing)."""
    directory.mkdir(parents=True, exist_ok=True)
    return shutil.disk_usage(directory).free


@dataclass
class Recording:
    """One recording, running or finished."""

    id: str
    camera_id: str
    started_at: datetime
    started_by: str
    fps: float
    state: str = "recording"  # recording | saved | failed
    stopped_at: datetime | None = None
    frames: int = 0
    path: Path | None = None
    #: Why it ended, when that was not a person pressing stop. Also why it
    #: failed. None while running or after a plain stop.
    reason: str | None = None
    #: Set while paused. Paused time is not in the file and does not count
    #: towards the ten-minute limit.
    paused_at: datetime | None = None
    paused_seconds: float = 0.0

    @property
    def paused(self) -> bool:
        return self.paused_at is not None

    @property
    def seconds(self) -> float:
        """Seconds actually recorded - pauses left out."""
        end = self.stopped_at or datetime.now(timezone.utc)
        held = self.paused_seconds
        if self.paused_at is not None:
            held += (end - self.paused_at).total_seconds()
        return max(0.0, (end - self.started_at).total_seconds() - held)

    @property
    def running(self) -> bool:
        return self.state == "recording"


@dataclass
class _Job:
    recording: Recording
    stop: threading.Event = field(default_factory=threading.Event)
    thread: threading.Thread | None = None


class Recorder:
    """Every recording in flight, and the folder they land in.

    One recording per camera at a time. Two people pressing record on the same
    camera would otherwise write two files from one stream and the second stop
    would end whichever the dictionary happened to hold.
    """

    def __init__(
        self,
        bus: FrameBus,
        directory: Path | str,
        clock: Clock | int | str = 0,
        max_seconds: float = MAX_SECONDS,
    ) -> None:
        self.bus = bus
        self.directory = Path(directory)
        self.clock = clock_for(clock)
        self.max_seconds = max_seconds
        self._jobs: dict[str, _Job] = {}
        self._finished: dict[str, Recording] = {}
        self._lock = threading.RLock()
        encoder.warm()

    # -- asking -------------------------------------------------------------

    def current(self, camera_id: str) -> Recording | None:
        """The running recording for a camera, or the last finished one."""
        with self._lock:
            job = self._jobs.get(camera_id)
            if job is not None:
                return job.recording
            return self._finished.get(camera_id)

    def running(self) -> list[Recording]:
        with self._lock:
            return [j.recording for j in self._jobs.values()]

    # -- doing --------------------------------------------------------------

    def start(self, camera_id: str, actor: str) -> Recording:
        """Begin recording. Raises `AlreadyRecording` if one is already running.

        The caller gets the recording back straight away rather than waiting
        for the first frame — the operator pressed a button and needs the
        indicator to change now, and a camera that turns out to be dark reports
        that a moment later through the same object.

        There is deliberately no `fps` argument. The only frame rate a caller
        could pass is the one from engine.yaml, which is the analytics rate,
        and passing it produced slow motion. The recorder measures instead.
        """
        with self._lock:
            if camera_id in self._jobs:
                raise AlreadyRecording(camera_id)
            if free_bytes(self.directory) <= RESERVE_BYTES:
                raise NotEnoughSpace()

            started = datetime.now(timezone.utc)
            recording = Recording(
                id=uuid.uuid4().hex[:12],
                camera_id=camera_id,
                started_at=started,
                started_by=actor,
                # Provisional. Replaced by the measured rate before the file
                # is opened; only survives if the recording ends first.
                fps=FALLBACK_FPS,
            )
            job = _Job(recording=recording)
            job.thread = threading.Thread(
                target=self._run, args=(job,),
                name=f"recorder-{camera_id}", daemon=True,
            )
            self._jobs[camera_id] = job
            job.thread.start()

        log.info("recording %s started on %s by %s",
                 recording.id, camera_id, actor)
        return recording

    def stop(self, camera_id: str, actor: str) -> Recording | None:
        """End a running recording and wait for the file to be closed.

        Waiting matters: returning before the writer has released the file
        would hand back a path that cannot be opened yet, and the operator
        would go looking for it.
        """
        with self._lock:
            job = self._jobs.get(camera_id)
            if job is None:
                return None

        job.stop.set()
        if job.thread is not None:
            job.thread.join(timeout=10.0)

        with self._lock:
            self._jobs.pop(camera_id, None)
            self._finished[camera_id] = job.recording

        log.info("recording %s stopped on %s by %s - %d frames, %s",
                 job.recording.id, camera_id, actor, job.recording.frames,
                 job.recording.path)
        return job.recording

    def pause(self, camera_id: str) -> Recording | None:
        """Hold the recording: frames are dropped, nothing is written."""
        with self._lock:
            job = self._jobs.get(camera_id)
            if job is None:
                return None
            rec = job.recording
            if rec.paused_at is None:
                rec.paused_at = datetime.now(timezone.utc)
            return rec

    def resume(self, camera_id: str) -> Recording | None:
        """Carry on into the same file, with the paused stretch left out."""
        with self._lock:
            job = self._jobs.get(camera_id)
            if job is None:
                return None
            rec = job.recording
            if rec.paused_at is not None:
                rec.paused_seconds += (
                    datetime.now(timezone.utc) - rec.paused_at).total_seconds()
                rec.paused_at = None
            return rec

    def stop_all(self) -> None:
        """Shutdown. An unfinished mp4 is an unplayable one."""
        for camera_id in list(self._jobs):
            self.stop(camera_id, actor="shutdown")

    # -- the thread ---------------------------------------------------------

    def _run(self, job: _Job) -> None:
        recording = job.recording
        writer: cv2.VideoWriter | None = None
        subscription = self.bus.subscribe(recording.camera_id, maxsize=8)

        # Frames held back while the rate is being measured and the file is
        # being opened. They are the opening seconds of the recording, which
        # on an incident is the part that matters, so they are kept rather
        # than discarded.
        pending: list = []
        first_at = None
        written = 0

        # Opening an H.264 writer costs real time — around half a second of
        # encoder initialisation, against a millisecond for mp4v. Done inline
        # that half-second would block this loop, the 8-slot subscription
        # would overflow, and the first frames of the incident would be the
        # ones dropped. So the open runs beside the loop while frames keep
        # landing in `pending`, and is adopted the moment it is done.
        opened: dict = {}
        opener: threading.Thread | None = None

        def open_in_background() -> None:
            opened["writer"] = self._open(recording, pending[0])

        def adopt() -> bool:
            """Take over the opened writer and write what was held back.

            False means the open failed; `_open` already recorded the reason.
            """
            nonlocal writer, first_at, written
            writer = opened.get("writer")
            if writer is None:
                return False
            first_at = pending[0].captured_at
            for held in pending:
                written = self._pace(writer, held, first_at, recording.fps, written)
            pending.clear()
            return True

        last_space_check = 0.0
        try:
            while not job.stop.is_set():
                now_mono = time.monotonic()
                if now_mono - last_space_check >= SPACE_CHECK_SECONDS:
                    last_space_check = now_mono
                    if free_bytes(self.directory) <= RESERVE_BYTES:
                        recording.reason = (
                            "Stopped because the storage is almost full - "
                            "10 GB is always kept free for the system."
                        )
                        break
                if recording.seconds >= self.max_seconds:
                    recording.reason = (
                        f"Stopped automatically after "
                        f"{int(self.max_seconds // 60)} minutes."
                    )
                    break

                if opener is not None and not opener.is_alive():
                    opener = None
                    if not adopt():
                        return  # _open recorded the reason

                frame = subscription.get(timeout=1.0)
                if recording.paused:
                    continue  # held: the frame is dropped, not written
                if frame is None:
                    if (recording.frames == 0 and not pending
                            and recording.seconds >= NO_FRAMES_SECONDS):
                        recording.reason = (
                            "The camera sent no frames, so there was nothing "
                            "to record."
                        )
                        break
                    continue

                recording.frames += 1

                if writer is None:
                    pending.append(frame)
                    if opener is None and "writer" not in opened \
                            and _enough_to_measure(pending):
                        recording.fps = _measured_fps(pending)
                        opener = threading.Thread(
                            target=open_in_background, daemon=True,
                            name=f"recorder-open-{recording.camera_id}",
                        )
                        opener.start()
                    continue

                # The paused stretch is skipped, not filled with a held frame.
                shifted = first_at + timedelta(seconds=recording.paused_seconds)
                written = self._pace(
                    writer, frame, shifted, recording.fps, written)
        except Exception as exc:
            log.exception("recording %s failed", recording.id)
            recording.state = "failed"
            recording.reason = f"Recording failed: {exc}"
        finally:
            self.bus.unsubscribe(subscription)
            # An open still in flight when the recording stops. Its frames are
            # in `pending` and must not be thrown away, so wait for it.
            if opener is not None:
                opener.join()
                if recording.state == "recording":
                    adopt()
            # Stopped before the rate could even be measured. Two frames still
            # make a real recording and it must not be thrown away either.
            if (writer is None and pending and recording.state == "recording"
                    and "writer" not in opened):
                try:
                    recording.fps = _measured_fps(pending)
                    open_in_background()
                    adopt()
                except Exception as exc:  # noqa: BLE001 - reported, not raised
                    log.exception("recording %s could not be written", recording.id)
                    recording.state = "failed"
                    recording.reason = f"Recording failed: {exc}"
            if writer is not None:
                writer.release()
            recording.stopped_at = datetime.now(timezone.utc)
            if recording.state == "recording":
                # No frames means no file, and a "saved" recording with nothing
                # in it is the fake save rule 4 forbids.
                if recording.frames == 0:
                    recording.state = "failed"
                    recording.reason = recording.reason or (
                        "No frames were captured, so no file was written."
                    )
                    recording.path = None
                else:
                    recording.state = "saved"
            with self._lock:
                if self._jobs.get(recording.camera_id) is job:
                    self._jobs.pop(recording.camera_id, None)
                    self._finished[recording.camera_id] = recording

    @staticmethod
    def _pace(writer, frame, first_at: datetime, fps: float, written: int) -> int:
        """Write one frame into the slots its own timestamp says it occupies.

        An mp4 has a single fixed frame rate, so a file's length is entirely
        decided by how many frames went in: play back 60 frames in a file
        stamped "5 per second" and you get twelve seconds of slow motion out of
        two seconds of camera. That was the bug.

        Pacing against `captured_at` makes the length of the file equal the
        length of the recording no matter what the camera actually did - jitter,
        a rate that changes, a stall in the middle. A gap becomes a held frame,
        which is the truth: the camera really did show that image for that long.

        Total frames stay bounded by the ten-minute limit, so a stalled camera
        cannot inflate the file beyond a normal recording.
        """
        elapsed = (frame.captured_at - first_at).total_seconds()
        target = int(max(0.0, elapsed) * fps) + 1
        for _ in range(target - written):
            writer.write(frame.image)
        return max(written, target)

    def _open(self, recording: Recording, frame) -> cv2.VideoWriter | None:
        """Open the file once the first frame has told us its size."""
        try:
            self.directory.mkdir(parents=True, exist_ok=True)
            stamp = self.clock.local(recording.started_at).strftime("%Y%m%d-%H%M%S")
            path = self.directory / f"{recording.camera_id}_{stamp}.mp4"
            writer, chosen = encoder.open_writer(
                path, recording.fps, frame.width, frame.height)
            if writer is None:
                raise OSError(f"could not open {path} for writing")
            if not chosen.plays_in_browser:
                # Loudly, once per recording: this file will not play in the
                # console, and the log should say so before somebody
                # discovers it during an incident.
                log.warning(
                    "recording %s written with %s - this machine has no H.264 "
                    "encoder, so the clip will not play in the browser",
                    recording.id, chosen.label,
                )
        except Exception as exc:
            log.exception("recording %s could not open a file", recording.id)
            recording.state = "failed"
            recording.reason = f"Could not write the file: {exc}"
            return None

        recording.path = path
        return writer


def _enough_to_measure(pending: list) -> bool:
    """Enough frames in hand to say what rate this camera really runs at."""
    if len(pending) >= MEASURE_FRAMES:
        return True
    span = (pending[-1].captured_at - pending[0].captured_at).total_seconds()
    return span >= MEASURE_SECONDS


def _measured_fps(pending: list) -> float:
    """The camera's real rate, from the frames it actually delivered.

    Never a configured number. `fps` in engine.yaml is the analytics rate -
    how often models run - and engine.yaml says so on the line above it. Using
    it as a video frame rate is what produced a twenty-five second file from
    two seconds of webcam.
    """
    if len(pending) < 2:
        return FALLBACK_FPS
    span = (pending[-1].captured_at - pending[0].captured_at).total_seconds()
    if span <= 0:
        return FALLBACK_FPS
    return min(MAX_FPS, max(MIN_FPS, (len(pending) - 1) / span))


class AlreadyRecording(RuntimeError):
    """One recording per camera. Two writers on one stream is not a feature."""

    def __init__(self, camera_id: str) -> None:
        super().__init__(f"{camera_id} is already recording")
        self.camera_id = camera_id


class NotEnoughSpace(RuntimeError):
    def __init__(self) -> None:
        super().__init__(
            "Storage is almost full - 10 GB is always kept free for the "
            "system. Delete old recordings to record again.")
