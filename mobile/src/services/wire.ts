/** What the engine actually sends.
 *
 *  These mirror `engine/vg/api/schemas.py`. They are deliberately NOT the same
 *  as `@/types` — the engine sends numbers, ISO-8601 UTC instants and enums;
 *  `@/types` are the rendered shapes the pages draw. `format.ts` converts one
 *  into the other, which is why the pages never had to change.
 *
 *  Keep this file in sync with the OpenAPI document at /docs. If the two ever
 *  disagree, the engine's document wins. */

/* ---------- primitives ---------- */

export type Severity = 'info' | 'warn' | 'critical';
export type MatchKind = 'face' | 'appearance' | 'none';
export type SourceStatus = 'ok' | 'down' | 'auth';
export type SourceType = 'NVR' | 'DVR' | 'IP camera' | 'RTSP' | 'Webcam';
export type PersonType = 'Student' | 'Staff' | 'Visitor' | 'Child' | 'Adult';
export type ReviewVerdict = 'pending' | 'confirmed' | 'dismissed';
export type BreachStatus = 'open' | 'authorised' | 'resolved';
export type ScheduleMode = 'outside' | 'inside' | 'always';
export type AttendanceStatus = 'on_time' | 'late' | 'absent' | 'excused' | 'unknown';

/** A moment in time.
 *
 *  `utc` is the truth; `tzOffsetMinutes` is the *school's* offset, not the
 *  viewer's. Rendering uses both so a phone abroad still shows the time the
 *  school experienced. */
export interface Instant {
  utc: string;
  tzOffsetMinutes: number;
}

/** An explanation the console says in whichever language is active.
 *
 *  The engine sends the `code` and the facts; every word comes from
 *  `web/src/i18n/`. That is what lets "no exit camera, so cars leaving are not
 *  being counted" appear in Arabic without the engine knowing Arabic exists.
 *
 *  `args` are facts — a camera name, a count — never phrases. The codes are
 *  declared in `engine/vg/api/notes.py` and mirrored as `NoteCode`. */
export interface Note {
  code: string;
  args: Record<string, string | number>;
}

/** Fractions of the frame, origin top-left. Multiply by 100 for the UI. */
export interface Box {
  x: number;
  y: number;
  w: number;
  h: number;
  label?: string | null;
  confidence?: number | null;
  // `plate` is a car, never a person. It is its own kind so that no feature's
  // colouring can reach it and no name can be painted beside it.
  kind: 'person' | 'weapon' | 'object' | 'face' | 'match' | 'plate';
  match: MatchKind;
  severity: Severity;
  /** The appearance identity following this body. Holds across leaving the
   *  frame and across cameras — with or without a face ever being seen. */
  trackId?: string | null;
  /** How wide this plate is, in pixels of the source frame. Plate boxes only.
   *  Display information, not geometry: a fraction cannot say whether a plate
   *  is big enough to read without the capture resolution, which we do not
   *  have. See `plateWidthTone`. */
  plateWidthPx?: number | null;
  /** The watched restricted zones this body's feet are inside right now.
   *  Restricted-zone overlay only. Absent: the overlay does not say. An empty
   *  list: the engine looked, and the body is outside every zone. */
  zoneIds?: string[] | null;
  /** When the body stepped into the first of them, on the frame's own clock
   *  (the same clock as `CameraDetections.at`). */
  enteredAt?: Instant | null;
  /** Face boxes only: found, but too small to name, so nobody was compared
   *  with it. Absent on every other box. */
  tooFar?: boolean | null;
  /** Rooms overlay only: how big the engine measured this body. No name, ever. */
  sizeClass?: SizeClass | null;
}

export interface Point {
  x: number;
  y: number;
}

export interface ZoneOverlay {
  id: string;
  label: string;
  polygon: Point[];
  enabled: boolean;
}

export interface CameraView {
  id: string;
  name: string;
  /** The named place this camera watches. What the live grid partitions by. */
  area: string;
  /** True when faces are the point on this camera — the identity tier. False
   *  is the patrol tier, which recognises far more slowly. */
  faces: boolean;
  offline: boolean;
  capturedAt?: Instant | null;
  /** True when this is the last good frame of a dropped stream. */
  stale: boolean;
  peopleCount?: number | null;
  boxes: Box[];
  zone?: ZoneOverlay | null;
  countLine?: number | null;
  snapshotUrl?: string | null;
  streamUrl?: string | null;
  /** Why it is offline, when it is. */
  offlineReason?: OfflineReason | null;
  /** Beyond the Free plan's camera places: up, but no detection (spec 028). */
  overLimit?: boolean;
}

export type OfflineReason = 'down' | 'auth' | 'disabled';

/** Everything that changes frame to frame, in one payload.
 *
 *  Boxes and headcount travel together because they come from the same
 *  inference pass — split across two polls they could disagree by a frame. */
export interface CameraDetections {
  cameraId: string;
  at?: Instant | null;
  boxes: Box[];
  /** null means nothing measured this camera — not zero. */
  peopleCount?: number | null;
  inferenceMs?: number | null;
}

/** A number plus what kind of number it is, so the UI can format it. */
export interface Metric {
  key: string;
  label: string;
  value?: number | null;
  unit: 'count' | 'percent' | 'seconds' | 'ratio' | 'text';
  text?: string | null;
  total?: number | null;
  severity: Severity;
}

export interface Clip {
  id: string;
  url: string;
  thumbnailUrl?: string | null;
  durationSeconds: number;
  startsAt: Instant;
}

export interface PersonRef {
  id?: string | null;
  name?: string | null;
  type?: PersonType | null;
  match: MatchKind;
  confidence?: number | null;
}

/* ---------- intrusion ---------- */

export interface Schedule {
  mode: ScheduleMode;
  days: string[];
  start?: string | null;
  end?: string | null;
}

export type ZoneStatus =
  | 'personInZone'
  | 'clear'
  | 'paused'
  | 'outsideHours'
  | 'cameraOffline'
  | 'detectorStopped';

/** When an area is watched. Zone: always | outsideWorking | custom.
 *  Station: working | custom. `from`/`to` are "HH:MM", only for custom. */
export interface WatchedHours {
  mode: 'always' | 'outsideWorking' | 'working' | 'custom';
  from?: string | null;
  to?: string | null;
}

export interface Zone {
  id: string;
  name: string;
  cameraId: string;
  /** Retired: always `{mode: 'always', days: []}`. Kept so the phone parses. */
  schedule: Schedule;
  enabled: boolean;
  polygon: Point[];
  breachesToday: number;
  // Everything below is additive (spec 025); an older engine omits it.
  status?: ZoneStatus | null;
  inZoneNow?: number | null;
  watched?: WatchedHours | null;
  alertAfterSeconds?: number;
  notifyInApp?: boolean;
  notifyEmail?: boolean;
  pausedBy?: string | null;
  pausedAt?: Instant | null;
  importNote?: string | null;
  deletedAt?: Instant | null;
}

export interface ZoneBody {
  name: string;
  cameraId: string;
  polygon: Point[];
  watched: WatchedHours;
  alertAfterSeconds?: number;
  notifyInApp?: boolean;
  notifyEmail?: boolean;
}

export type StationState = 'on' | 'away' | 'absent' | 'notStarted' | 'closed' | 'unknown';

export interface TimelineSegment {
  state: 'on' | 'away' | 'absent' | 'notWatched';
  from: Instant;
  to: Instant;
}

export interface Station {
  id: string;
  name: string;
  cameraId: string;
  cameraName: string;
  polygon: Point[];
  watched: WatchedHours;
  assigneeId?: string | null;
  /** Admin only. IT gets the id and nothing else. */
  assigneeName?: string | null;
  assigneeMissing: boolean;
  limitMinutes: number;
  notifyInApp: boolean;
  notifyEmail: boolean;
  faceCheck: 'anyone' | 'face' | 'facesTooSmall' | 'noPhoto';
  facePx?: number | null;
  state: StationState;
  stateSince?: Instant | null;
  unknownReason?: 'cameraOffline' | 'detectorStopped' | 'notRunning' | null;
  presentNotRecognised: boolean;
  /** Just (re)started, nothing confirmed yet: "Checking", not "Away". */
  confirming?: boolean;
  /** Seconds in `state`, on the engine's clock when this answer was built. */
  stateSeconds?: number | null;
  opensAt?: string | null;
  /** null when the station log could not be read: not measured, never 0. */
  workSeconds: number | null;
  absentSeconds: number | null;
  notWatchedSeconds: number | null;
  rate: number | null;
  timeline: TimelineSegment[];
  unacknowledgedAlert?: { eventId: string; at: Instant } | null;
  deletedAt?: Instant | null;
}

export interface StationEvent {
  id: string;
  at: Instant;
  kind: 'atStation' | 'leftStation' | 'absenceAlert' | 'acknowledged';
  limitMinutes?: number | null;
  byWho?: string | null;
}

export interface StationDetail extends Station {
  events: StationEvent[];
}

export interface StationBody {
  name: string;
  cameraId: string;
  polygon: Point[];
  watched: WatchedHours;
  assigneeId?: string | null;
  limitMinutes: number;
  notifyInApp?: boolean;
  notifyEmail?: boolean;
}

export interface FaceReach {
  facePx: number | null;
  needed: number;
}

export interface Breach {
  id: string;
  zoneId: string;
  zoneName: string;
  cameraId: string;
  cameraName: string;
  at: Instant;
  subject: PersonRef;
  status: BreachStatus;
  severity: Severity;
  confidence: number;
  dwellSeconds: number;
  clip?: Clip | null;
  modelVersion?: string | null;
  /** Peak people seen during the scene. Optional so an older engine still
   *  parses; it defaults to 1 there, which is what "somebody was seen" means. */
  people?: number;
  /** none | recording | saved | replaced | failed. Only `saved` has a file. */
  clipState?: string;
  /** Why there is no playable clip. Null when there is one. */
  clipReason?: string | null;
  /** nobody | limit | switched_off | shutdown | hours; null while running. */
  endReason?: string | null;
}

/* ---------- weapons ---------- */

export interface WeaponDetection {
  id: string;
  at: Instant;
  cameraId: string;
  cameraName: string;
  location: string;
  item: string;
  confidence: number;
  severity: Severity;
  verdict: ReviewVerdict;
  reviewedBy?: string | null;
  reviewedAt?: Instant | null;
  dismissalReason?: string | null;
  box?: Box | null;
  clip?: Clip | null;
  modelVersion?: string | null;
  /** null means the knife is still in view; `seconds` is then counting up. */
  endedAt?: Instant | null;
  seconds?: number;
  clipState?: string;
  clipReason?: string | null;
  endReason?: string | null;
}

/* ---------- attendance ---------- */

export interface AttendanceRecord {
  person: PersonRef;
  status: AttendanceStatus;
  seenAt?: Instant | null;
  cameraId?: string | null;
  location?: string | null;
  minutesLate?: number | null;
  /** The specific group they are filed in, if any. */
  group?: string | null;
  /** Their last sighting that day, which may be long after the arrival. */
  lastSeenAt?: Instant | null;
}

export interface AttendanceDay {
  date: string;
  status: AttendanceStatus;
  seenAt?: Instant | null;
  location?: string | null;
  minutesLate?: number | null;
}

export interface AttendanceResult {
  mode: 'group' | 'person';
  date: string;
  subject: string;
  expected: number;
  present: number;
  late: number;
  absent: number;
  metrics: Metric[];
  records: AttendanceRecord[];
  days: AttendanceDay[];
  /** Group mode: the doorway cameras only, offline ones kept. */
  cameras: CameraView[];
  /** Did not come, and a person has accounted for it. `expected = present + absent + excused`. */
  excused: number;
  /** False for a past day nothing was recorded on: its zeroes are not figures. */
  recorded: boolean;
  /** Cameras that identify people but are not doorways. */
  recognitionElsewhere: number;
}

/* ---------- counting ---------- */

export interface CountBarPart {
  name: string;
  value: number;
  live: boolean;
}

export interface CountBar {
  label: string;
  value: number;
  at?: Instant | null;
  /** Per-area split of this bucket. A bar with one number and no area attached
   *  is unreadable on a site with six places. */
  parts: CountBarPart[];
}

export interface CountArea {
  id: string;
  name: string;
  count: number;
  capacity: number;
  x: number;
  y: number;
  w: number;
  h: number;
  severity: Severity;
  /** True when a camera measured this. False means no camera watches the
   *  area, and the page has to say so rather than let it pass as real. */
  live: boolean;
}

export interface CountResult {
  place: string;
  count: number;
  capacity?: number | null;
  measuredAt: Instant;
  deduplicated: boolean;
  metrics: Metric[];
  bars: CountBar[];
  barsTitle?: string | null;
  areas: CountArea[];
  cameras: CameraView[];
}

/* ---------- a job that runs and finishes ---------- */

export interface SearchJob {
  id: string;
  /** `stopped` is a finished search that was cut short by hand or replaced by
   *  a newer one. It keeps its hits - stopping is not undoing. */
  state: 'queued' | 'running' | 'done' | 'stopped' | 'failed';
  progress: number;
  submittedAt: Instant;
  /** Always 0. Nothing is recorded, so there are no clips to have searched. */
  clipsSearched: number;
  clipsTotal: number;
  error?: string | null;
}

/* ---------- track ---------- */

export interface TrackStop {
  at: Instant;
  until?: Instant | null;
  cameraId: string;
  cameraName: string;
  place: string;
  match: MatchKind;
  confidence: number;
  clip?: Clip | null;
}

export interface TrackResult {
  subject: PersonRef;
  date: string;
  /** Receipt proving the audit row was written before this was returned. */
  auditId: string;
  sightings: number;
  firstSeen?: Instant | null;
  lastSeen?: Instant | null;
  metrics: Metric[];
  path: TrackStop[];
  cameras: CameraView[];
}

/* ---------- system ---------- */

export interface Recorder {
  id: string;
  name: string;
  cameras: number;
  online: boolean;
  ip?: string | null;
}

/** What one feature worker is costing right now.
 *
 *  There is deliberately no per-worker processor share. Workers are threads
 *  inside one engine process, so the operating system has no per-worker
 *  number to give and inventing one would be a fabricated measurement. What
 *  identifies the expensive worker is its inference time, queue and drops. */
export interface WorkerLoad {
  name: string;
  cameras: number;
  framesProcessed: number;
  lastInferenceMs: number;
  queueDepth: number;
  queueMax: number;
  framesDropped: number;
  /** Behind, not merely busy. Absent when a counter could not be read —
   *  `false` would read as "keeping up", which is a claim. */
  behind?: boolean | null;
}

export interface PipelineStage {
  key: string;
  name: string;
  detail: string;
  healthy: boolean;
  severity: Severity;
  restartable: boolean;
  modelVersion?: string | null;
  /** Only the `workers` stage fills this. Empty everywhere else. */
  workers?: WorkerLoad[];
}

/** Where a page's data came from. There is no fourth answer.
 *
 *  'live' is measured. 'unavailable' is an honest refusal and always carries a
 *  reason. There is no invented state: nothing in VG is ever made up. */
export type DataState = 'live' | 'unavailable';

export interface Recording {
  id: string;
  cameraId: string;
  cameraName?: string | null;
  state: 'recording' | 'saved' | 'failed';
  startedAt: Instant;
  stoppedAt?: Instant | null;
  seconds: number;
  frames: number;
  /** Where it landed. null while running, and null when it failed — a path to
   *  a file that was never written is exactly the fake save rule 4 forbids. */
  file?: string | null;
  /** Why it stopped by itself, or why it failed. null after a plain stop. */
  reason?: string | null;
  maxSeconds: number;
  paused?: boolean;
}

export interface RecordingResult {
  ok: boolean;
  recording?: Recording | null;
  reason?: string | null;
}

export interface Capability {
  key: string;
  name: string;
  state: DataState;
  /** Why, in the operator's words. Set whenever state is not 'live'. */
  reason?: string | null;
}

/** What one running worker asks of the machine, every second.
 *
 *  `framesPerSecond` x `msPerFrame`. Both halves are honest on their own —
 *  the rate is the one the loop actually uses, the cost is what a frame last
 *  took on this machine — but the product is a projection, not a reading.
 *
 *  `measured` is why this exists rather than a table of constants. True means
 *  the cost was timed here, on this hardware. False means it is carried in
 *  from an earlier run because this worker has not analysed a frame yet. */
export interface CapacityRow {
  name: string;
  /** 'gpu' or 'cpu'. Absent when the worker did not say which — it is then
   *  left out of both totals rather than guessed into one. */
  pool?: string | null;
  /** What the model actually reported: 'cuda:0', 'cpu'. */
  device?: string | null;
  cameras: number;
  /** The SUM of this worker's cameras' own rates. Absent for a worker whose
   *  rate nothing fixes — see `onDemand`. */
  framesPerSecond?: number | null;
  msPerFrame: number;
  measured: boolean;
  msPerSecond?: number | null;
  /** Runs only while somebody is looking at the tile. Contributes nothing to
   *  the totals because its cost is not fixed by any setting. */
  onDemand?: boolean;
  /** The one person detection that counting, intrusion, track and knife
   *  detection all read. Costed once, here; every reader's own row has it
   *  subtracted. */
  shared?: boolean;
  /** MEASURED: what this worker really spent per second over the window,
   *  and the frames it got through. `msPerSecond` is the projection. */
  busyMsPerSecond?: number;
  analysedPerSecond?: number;
}

/** How full this machine is, as arithmetic over what is configured.
 *
 *  Two budgets, never one number: face recognition is OpenCV with no CUDA
 *  path, so it does not compete with the person detector for the same
 *  milliseconds, and adding the two would produce a percentage of nothing.
 *
 *  A projection of what the configuration ASKS FOR — not a reading of what
 *  the machine is doing. `gpuPercent` beside it is the measurement, and
 *  `WorkerLoad.behind` is what says the engine has actually fallen behind. */
export interface Capacity {
  gpuMsPerSecond: number;
  gpuBudgetMs: number;
  cpuMsPerSecond: number;
  cpuBudgetMs: number;
  cores: number;
  unplacedMsPerSecond?: number;
  allMeasured?: boolean;
  /** MEASURED totals per pool over the last `windowSeconds`. */
  gpuBusyMsPerSecond?: number;
  cpuBusyMsPerSecond?: number;
  unplacedBusyMsPerSecond?: number;
  windowSeconds?: number;
  rows: CapacityRow[];
}

/** The relay link, from `/system/health` (spec 020). Absent or null on an
 *  engine that does not send it: that is "unknown", never "not set up". */
export interface RemoteHealth {
  state: 'not_set_up' | 'connected' | 'not_connected';
  reason: string | null;
  checkedAt: Instant | null;
  /** Bytes through the relay since the site's midnight, and today's allowance. */
  bytesToday: number;
  budgetBytes: number;
}

export interface SystemHealth {
  camerasOnline: number;
  /** Cameras that are switched on. A disabled camera is neither here nor
   *  offline — it is off, on purpose, and counted in `camerasDisabled`. */
  camerasTotal: number;
  camerasDisabled?: number;
  recordersOnline: number;
  recordersTotal: number;
  severity: Severity;
  /** Whole-device graphics-card utilisation from the driver. A measurement —
   *  the capacity projection's GPU bar is checked against it. null when
   *  there is no NVIDIA driver to ask; never 0. */
  gpuPercent?: number | null;
  gpuMemoryUsedMb?: number | null;
  gpuMemoryTotalMb?: number | null;
  /** This process, as a sum over cores — can exceed 100. */
  cpuPercent?: number | null;
  /** The whole machine, 0–100, every program. What the CPU bar draws. */
  cpuMachinePercent?: number | null;
  storagePercent?: number | null;
  /** System memory in MB. On a board where the processor and the graphics
   *  share one pool this is the only memory reading there is. */
  memoryUsedMb?: number | null;
  memoryTotalMb?: number | null;
  uptimeSeconds?: number | null;
  remote?: RemoteHealth | null;
  /** Which kind of machine this engine runs on. Absent on an older engine;
   *  null when the engine does not say. Never worked out from the address. */
  engineHost?: 'jetson' | 'pc' | null;
  metrics: Metric[];
  /** Absent rather than empty when nothing is running — "no workers" and
   *  "workers costing nothing" are different answers. */
  capacity?: Capacity | null;
  recorders: Recorder[];
  pipeline: PipelineStage[];
  cameras: CameraView[];
}

export interface CameraSource {
  id: string;
  name: string;
  type: SourceType;
  ip: string;
  channels: number;
  status: SourceStatus;
  area?: string | null;
  lastError?: string | null;
  features: string[];
  faces: boolean;
  enabled: boolean;
  gate?: number | null;
  direction?: string | null;
  fps: number;
  rotate: number;
  fromConfig: boolean;
  /** Beyond the Free plan's camera places: up, but no detection (spec 028). */
  overLimit?: boolean;
  /** An arrival door or a pickup door; null when the camera has not been given
   *  one, and then it does no pickup work (spec 038 slice 3). */
  doorKind?: DoorKind | null;
  /** Only in the answer to adding a camera: the chosen features that are not
   *  running, and why. A listing sends an empty list. */
  featureNotes?: FeatureNote[];
}

export interface FeatureNote {
  feature: string;
  running: boolean;
  reason?: string | null;
}

export interface AddCameraOutcome {
  index: number;
  ok: boolean;
  id?: string | null;
  source: string;
  error?: string | null;
}

export interface EditCameraResult {
  camera: CameraSource;
  shadowsConfig: boolean;
  restarted: boolean;
  featureNotes: FeatureNote[];
}

export interface ScanResult {
  available: boolean;
  reason?: string | null;
  devices: FoundDevice[];
}

export interface FoundDevice {
  name: string;
  ip: string;
  channels: number;
  type: SourceType;
  duplicate: boolean;
  added: boolean;
}

export interface DvrChannel {
  channel: string;
  name: string;
  enabled: boolean;
  resolution?: string | null;
  source: string;
  checked: boolean;
  status: SourceStatus;
  latencyMs?: number | null;
  error?: string | null;
}

export interface DvrConnectResult {
  reachable: boolean;
  reason?: string | null;
  checked: number;
  sourceId?: string | null;
  channels: DvrChannel[];
  status: SourceStatus;
}

export interface TestConnectionResult {
  ok: boolean;
  status: SourceStatus;
  camera?: CameraView | null;
  error?: string | null;
  latencyMs?: number | null;
}

/* ---------- directory ---------- */

export interface DirectoryPerson {
  id: string;
  name: string;
  type: PersonType;
  group?: string | null;
  detail?: string | null;
  guardianName?: string | null;
  guardianRelation?: string | null;
  guardianPhone?: string | null;
  photoOnFile: boolean;
  attendanceToday?: AttendanceStatus | null;
  /** How many faces are on file. `photoOnFile` says whether they can be
   *  recognised at all; this says from how many photos. */
  photos?: number;
  enrolledAt?: Instant | null;
  /** Null means never sighted. The page says so in words, never a dash. */
  lastSeen?: Instant | null;
  /** The camera's display name, already resolved by the engine. */
  lastCamera?: string | null;
}

export interface GroupSummary {
  name: string;
  people: number;
  classes?: number | null;
  /** null when nothing is recording attendance. Zero would mean empty. */
  here: number | null;
  /** Arrived over expected across the recorded working days of the last 30,
   *  0..1. null is "no data", never 0%. */
  attendance30d?: number | null;
  /** How many recorded working days that figure rests on. */
  recordedDays?: number;
}

export interface GroupDetail {
  summary: GroupSummary;
  roster: AttendanceRecord[];
}

export interface AttendanceTrend {
  date: string;
  label: string;
  presentRatio: number;
  /** Present is binary for one person on one day; this is what tells a late
   *  morning apart from an on-time one. */
  status: AttendanceStatus;
}

export interface AttendanceFlag {
  date: string;
  detail: string;
  kind: string;
  severity: Severity;
}

export interface PersonHistory {
  person: DirectoryPerson;
  periodLabel: string;
  presentDays: number;
  totalDays: number;
  metrics: Metric[];
  trend: AttendanceTrend[];
  flags: AttendanceFlag[];
}

export interface User {
  id: string;
  name: string;
  email: string;
  role: 'admin' | 'it';
  lastActive?: Instant | null;
}

/** `POST /users`. Manager only; the engine writes the audit entry first. */
export interface UserCreate {
  email: string;
  name: string;
  role: 'admin' | 'it';
  password: string;
}

export interface TimesheetDay {
  date: string;
  status: 'onTime' | 'late' | 'absent' | 'excused' | 'notRecorded';
  firstSeen?: Instant | null;
  lastSeen?: Instant | null;
}

export interface TimesheetPerson {
  personId: string;
  name: string;
  group: string;
  days: TimesheetDay[];
  seenHours: number;
  late: number;
  absent: number;
  excused: number;
}

/** `GET /attendance/timesheet`. Seen hours are first to last sighting. */
export interface Timesheet {
  from: string;
  to: string;
  workingDays: string[];
  people: TimesheetPerson[];
}

/* ---------- home / live ---------- */

/** One open item on Home. On the live engine `title` is the subject (a camera
 *  or a plate), `detail` is empty, and `note` says what happened, worded here. */
export interface AttentionItem {
  id: string;
  kind: 'weapon' | 'intrusion' | 'vehicles' | 'camera' | 'attendance' | 'station' | 'room' | 'pickup' | 'system';
  at: Instant;
  severity: Severity;
  title: string;
  detail: string;
  target: string;
  targetId?: string | null;
  acknowledged: boolean;
  clip?: Clip | null;
  note?: Note | null;
}

export interface LiveEvent {
  type:
    | 'weapon.detected'
    | 'weapon.reviewed'
    | 'intrusion.breach'
    | 'camera.status'
    | 'count.updated'
    | 'system.health';
  at: Instant;
  attention?: AttentionItem | null;
  breach?: Breach | null;
  weapon?: WeaponDetection | null;
  camera?: CameraView | null;
  health?: SystemHealth | null;
}

/* ---------- settings ---------- */

export interface SchoolProfile {
  name: string;
  hoursFrom: string;
  hoursTo: string;
  termFrom: string;
  termTo: string;
  lateCutoff: string;
  timezone: string;
  /** Python weekday numbers (Monday is 0, Sunday is 6) the site works on. */
  workingDays: number[];
  /** The IANA time zones Settings offers; `timezone` is always among them. */
  timezoneChoices: string[];
  /** How long alert clips and gate pictures are kept, and the choices. */
  clipRetentionDays: number;
  clipRetentionChoices: number[];
  /** The disk the clips are written to. Absent when it could not be read -
   *  never 0, which would read as an empty disk. */
  diskUsedBytes?: number | null;
  diskTotalBytes?: number | null;
  /** Alert emails wait during quiet hours (not restricted zones or
   *  blacklisted cars), and the same alert from one camera goes at most once
   *  per `repeatMinutes`. */
  quietOn: boolean;
  quietFrom: string;
  quietTo: string;
  repeatMinutes: number;
  repeatChoices: number[];
  /** The windows each kind of door is watched in, "HH:MM", and how many days an
   *  unknown face's picture is kept (spec 038 slice 3). Absent when the engine
   *  does not send them: Settings then draws no row for them. */
  arrivalWindow?: { from: string; to: string } | null;
  pickupWindow?: { from: string; to: string } | null;
  unknownPictureDays?: number;
  unknownPictureChoices?: number[];
  /** When the daily and the weekly report are ready, "HH:MM" (slice 5). Absent
   *  when the engine does not send them: Settings then draws no row for them. */
  dailyReportTime?: string;
  weeklyReportTime?: string;
  /** Children per teacher a new room starts with (Settings > General). */
  defaultTargetRatio?: number;
  /** Which messages to parents are on (Settings > Parents). */
  parentMsgArrived?: boolean;
  parentMsgPickedUp?: boolean;
  parentMsgNewAtPickup?: boolean;
  parentMsgLatePickup?: boolean;
  parentMsgNotArrived?: boolean;
  parentMsgDaySummary?: boolean;
}

/** `PATCH /settings/site`. Every field is optional; only what is sent changes.
 *  The engine refuses an invalid set with a 422 and a plain reason. */
export interface SiteSettingsUpdate {
  name?: string;
  hoursFrom?: string;
  hoursTo?: string;
  lateCutoff?: string;
  termFrom?: string;
  termTo?: string;
  workingDays?: number[];
  timezone?: string;
  clipRetentionDays?: number;
  quietOn?: boolean;
  quietFrom?: string;
  quietTo?: string;
  repeatMinutes?: number;
  /** Both ends travel together: the engine checks them as one window. */
  arrivalWindow?: { from: string; to: string };
  pickupWindow?: { from: string; to: string };
  unknownPictureDays?: number;
  dailyReportTime?: string;
  weeklyReportTime?: string;
  defaultTargetRatio?: number;
  parentMsgArrived?: boolean;
  parentMsgPickedUp?: boolean;
  parentMsgNewAtPickup?: boolean;
  parentMsgLatePickup?: boolean;
  parentMsgNotArrived?: boolean;
  parentMsgDaySummary?: boolean;
}

/** A mother or father linked to a child, for Settings > Parents (admin only). */
export interface Parent {
  id: string;
  name: string;
  relation: 'mother' | 'father';
  children: { name: string; room?: string | null; roomId?: string | null }[];
  /** "+" and digits. Absent for a parent without a number. */
  number?: string | null;
  language: 'en' | 'ar';
  receiving: boolean;
}

export interface ParentList {
  /** Parents with a number: the list on the page. */
  parents: Parent[];
  /** Parents without one: the choices in the Add number form. */
  withoutNumber: Parent[];
}

/* ---------- alert delivery (spec 013) ----------
 *
 * Facts and enums only. The console words every state; the engine writes
 * sentences only for the messages themselves, which never cross this API. */

export type AlertKind =
  | 'weapon' | 'intrusion' | 'vehicles' | 'camera' | 'attendance' | 'station'
  | 'roomAlone' | 'roomUnconfirmed' | 'roomRatio' | 'pickupNotAllowed' | 'pickupNotSure'
  | 'report';
export type AlertChannel = 'email' | 'push';
export type AlertLanguage = 'en' | 'ar';
export type DeliveryOutcome = 'queued' | 'sent' | 'failed' | 'skipped';
export type DeliveryReason =
  | 'no_recipients'
  | 'provider_missing'
  | 'recipient_off'
  /** A person turned this alert off for their own phones (My notifications). */
  | 'recipient_muted'
  | 'engine_down_at_noon'
  /** A daily or weekly report notice the box could not send before midnight. */
  | 'reportMissed'
  | 'attendance_unavailable'
  | 'queue_full'
  | 'engine_stopped'
  | 'provider_refused'
  | 'timeout'
  | 'unreachable'
  /** The same alert from the same camera, inside the repeat window. */
  | 'repeat'
  // Spec 020, phone notifications: the push service forgot the phone, or the
  // phone's account is disabled.
  | 'device_gone'
  | 'account_disabled';

/** One kind of alert and its channels. `inApp` is null where Home has no item
 *  for the kind (the noon report). The `vehicle*` switches exist only on the
 *  vehicles rule and decide which gate alerts count on every channel. */
export interface AlertRule {
  kind: AlertKind;
  inApp: boolean | null;
  email: boolean;
  /** A notification on every registered phone that is switched on (spec 020). */
  push: boolean;
  vehicleBlacklist: boolean | null;
  vehicleUnknown: boolean | null;
  vehicleExpired: boolean | null;
}

/** A partial change: a flag left out is left as it is. */
export interface AlertRuleUpdate {
  inApp?: boolean;
  email?: boolean;
  push?: boolean;
  vehicleBlacklist?: boolean;
  vehicleUnknown?: boolean;
  vehicleExpired?: boolean;
}

/** What a phone subscribes with, or why notifications are not set up (spec 020). */
export interface PushKey {
  available: boolean;
  publicKey?: string | null;
  reason?: string | null;
}

/** This phone's subscription, as the browser gave it. */
export interface PushSubscriptionBody {
  endpoint: string;
  keys: { p256dh: string; auth: string };
  label: string;
}

/** One of my phones. `enabled` is the administrator's switch for it. */
export interface PushDevice {
  id: string;
  label: string;
  enabled: boolean;
  createdAt: Instant;
  lastSentAt?: Instant | null;
  lastError?: string | null;
}

export interface Recipient {
  id: string;
  channel: AlertChannel;
  destination: string;
  name: string;
  language: AlertLanguage;
  enabled: boolean;
  createdAt: Instant;
}

export interface RecipientCreate {
  channel: AlertChannel;
  destination: string;
  name: string;
  language?: AlertLanguage;
  enabled?: boolean;
}

export interface RecipientUpdate {
  destination?: string;
  name?: string;
  language?: AlertLanguage;
  enabled?: boolean;
}

/** Whether a channel can send. `missing` names the .env variables - never
 *  their values. */
export interface ChannelStatus {
  channel: AlertChannel;
  configured: boolean;
  missing: string[];
}

/** A rule has this channel on and nobody enabled receives on it. */
export interface Unreached {
  kind: AlertKind;
  channel: AlertChannel;
}

export interface ReportStatus {
  time: string;
  state: 'scheduled' | 'no_term_dates' | 'before_term' | 'after_term';
  termFrom: string;
  termTo: string;
}

export interface AlertSettings {
  sending: 'running' | 'off' | 'failed';
  sendingError?: string | null;
  rules: AlertRule[];
  recipients: Recipient[];
  channels: ChannelStatus[];
  unreached: Unreached[];
  report: ReportStatus;
  /** How long a camera must show no picture before it is a message. */
  cameraOfflineMinutes: number;
  consoleUrlSet: boolean;
  arabicReviewed: boolean;
}

/** One attempt. `sent` means the courier accepted it - never "delivered". */
export interface DeliveryRow {
  id: string;
  at: Instant;
  kind: AlertKind | 'test';
  channel?: AlertChannel | null;
  /** Which recipient, so the history can be filtered by person (spec 029). */
  recipientId?: string | null;
  recipientName?: string | null;
  outcome: DeliveryOutcome;
  reason?: DeliveryReason | null;
  providerReason?: string | null;
  providerId?: string | null;
  attempts: number;
}

export interface DeliveryRecipientCount {
  /** null: rows that name nobody. */
  id: string | null;
  name?: string | null;
  count: number;
}

export interface DeliveryLog {
  available: boolean;
  reason?: string | null;
  rows: DeliveryRow[];
  /** Spec 029. Rows matching the filters, hidden rows excluded. The page's
   *  "N left" is this minus what it shows - never the length of an array. */
  total?: number;
  /** For the recipient filter alone: every outcome with its count. */
  outcomes?: Partial<Record<DeliveryOutcome, number>>;
  /** For the outcome filter alone. */
  recipients?: DeliveryRecipientCount[];
  /** The engine's own retention, so the page never states a wrong number. */
  keepDays?: number | null;
}

export interface DeliveriesDeleted {
  deleted: string[];
}

export interface DeliveriesRestored {
  restored: string[];
}

/** What the app chrome needs before any page loads.
 *
 *  `today` is the SCHOOL's date, decided by the engine — a device with a wrong
 *  clock must not choose which day an attendance register belongs to. */
export interface SiteInfo {
  name: string;
  today: string;
  timezone: string;
  tzOffsetMinutes: number;
  camerasOnline: number;
  camerasTotal: number;
  places: string[];
  areas: string[];
  /** How long recorded clips are kept, from the engine's configuration.
   *  A page that states a retention period must read this rather than
   *  print a number, or it promises something the engine may not do. */
  clipRetentionDays?: number;
}

export interface Problem {
  error: string;
  detail?: string | null;
  retryable: boolean;
}

/* ---------- live tracking ---------- */

/* ---------- sweeping a window ----------
 *
 *  The expensive question, and the only one that states its cost before it
 *  runs. `allowed: false` always carries the reason in words — either the
 *  arithmetic says it is over budget, or nobody has measured this machine. */

export interface SweepRequest {
  /** Empty for a stranger search: nobody has a name to look for. */
  person: string;
  start: string;
  end: string;
  cameraIds?: string[];
  areas?: string[];
}

export interface SweepEstimate {
  seconds: number;
  cameraHours: number;
  cameras: number;
  allowed: boolean;
  reason?: string | null;
  measuredAt?: Instant | null;
}

export interface SweepHit {
  cameraId: string;
  cameraName: string;
  place: string;
  at: Instant;
  until: Instant;
  matches: number;
  score: number;
  facePx: number;
  /** face = a face was recognised. appearance = only the body matched, which
   *  says the same body moved and never who it is. */
  match: MatchKind;
}

export interface SweepJob {
  job: SearchJob;
  cameras: string[];
  hits: SweepHit[];
  segmentsDone: number;
  segmentsTotal: number;
  /** How many pieces had no recorded video behind them. A sweep that examined
   *  nothing must never be read as having found nobody. */
  segmentsMissing: number;
  estimateSeconds?: number | null;
}

/* ---------- the video behind a stop ----------
 *
 *  A leg is fetched and processed in pieces. `chunkUrls` grows while the job
 *  runs, and the player starts on the first rather than waiting for the last.
 *  The URLs are same-origin paths because a `<video src>` cannot send an
 *  Authorization header. */

export interface LegRequest {
  cameraId: string;
  /** ISO-8601 UTC. */
  start: string;
  end: string;
  personId?: string | null;
  descriptorOf?: { jobId: string; chunk: number; x: number; y: number } | null;
}

export interface LegJob {
  job: SearchJob;
  cameraId: string;
  cameraName: string;
  place: string;
  start: Instant;
  seconds: number;
  chunksReady: number;
  chunksTotal: number;
  /** Pieces the archive holds no video for. A stop starts when somebody was
   *  recognised and a recording starts when somebody pressed a button, so a
   *  gap at the front is ordinary. */
  chunksMissing: number;
  /** The archive's own words about the gap, naming what it does hold. */
  gapReason?: string | null;
  chunkUrls: string[];
  nextPrefetched?: string | null;
  /** From what was measured on this machine. null means nobody has measured
   *  it, and the page says the wait is unknown rather than inventing one. */
  estimateSeconds?: number | null;
}

/* ---------- the path behind somebody ----------
 *
 *  Two layers, never merged, because they answer different questions:
 *
 *    anchors     a face was recognised well enough, and often enough, to
 *                claim it. Evidence about IDENTITY.
 *    appearance  the same body was seen again. Evidence about CONTINUITY
 *                only — clothing cannot say which person somebody is, so
 *                nothing in that layer is ever named. */

export interface PathAnchor {
  cameraId: string;
  cameraName: string;
  place: string;
  at: Instant;
  until: Instant;
  /** Separate looks, not frames. */
  matches: number;
  score: number;
  facePx: number;
}

/** Which cameras could put a name on a body while a path was built.
 *
 *  A FACT the engine sends; the sentence is built in `format.ts`. 'identity'
 *  means the patrol tier is off, so only doorway cameras ran a recogniser and
 *  a corridor sighting is a body with no name. */
export type NameSource = 'all' | 'identity';

export interface PathSkeleton {
  subject: PersonRef;
  date: string;
  /** Written before this answer was returned, never after. */
  auditId: string;
  anchors: PathAnchor[];
  appearance: TrackStop[];
  cameras: CameraView[];
  /** Absent on older engines, which always ran both tiers. */
  namesFrom?: NameSource;
}

/* ---------- following one person, live ----------
 *
 *  The engine holds the session and advances it on the frames it is already
 *  processing, so a timer runs out and a track is lost whether or not this
 *  page is open. Closing the tab cannot leave a camera recording. */

export interface FollowRequest {
  cameraId: string;
  /** Fractions of the frame, never pixels. */
  x: number;
  y: number;
}

export interface TrailHop {
  cameraId: string;
  cameraName: string;
  place: string;
  at: Instant;
}

export interface FollowRecording {
  state: 'recording' | 'stopped';
  /** manual | timer | track lost, once it has stopped. */
  reason?: string | null;
  timerSecondsLeft?: number | null;
  segments: Recording[];
}

/** `name` appears only after a face has been recognised well enough, several
 *  times, to claim it — and it goes the moment the track does. It is an
 *  annotation on this body in these frames, never a binding that outlives
 *  them. */
export interface FollowView {
  stableId: string;
  cameraId: string;
  cameraName: string;
  place: string;
  since: Instant;
  personId?: string | null;
  name?: string | null;
  match: MatchKind;
  trail: TrailHop[];
  recording?: FollowRecording | null;
  endedReason?: string | null;
}

export interface TrackedIdentity {
  stableId: string;
  cameraId: string;
  cameraName: string;
  at: Instant;
  box: Box;
  personId?: string | null;
  name?: string | null;
  match: MatchKind;
}

export interface LiveTracking {
  running: boolean;
  reason?: string | null;
  cameras: string[];
  identities: TrackedIdentity[];
}

/* ---------- enrolment ----------
 *
 *  No image data crosses this boundary in either direction beyond the upload
 *  itself. The browser keeps its own thumbnails; the engine embeds the photo,
 *  returns an assessment, and drops the pixels. The gallery stores 128-number
 *  vectors and never images — a vector cannot be turned back into a
 *  photograph, which is what limits the exposure of children's biometric data. */

export interface EnrolmentPhoto {
  id: string;
  usable: boolean;
  /** 0-100, from face size and detector confidence. */
  score: number;
  facePixels: number;
  confidence: number;
  /** Cosine similarity against this person's other staged photos. High is bad:
   *  the same pose again adds nothing to recognition. */
  similarity: number;
  /** Rough head turn. The sign distinguishes two angles. */
  yaw: number;
  note: string;
  source: string;
  /** Why it was refused, as a code the console words (`note` stays for the phone). */
  reason?: EnrolmentPhotoReason | null;
  /** Pixels (too_small), faces (several_faces), score (unclear), similarity (too_similar). */
  reasonValue?: number | null;
}

export type EnrolmentPhotoReason =
  | 'no_face' | 'too_small' | 'several_faces' | 'unclear' | 'cut_off' | 'too_similar';

/** One face in the enrolment camera's latest frame.
 *
 *  Geometry only — no name, no match, nothing about identity. An enrolment
 *  preview must never claim to know who it is looking at. */
export interface PreviewFace {
  x: number;
  y: number;
  w: number;
  h: number;
  /** Right eye, left eye, nose, mouth corners. Fractions of the frame. */
  points: Point[];
  confidence: number;
}

/** What the enrolment page draws over the live view.
 *
 *  `faces: []` with `offline: false` means the engine looked and nobody was
 *  there. `offline: true` means it could not look — the page shows NO SIGNAL
 *  rather than an empty overlay pretending to have checked. */
export interface EnrolmentPreview {
  cameraId: string;
  at?: Instant | null;
  offline: boolean;
  faces: PreviewFace[];
}

export interface EnrolmentSession {
  id: string;
  name: string;
  type: PersonType;
  personId: string;
  group?: string | null;
  detail?: string | null;
  photos: EnrolmentPhoto[];
  usableCount: number;
  requiredCount: number;
  /** Save stays disabled until this is true. */
  ready: boolean;
  advice: string;
}

/* ---------- auth ---------- */

/** The signed-in user as the engine sees them.
 *
 *  No permissions list and no password hash. The console asks the server what
 *  it may do rather than deciding from a role it holds locally. */
export interface Account {
  id: string;
  name: string;
  email: string;
  role: string;
  initials: string;
  language: 'en' | 'ar';
  /** DEV-SIGNIN: temporary. True only for the built-in developer account. */
  devSignIn?: boolean;
  /** Spec 032: pages turned off for this role on this site. */
  hiddenPages?: string[];
  /** When this person last changed their own password; null when never. */
  passwordChangedAt?: Instant | null;
}

/** `POST /account/password`. */
export interface PasswordChange {
  current: string;
  new: string;
}

export interface PasswordChanged {
  passwordChangedAt: Instant;
}

/** One alert kind in "My notifications". `allowed` is the Manager's Phone
 *  switch for the kind; when it is off, `muted` cannot be turned off. */
export interface AccountNotification {
  kind: AlertKind;
  allowed: boolean;
  muted: boolean;
}

export interface AccountNotifications {
  items: AccountNotification[];
}

/** One place this person is signed in. `current` is the one asking. */
export interface AccountSession {
  id: string;
  label: string;
  createdAt: Instant;
  lastSeenAt?: Instant | null;
  current: boolean;
}

export interface AccountSessions {
  items: AccountSession[];
}

/** `GET /setup`: public, always 200. `needsAdmin` is true only while there is
 *  not a single account; then the one-time "Create the administrator" page is
 *  shown instead of sign-in. When accounts are not running it is false and
 *  `reason` says why. */
export interface SetupState {
  needsAdmin: boolean;
  reason: string | null;
  /** Google / GitHub can work here (spec 047). Absent on an older engine. */
  websiteSignIn?: boolean;
}

export interface LoginResult {
  token: string;
  expiresAt: Instant;
  user: Account;
}

/** `POST /auth/forgot`. The same answer whether or not the account exists;
 *  `available: false` only says this box has no email sender. */
export interface ForgotResult {
  available: boolean;
  reason?: string;
  expiresMinutes?: number;
  resendSeconds?: number;
}

/** One car through one gate, once.
 *
 *  `owner` is null when the plate is not on the register — the console shows
 *  "Not in the register", because an empty cell reads as missing data and
 *  this is a fact, not a gap. */
export interface VehiclePass {
  id: string;
  at: Instant;
  plate: string;
  plateDisplay: string;
  gate: number;
  gateName: string;
  direction: string;
  status: string;
  confidence: number;
  votes: number;
  needsReview: boolean;
  owner: string | null;
  unit: string | null;
  hasSnapshot: boolean;
  /** Who typed this plate in by hand, if anybody. Null is the reader's own
   *  answer. A corrected row says so, and is not corrected again by the
   *  reader as the car approaches. */
  correctedBy: string | null;
  /** How wide the plate was in the photograph, in pixels. Null on passes
   *  recorded before this was kept: say "not recorded", never 0. */
  plateWidth: number | null;
  /** What the reader first saw, shown only when somebody changed it to
   *  something different. */
  readPlateDisplay: string | null;
}

export interface RegisteredVehicle {
  id: string;
  plate: string;
  plateDisplay: string;
  category: string;
  owner: string | null;
  phone: string | null;
  unit: string | null;
  carMake: string | null;
  carColour: string | null;
  validUntil: string | null;
  notes: string | null;
  expired: boolean;
  lastSeen: Instant | null;
}

export interface VehicleRegistration {
  plate: string;
  category?: string;
  owner?: string | null;
  phone?: string | null;
  unit?: string | null;
  carMake?: string | null;
  carColour?: string | null;
  validUntil?: string | null;
  notes?: string | null;
}

export interface GateTotals {
  gate: number;
  name: string;
  entered: number;
  /** Null for a gate with no exit camera: nobody is seen leaving. */
  left: number | null;
  inside: number | null;
  pairingAvailable: boolean;
}

export interface VehicleVisit {
  plate: string;
  plateDisplay: string;
  entered: Instant;
  entryGate: number;
  leftAt: Instant | null;
  exitGate: number | null;
  minutes: number | null;
  owner: string | null;
  unit: string | null;
  category: string | null;
  inferred: boolean;
  /** Who ended this visit by hand (marked Gone). Three different closings
   *  exist and never share a label: observed exit, `inferred` (the car came
   *  in again), and this. */
  endedBy: string | null;
  /** The passes this visit was derived from, so a row can show its evidence.
   *  The snapshot flags are separate from the ids because an image is deleted
   *  at thirty days while its pass row is kept for ever — false means "no
   *  picture to show", never "no such pass". */
  entryPassId: string | null;
  exitPassId: string | null;
  entryHasSnapshot: boolean;
  exitHasSnapshot: boolean;
}

export interface GoneResult {
  ok: boolean;
  /** False when the visit was no longer open. Not an error. */
  changed: boolean;
}

export interface VehicleImportResult {
  added: number;
  updated: number;
  skippedDuplicates: number;
  problems: string[];
}

/** The six Live tiles.
 *
 *  **Every count is nullable, and that is the design.** A tile with no number
 *  renders `reason` instead. Zero is a measurement — "no car came through" —
 *  and sending it for "we are not looking" is the untruth SC-010 forbids. */
export interface GateSummary {
  entered: number | null;
  left: number | null;
  inside: number | null;
  unknown: number | null;
  blacklist: number | null;
  needsReview: number | null;
  gates: number;
  registered: number | null;
  reason: string | null;
  pairingAvailable: boolean;
  /** How many gate cameras are actually being read, of those configured.
   *  All three are null — not zero — when plate reading is not running:
   *  `reason` carries that case, and "0 of 0" would read as a measurement of
   *  a system that is not looking. */
  camerasReading: number | null;
  camerasTotal: number | null;
  camerasNote: string | null;
}

/** One go at reading a plate, including the ones that came to nothing.
 *
 *  `display` empty means the reader found a plate and read no characters from
 *  it. Render that as words — a blank cell reads as data we failed to load.
 *  `confidence` and `plausibility` are null on such a read: there is no
 *  reading to be confident about. */
export interface ReaderAttempt {
  at: Instant;
  cameraId: string;
  cameraName: string;
  display: string;
  confidence: number | null;
  plausibility: number | null;
  /** Plate width in pixels of the source frame. The aiming aid. */
  widthPx: number;
  leaderDisplay: string | null;
  votes: number;
  votesNeeded: number;
}

/** Which models are actually reading at one gate camera, and how fast.
 *  The names are what is loaded, never what was configured — a model that
 *  fell back off its accelerated build says so here. `readMs` is null until
 *  the first read; 0 would claim a timing nobody took. */
export interface GateReaderCamera {
  cameraId: string;
  cameraName: string;
  gate: number;
  direction: string;
  finder: string;
  reader: string;
  form: string;
  readMs: number | null;
  /** The car in front of this camera right now, if there is one.
   *  `readingDisplay` is the settled answer the votes converged on — not the
   *  last frame's raw read, which wobbles and was only ever a diagnostic. */
  readingDisplay: string | null;
  /** The same reading, canonical: letters, space, ASCII digits. What the
   *  editor works in — the display form is for reading, not for typing. */
  readingPlate: string | null;
  readingVotes: number;
  hasCrop: boolean;
  /** The row this car was filed as, once it has been. Null while the votes
   *  are still gathering. Correcting from here edits that same row. */
  readingPassId: string | null;
}

export interface GateReaderNow {
  cameras: GateReaderCamera[];
  attempts: ReaderAttempt[];
  votesNeeded: number;
  /** Set when plate reading is not running — render this instead of a table. */
  reason: string | null;
}

/** A pass waiting for a person to deal with it.
 *
 *  There is deliberately no `message`: the engine sends facts and `format.ts`
 *  writes the sentences. `nearMatch*` is filled only when exactly one
 *  registered plate is within one edit — phrase it as a question, never as a
 *  claim that the two are the same car. */
export interface GateAlert {
  passId: string;
  kind: 'unknown' | 'blacklist' | 'expired';
  at: Instant;
  plate: string;
  plateDisplay: string;
  gateName: string;
  owner: string | null;
  permitExpiredOn: string | null;
  nearMatchDisplay: string | null;
  nearMatchOwner: string | null;
  inside: boolean;
  dismissable: boolean;
}

/** The most recent register import — the "last import" line.
 *
 *  Absent (null from `getVehicleLastImport`) when nobody has ever imported
 *  anything, and the console then shows no line rather than a row of zeros. */
export interface VehicleImportRun {
  at: Instant;
  added: number;
  updated: number;
  skipped: number;
  rejected: number;
  byWho: string;
}

/** What a plate may contain, and what the reader mixes up.
 *
 *  Served by the engine rather than copied here, because `confusions` is
 *  measured — it lists the pairs the character model actually returns for one
 *  another. A copy would drift, and the drift would show as a picker that
 *  fails to offer the one character the reader probably got wrong. */
export interface PlateAlphabet {
  letters: string[];
  commonLetters: string[];
  digits: string[];
  confusions: Record<string, string[]>;
}

/** One hour of one day at the gates. In above the line, out below it. */
export interface TrafficHour {
  hour: number;
  entered: number;
  left: number;
}

/* ---------- Ask (P12) ----------
 *
 *  Note what is NOT here: any field the engine can put a sentence in. Every
 *  word the operator reads is built by the console from `note` and
 *  `understood.query`, which is what keeps a language model from ever
 *  contributing a fact. */

/** `chat`: small talk, answered in the model's own words (`say`); nothing looked up. */
export type AskOutcome = 'answered' | 'unsupported' | 'needs_detail' | 'unavailable' | 'chat';

export interface AskUnderstanding {
  /** A menu id from `engine/vg/ask/menu.py`. Never free text. */
  query: string;
  params: Record<string, string>;
  /** Parameters Ask filled in itself — shown, so a wrong assumption is
   *  visible rather than silent. */
  assumed: string[];
}

export interface AskRow {
  label: string;
  at: Instant | null;
  camera: string | null;
  /** The camera that saw it, when known: what the 10-second clip asks for. */
  cameraId?: string | null;
  confidence: number | null;
  clipUrl: string | null;
  note: Note | null;
  /** The row's state as an enum value ("late", "absent"), for Ask's writer. */
  status?: string | null;
  /** Minutes that go with `status`: late by, empty for. */
  minutes?: number | null;
}

/** A cell of a table piece: a value, never a sentence. Instants are worded
 *  by format.ts like everywhere else. */
export type AskCell = string | number | Instant | null;

export interface AskTableRow {
  cells: Record<string, AskCell>;
  ref?: string | null;
}

/** A tappable answer or next question: `label` shown, `ask` sent. */
export interface AskChoice {
  label: string;
  ask: string;
}

/** How full Ask's memory of this chat will be for the next question
 *  (spec 031 part 3). `forgetting`: the oldest exchange is being left out. */
export interface AskMemory {
  percent: number;
  forgetting: boolean;
}

/** One past chat in the sidebar. */
export interface AskChatSummary {
  id: string;
  /** The first question, cut to 60 characters. */
  title: string;
  createdAt: string;
  updatedAt: string;
}

/** One past chat with the messages the chat saved, as it saved them. */
export interface AskChat extends AskChatSummary {
  messages: unknown[];
}

/** One bar or point of a chart piece; `value` null = not measured (a gap). */
export interface AskPoint {
  label: string;
  value: number | null;
}

/** One interactive piece under Ask's reply. A kind uses only its fields:
 *  table = columns + rows; chart = style + measure + points;
 *  choices / suggestions = options; live = query + params + every. */
export interface AskBlock {
  kind: 'table' | 'chart' | 'choices' | 'suggestions' | 'live';
  /** Column keys; worded by `v2.home.askCol.<key>`. */
  columns: string[];
  rows: AskTableRow[];
  options: AskChoice[];
  style?: 'bar' | 'line' | null;
  /** What a chart counts; worded by `v2.home.askMeasure.<key>`. */
  measure?: string | null;
  points?: AskPoint[];
  query?: string | null;
  params?: Record<string, string>;
  every?: number | null;
}

/** Re-read one live answer (POST /ask/refresh). */
export interface AskRefreshRequest {
  query: string;
  params: Record<string, string>;
  /** The pieces to rebuild: 'table', 'chart'. */
  kinds: string[];
}

export interface AskRefresh {
  headline: Metric[];
  rows: AskRow[];
  blocks: AskBlock[];
  at: Instant;
}

/** One earlier exchange the chat sends with a question, oldest first, at most 10.
 *  `said` is Ask's own closing question from that answer; never a result. */
export interface AskHistoryItem {
  asked: string;
  said: string | null;
}

export interface AskAnswer {
  outcome: AskOutcome;
  understood: AskUnderstanding | null;
  headline: Metric[];
  rows: AskRow[];
  note: Note | null;
  /** Always additional, never the answer itself. */
  deepLink: string | null;
  /** Exactly what left the site, byte for byte. Empty when nothing did. */
  sentOffSite: string;
  auditId: string;
  /** The plan and today's use after this question. */
  usage?: AskUsage | null;
  /** The model's one closing question (Mohamed, 16 Nov 2026): a related next
   *  step, or what an unclear question meant. Written before any result
   *  existed, so it never states one. Null when the parser wrote none. */
  say?: string | null;
  /** The asked time range as long clips, one per camera — offered, never
   *  fetched until somebody presses play. */
  spans?: AskSpan[];
  /** Interactive pieces under the reply (spec 031 part 2): picked by the
   *  model, every value filled by the engine from the real result. */
  blocks?: AskBlock[];
  /** How full Ask's memory of the chat is for the next question (part 3). */
  memory?: AskMemory | null;
  /** The model's own reply (spec 031), written from the real result and
   *  checked by the engine: every number, time, person and place in it is in
   *  the result. Ends with one question. When set, it replaces the fixed
   *  sentence and `say` is null; the stats and rows stay under it. Null when
   *  the model is down or the check dropped it. */
  reply?: string | null;
}

/** "Gate 1, 8:00 to 8:30" as one long clip. `estimateSeconds` is measured on
 *  this machine, or null: then the wait is unknown, never guessed. */
export interface AskSpan {
  cameraId: string;
  camera: string;
  start: Instant;
  end: Instant;
  seconds: number;
  estimateSeconds?: number | null;
}

/** Recorded video of one camera over one span, as recorded. */
export interface AskClipRequest {
  cameraId: string;
  start: string;
  end: string;
}

/** The site's Ask plan. `allowance` is null on the unlimited plan. */
export interface AskUsage {
  plan: 'unlimited' | 'limited';
  allowance: number | null;
  /** Tokens the parser reported today, whatever model it is. */
  used: number;
  /** The count lives in the engine's memory, not its database: a restart
   *  starts it again from zero. */
  countedInMemory?: boolean;
}

/** This box's plan (spec 028). `GET /licence`, always answered. */
export interface LicenceFeature {
  /** A camera feature name: vehicles = car plates, stations = work stations. */
  feature: string;
  status: 'included' | 'paused' | 'not_in_plan';
  /** The Free plan includes it too; false = it pauses when Pro ends. */
  free?: boolean;
}

export interface Licence {
  plan: 'free' | 'pro';
  /** null on Free, which never expires. */
  state?: 'active' | 'expiring' | 'grace' | 'expired' | null;
  serial?: string | null;
  /** ISO dates on the site calendar. */
  validUntil?: string | null;
  graceUntil?: string | null;
  daysLeft?: number | null;
  /** null = no licence camera limit. */
  placesAllowed?: number | null;
  placesInUse: number;
  placesOver: number;
  askDailyTokens?: number | null;
  /** False only when the owner switched Ask off in the developer app.
   *  Every Ask entry point is hidden then. Absent on an older engine = on. */
  askOn?: boolean;
  features: LicenceFeature[];
  problem?: string | null;
}

export interface LicenceActivation {
  outcome: 'activated' | 'unchanged' | 'damaged' | 'other_box' | 'past_date'
    | 'does_not_fit' | 'no_serial';
  kind?: 'pro' | 'renew' | null;
  validUntil?: string | null;
  otherSerial?: string | null;
  reason?: string | null;
  licence: Licence;
}

/* ---------- the camera wall (spec 027) ----------
 *
 *  One read for every camera. It has no field for a name, an attendance value
 *  or an identity-based count, so an IT account may read it. */

export type WallFeature = 'attendance' | 'counting' | 'rooms' | 'vehicles' | 'intrusion' | 'stations' | 'pickup';
export type WallSignal = 'ok' | 'down' | 'off';

export interface WallPlate {
  plateDisplay: string;
  at: Instant;
  status: 'known' | 'unknown' | 'blacklist' | 'expired';
}

export interface WallReading {
  feature: WallFeature;
  kind: 'count' | 'plate' | 'zone' | 'station' | 'room' | 'unavailable';
  count?: number | null;
  plate?: WallPlate | null;
  zoneActive?: boolean | null;
  inZone?: number | null;
  stationState?: 'on' | 'away' | 'absent' | 'notStarted' | 'closed' | null;
  /** Rooms: the worst state among the room's watched places on this camera. */
  roomState?: 'withTeacher' | 'alone' | 'cantConfirm' | 'noOneSeen' | null;
  /** Rooms: children in view as a range, or null when not measured. */
  roomChildren?: { lo: number; hi: number } | null;
  /** Rooms, withTeacher: 'face' only when every such room has a staff face. */
  roomTeacherBy?: 'face' | 'model' | null;
  /** Rooms, cantConfirm: since when (the longest wait); the console counts up. */
  roomSince?: Instant | null;
  /** Why there is no reading; a code, worded in the console. */
  /** over_limit / not_in_plan / paused come from the licence (spec 028). */
  reason?: 'camera_down' | 'subsystem_off' | 'not_measured' | 'none_today' | 'not_watched'
    | 'over_limit' | 'not_in_plan' | 'paused' | null;
  /** The subsystem's own start-up error, already plain text. */
  detail?: string | null;
}

export interface WallRing {
  level: 'amber' | 'red';
  cause: 'unknown_plate' | 'zone_breach' | 'station_away' | 'station_absent';
  since?: Instant | null;
}

export interface CameraWallEntry {
  id: string;
  name: string;
  area: string;
  features: WallFeature[];
  signal: WallSignal;
  ageSeconds?: number | null;
  lastPictureAt?: Instant | null;
  pictureEverySeconds: number;
  readings: WallReading[];
  ring?: WallRing | null;
  offlineReason?: 'down' | 'auth' | 'disabled' | null;
  /** The door type, a Teacher can read it; null when none is set (spec 038). */
  doorKind?: DoorKind | null;
  /** Beyond the Free plan's camera places: up, but no detection (spec 028). */
  overLimit?: boolean;
}

export interface CameraWall {
  cameras: CameraWallEntry[];
  up: number;
  total: number;
  at?: Instant | null;
}

/** The box's link to the website (spec 033): `GET/PUT/DELETE /remote/website`.
 *  `reason` is the engine's plain sentence, null only when there is nothing to
 *  explain. The link code's secret never comes back. */
export type WebsiteLinkState = 'not_set' | 'connected' | 'cannot_reach' | 'rejected';

export interface WebsiteLink {
  state: WebsiteLinkState;
  directory: string | null;
  lastOkAt: Instant | null;
  since: Instant | null;
  reason: string | null;
}

/** `POST /auth/website`: the same body as a sign-in, or a refusal carrying the
 *  words to show (HTTP 200 either way, never a 5xx). */
export interface WebsiteLoginResult {
  refused?: string;
  token?: string;
  expiresAt?: Instant;
  user?: Account;
}

/** `GET /remote/link` (administrators): the links that open this site from
 *  outside, through the relay (spec 020). `configured: false` carries the
 *  plain `reason`; the links and fingerprint are then null. */
export interface RemoteLink {
  phone: string | null;
  console: string | null;
  fingerprint: string | null;
  configured: boolean;
  reason: string | null;
}

/* ---------- rooms (spec 038 slice 2; contracts/rooms-api.md) ---------- */

export type RoomState = 'withTeacher' | 'alone' | 'cantConfirm' | 'noOneSeen' | 'notWatched';
export type RoomWhyNot = 'paused' | 'outsideHours' | 'cameraOffline' | 'featureOff' | 'detectorStopped' | 'starting';
/** What size the engine measured a body to be. Never a name, never an age. */
export type SizeClass = 'child' | 'adult' | 'unsure';

/** A count as a range, inclusive, lo <= hi. */
export interface RoomRange {
  lo: number;
  hi: number;
}

/** One standing person measured on the picture, for the floor ruler. */
export interface RulerMark {
  footY: number;
  height: number;
  cm: number;
}

export interface Ruler {
  marks: RulerMark[];
  setBy: string;
  setAt: Instant;
}

/** Source 1: the number a person typed. */
export interface TeacherCount {
  children: number;
  by: string;
  at: Instant;
  /** True after 90 minutes. */
  stale: boolean;
}

/** The four child-count sources, kept apart. None corrects another. */
export interface RoomSources {
  teacherSaid: TeacherCount | null;
  peopleInView: RoomRange | null;
  byHeight: RoomRange | null;
  byHeightNote: 'noRuler' | 'rulerRefused' | 'fewWalking' | null;
  staffByFace: number | null;
  adultsUnconfirmed: number | null;
  /** Adults the child/adult check is very sure of, now. Null when that check is off. */
  adultsByModel: number | null;
  agreement: 'agree' | 'differ' | 'oneSource' | 'none';
}

export interface RoomSegment {
  state: RoomState;
  start: Instant;
  /** Null while the segment is still open. */
  end: Instant | null;
}

export interface Room {
  id: string;
  name: string;
  cameraId: string;
  polygon: Point[];
  places: number;
  targetRatio: number;
  watched: WatchedHours;
  alertAfterSeconds: number;
  notifyInApp: boolean;
  notifyEmail: boolean;
  paused: boolean;
  pauseReason: string | null;
  pausedBy: string | null;
  pausedAt: Instant | null;
  ruler: Ruler | null;
  state: RoomState;
  /** Why the room is withTeacher: a staff face, or the child/adult check. Null in every other state. */
  teacherBy: 'face' | 'model' | null;
  /** When teacherBy last changed (since belongs to the whole state). Null when teacherBy is null. */
  teacherBySince: Instant | null;
  /** Plain-English reason the child/adult check is not running, or null when it is. */
  adultCheckOff: string | null;
  whyNot: RoomWhyNot | null;
  since: Instant | null;
  children: RoomRange | null;
  sources: RoomSources;
  /** Information only: the room stays OK. */
  belowTarget: boolean;
  /** True until the alone rule has passed a real-room test. */
  aloneUntested: boolean;
  openAlertId: string | null;
  today: RoomSegment[];
  supervisedToday: number | null;
}

export interface RoomBody {
  name: string;
  cameraId: string;
  polygon: Point[];
  places?: number;
  targetRatio?: number;
  watched?: WatchedHours;
  alertAfterSeconds?: number;
  notifyInApp?: boolean;
  notifyEmail?: boolean;
}

export interface RoomDay {
  date: string;
  supervised: number | null;
  aloneSeconds: number;
  aloneEpisodes: number;
  cantConfirmSeconds: number;
  notWatchedSeconds: number;
}

export interface RoomsSummary {
  rooms: number;
  okNow: number;
  attentionNow: number;
  aloneTodaySeconds: number;
  aloneTodayEpisodes: number;
  aloneTodayRooms: string[];
  supervisionWeek: number | null;
  supervisionDays: RoomDay[];
}

/** The engine is built in parallel: fill what an older or partial answer
 *  leaves out with "nobody said", never with a made-up number. */
export function parseRoom(r: Room): Room {
  return {
    ...r,
    polygon: r.polygon ?? [],
    children: r.children ?? null,
    pauseReason: r.pauseReason ?? null,
    pausedBy: r.pausedBy ?? null,
    pausedAt: r.pausedAt ?? null,
    ruler: r.ruler ?? null,
    whyNot: r.whyNot ?? null,
    teacherBy: r.state === 'withTeacher' ? (r.teacherBy ?? null) : null,
    teacherBySince: r.state === 'withTeacher' ? (r.teacherBySince ?? null) : null,
    adultCheckOff: r.adultCheckOff ?? null,
    since: r.since ?? null,
    openAlertId: r.openAlertId ?? null,
    supervisedToday: r.supervisedToday ?? null,
    today: r.today ?? [],
    belowTarget: !!r.belowTarget,
    aloneUntested: r.aloneUntested !== false,
    sources: {
      teacherSaid: r.sources?.teacherSaid ?? null,
      peopleInView: r.sources?.peopleInView ?? null,
      byHeight: r.sources?.byHeight ?? null,
      byHeightNote: r.sources?.byHeightNote ?? null,
      staffByFace: r.sources?.staffByFace ?? null,
      adultsUnconfirmed: r.sources?.adultsUnconfirmed ?? null,
      adultsByModel: r.sources?.adultsByModel ?? null,
      agreement: r.sources?.agreement ?? 'none',
    },
  };
}

/* ---------- people profile and pickup (spec 038 slice 3) ----------
 *
 *  Contract: specs/038-nursery-console/contracts/pickup-api.md. Facts and
 *  enums only: the console builds every sentence (rule 4, rule 5). A match is
 *  never a percent: `sure` is a yes or a no. */

export type Relation =
  | 'mother' | 'father' | 'grandparent' | 'aunt' | 'uncle' | 'sibling' | 'nanny' | 'driver' | 'other';

/** The last valid day is inclusive, in the site's own date, "YYYY-MM-DD". */
export interface ChildLink {
  childId: string;
  childName: string;
  validUntil: string | null;
}

export interface AdultLink {
  adultId: string;
  adultName: string;
  relation: Relation | null;
  validUntil: string | null;
}

export interface PersonProfile {
  id: string;
  name: string;
  type: PersonType;
  family: string | null;
  roomId: string | null;
  relation: Relation | null;
  /** Saved only. Nothing is sent to these in slice 3. */
  phones: string[];
  /** Adults: the children they may collect. */
  mayCollect: ChildLink[];
  /** Children: the adults who may collect them. */
  collectedBy: AdultLink[];
  photos: number;
  enrolledAt: Instant | null;
}

export interface PersonProfilePatch {
  family?: string | null;
  roomId?: string | null;
  relation?: Relation | null;
  phones?: string[];
}

export interface LinkSet {
  validUntil: string | null;
}

export interface EndingSoon {
  adultId: string;
  adultName: string;
  childId: string;
  childName: string;
  validUntil: string;
}

/** One child an adult may collect, picked at enrolment. */
export interface EnrolChild {
  childId: string;
  validUntil: string | null;
}

/** The optional `profile` an enrolment session carries to save with the person. */
export interface EnrolProfile extends PersonProfilePatch {
  /** Adults only. */
  children?: EnrolChild[];
}

/** The engine is built in parallel: fill what a partial answer leaves out with
 *  "nobody said", never a made-up value. */
export function parseProfile(p: PersonProfile): PersonProfile {
  return {
    ...p,
    family: p.family ?? null,
    roomId: p.roomId ?? null,
    relation: p.relation ?? null,
    phones: p.phones ?? [],
    mayCollect: p.mayCollect ?? [],
    collectedBy: p.collectedBy ?? [],
    photos: p.photos ?? 0,
    enrolledAt: p.enrolledAt ?? null,
  };
}

export type PickupKind = 'arrival' | 'pickup';
export type PickupResult = 'authorised' | 'notAuthorised' | 'notSure';
export type PickupReason =
  | 'permissionEnded' | 'notLinked' | 'noAdult' | 'twoAdults' | 'unknownFace' | 'lowScore';

export interface PickupRow {
  id: string;
  kind: PickupKind;
  at: Instant;
  cameraId: string;
  childId: string | null;
  childName: string;
  childRemoved: boolean;
  adultId: string | null;
  adultName: string | null;
  adultRemoved: boolean;
  relation: Relation | null;
  family: string | null;
  result: PickupResult;
  reason: PickupReason | null;
  /** The permission's last day, when the reason is `permissionEnded`. */
  reasonDate: string | null;
  /** Both faces cleared the sure line. A yes or a no, never a percent. */
  sure: boolean;
  /** An unknown face's picture is kept and has not expired. */
  hasPicture: boolean;
  checkedBy: string | null;
  checkedAt: Instant | null;
}

export interface PickupSummary {
  date: string;
  pickups: number;
  arrivals: number;
  authorised: number;
  notAuthorised: number;
  notSure: number;
  waitingCheck: number;
  childrenEnrolled: number;
  childrenCollected: number;
}

export function parsePickup(r: PickupRow): PickupRow {
  return {
    ...r,
    childId: r.childId ?? null,
    childRemoved: !!r.childRemoved,
    adultId: r.adultId ?? null,
    adultName: r.adultName ?? null,
    adultRemoved: !!r.adultRemoved,
    relation: r.relation ?? null,
    family: r.family ?? null,
    reason: r.reason ?? null,
    reasonDate: r.reasonDate ?? null,
    sure: !!r.sure,
    hasPicture: !!r.hasPicture,
    checkedBy: r.checkedBy ?? null,
    checkedAt: r.checkedAt ?? null,
  };
}

/** A door camera's kind (`PUT /cameras/{id}/door`). */
export interface DoorBody {
  kind: DoorKind;
}

/** Which kind of door a camera is (`PUT /cameras/{id}/door`). A Pickup row
 *  stays `arrival | pickup`; `exit` is read only while a roll call runs. */
export type DoorKind = 'arrival' | 'pickup' | 'exit';

/* ---------- incidents and the emergency roll call (spec 038, slice 4) ----- */

export type IncidentKind =
  | 'alone' | 'unconfirmed' | 'ratio' | 'danger' | 'camera'
  | 'notAuthorised' | 'notSure' | 'unknownAdult' | 'rollCall';
export type IncidentStatus = 'open' | 'acknowledged' | 'resolved';
export type IncidentPlaceKind = 'room' | 'area' | 'camera' | 'door' | 'site';

export interface IncidentAck {
  by: string;
  at: Instant;
  /** Raised to acknowledged, never below 0. */
  seconds: number;
}

export interface IncidentNote {
  text: string;
  by: string;
  at: Instant;
}

export interface Incident {
  /** The same id as Home's attention item. */
  id: string;
  kind: IncidentKind;
  status: IncidentStatus;
  raisedAt: Instant;
  /** null while the moment is still going. */
  endedAt: Instant | null;
  placeKind: IncidentPlaceKind;
  placeId: string | null;
  /** A room, area, camera or door. Never a person's name. */
  placeName: string;
  acknowledged: IncidentAck | null;
  note: IncidentNote | null;
  /** Danger areas only, and only when saved and on disk. */
  clip: Clip | null;
  /** Why there is no clip, when the kind could have had one. */
  clipReason: string | null;
  pickupId: string | null;
  rollcallId: string | null;
}

export interface IncidentTiles {
  open: number;
  byKind: Partial<Record<IncidentKind, number>>;
  /** null: nothing was acknowledged in the period. Never 0. */
  averageResponseSeconds: number | null;
  /** How many acknowledged incidents the average is over. */
  answered: number;
  /** Kinds whose source is not running. */
  unavailable: IncidentKind[];
}

export interface IncidentList {
  items: Incident[];
  tiles: IncidentTiles;
  fromDate: string;
  toDate: string;
}

export function parseIncident(i: Incident): Incident {
  return {
    ...i,
    endedAt: i.endedAt ?? null,
    placeId: i.placeId ?? null,
    acknowledged: i.acknowledged ?? null,
    note: i.note ?? null,
    clip: i.clip ?? null,
    clipReason: i.clipReason ?? null,
    pickupId: i.pickupId ?? null,
    rollcallId: i.rollcallId ?? null,
  };
}

export function parseIncidentList(l: IncidentList): IncidentList {
  return {
    ...l,
    items: (l.items ?? []).map(parseIncident),
    tiles: {
      open: l.tiles?.open ?? 0,
      byKind: l.tiles?.byKind ?? {},
      averageResponseSeconds: l.tiles?.averageResponseSeconds ?? null,
      answered: l.tiles?.answered ?? 0,
      unavailable: l.tiles?.unavailable ?? [],
    },
  };
}

export type RollMemberKind = 'child' | 'staff';
export type RollOutHow = 'face' | 'hand' | 'pickedUp';

export interface RollMember {
  personId: string;
  kind: RollMemberKind;
  /** A snapshot, for the console only. Never in an audit line. */
  name: string;
  roomId: string | null;
  roomName: string | null;
  team: string | null;
  /** A child read at an arrival door today, or staff seen today. */
  seenToday: boolean;
  lastSeenAt: Instant | null;
  out: boolean;
  outHow: RollOutHow | null;
  outAt: Instant | null;
  /** Who marked by hand. */
  outBy: string | null;
  /** The camera's name, for a face mark. */
  outCamera: string | null;
}

export interface RollDoor {
  cameraId: string;
  name: string;
  kind: DoorKind;
  online: boolean;
}

export interface RollCall {
  id: string;
  startedAt: Instant;
  startedBy: string;
  endedAt: Instant | null;
  endedBy: string | null;
  members: RollMember[];
  /** Empty: only hand marks work, and the screen says so. */
  doors: RollDoor[];
  /** False: face reading at the doors is not running (see the reason). */
  reading: boolean;
  readingReason: string | null;
  /** Set when staff seen today could not be read: staff are not on the list.
   *  The screen words it itself (EN and AR); this only says it applies. */
  staffNote: string | null;
  /** Unknown faces at the doors during the call: a count, nothing more. */
  unknownSeen: number;
  /** Seconds since the start by the box's clock (to the end once ended). */
  elapsedSeconds: number;
}

/** When each parsed roll call arrived, by this browser's clock: the timer adds
 *  only the time since the reply, so a wrong PC clock cannot skew it. */
export const rollCallReceivedAt = new WeakMap<RollCall, number>();

export function parseRollCall(r: RollCall): RollCall {
  const call: RollCall = {
    ...r,
    endedAt: r.endedAt ?? null,
    endedBy: r.endedBy ?? null,
    members: (r.members ?? []).map((m) => ({
      ...m,
      roomId: m.roomId ?? null,
      roomName: m.roomName ?? null,
      team: m.team ?? null,
      lastSeenAt: m.lastSeenAt ?? null,
      outHow: m.outHow ?? null,
      outAt: m.outAt ?? null,
      outBy: m.outBy ?? null,
      outCamera: m.outCamera ?? null,
    })),
    doors: r.doors ?? [],
    readingReason: r.readingReason ?? null,
    staffNote: r.staffNote ?? null,
    elapsedSeconds: r.elapsedSeconds ?? 0,
  };
  rollCallReceivedAt.set(call, Date.now());
  return call;
}

/** Somebody "Add someone" can offer: enrolled and not on the list yet. */
export interface RollCandidate {
  personId: string;
  kind: RollMemberKind;
  name: string;
  roomName: string | null;
  team: string | null;
}

/* ---------- Insights, the Daily and Weekly reports (spec 038, slice 5) ----- */

/** Mirrors `contracts/insights-api.md`. Every fraction is 0..1; every `*Pct`
 *  inside a `Comment` is 0..100 with at most one decimal. `null` is "no data",
 *  never 0. No sentence crosses the API: `app/insightsView.ts` words the
 *  comments, the reasons and the targets. */

export type BlockState = 'live' | 'unavailable' | 'noData';
export type BlockReason =
  | 'roomsOff' | 'noRooms' | 'restDay' | 'notEnoughRecorded' | 'samplesNotStarted'
  | 'recognitionOff' | 'noArrivalDoor' | 'noPickupDoor' | 'noArrivalsRecorded'
  | 'alertsOff' | 'zonesOff' | 'unknownAdultOff' | 'pickupWindowEndsEarly'
  | 'timesheetCapped';
export type CommentParams = Record<string, string | number>;

export interface Block {
  state: BlockState;
  reason: BlockReason | null;
  reasonParams: CommentParams | null;
  /** How many of `days` this block had data for. */
  recordedDays: number | null;
}

export interface Measure {
  /** null = no data; never 0 for unknown. */
  value: number | null;
  unit: 'fraction' | 'minutes' | 'count' | 'seconds';
  n: number | null;
}

export type UsualState = 'better' | 'worse' | 'usual' | 'higher' | 'lower' | 'noEarlier';
export interface Usual {
  state: UsualState;
  usual: number | null;
  diff: number | null;
}

export interface Target {
  op: 'atLeast' | 'atMost';
  value: number;
  /** null = no value, or no target for this period. */
  met: boolean | null;
}

export interface Targets {
  supervised: number;
  aloneDayMinutes: number;
  aloneWeekMinutes: number;
  staffOnTime: number;
  latePickupsDay: number;
  latePickupsWeek: number;
  wrongAdult: number;
  roomGood: number;
  roomLow: number;
}

export interface Comment {
  key: string;
  params: CommentParams;
}

export type InsightsPeriod = 'today' | 'week' | 'month';

export type RoomInsightStatus =
  | 'good' | 'alone' | 'unconfirmed' | 'overRatio' | 'notWatched' | 'noData';

export interface RoomInsight {
  id: string;
  name: string;
  places: number;
  targetRatio: number;
  state: BlockState;
  supervised: number | null;
  measuredSeconds: number | null;
  aloneSeconds: number | null;
  aloneEpisodes: number | null;
  cantConfirmSeconds: number | null;
  belowRatio: number | null;
  avgChildren: number | null;
  avgLo: number | null;
  avgHi: number | null;
  peakChildren: number | null;
  samples: number;
  dailySupervised: (number | null)[];
  dailyAloneSeconds: (number | null)[];
  cameraStoppedAt: string | null;
  status: RoomInsightStatus;
}

export interface SupervisionBlock extends Block {
  overall: Measure;
  vsBefore: Usual;
  measuredSeconds: number | null;
  rooms: RoomInsight[];
  comment: Comment | null;
}

export interface HeatRow {
  roomId: string;
  name: string;
  /** Alone minutes per slot; null = never measured in that slot. */
  minutes: (number | null)[];
}

export interface HeatBlock extends Block {
  slots: string[];
  rows: HeatRow[];
  totalAlone: Measure;
  episodes: number | null;
  comment: Comment | null;
}

export interface RatioBlock extends Block {
  comment: Comment | null;
}

export interface OccupancyBlock extends Block {
  scope: 'rooms';
  samplesSince: string | null;
  slots: string[];
  building: (number | null)[];
  peak: number | null;
  peakAt: string | null;
  peakDay: string | null;
  comment: Comment | null;
}

export interface AlertDay {
  date: string;
  byKind: Partial<Record<IncidentKind, number>>;
}

/** The contract's `Response`: renamed, the DOM already has one. */
export interface InsightsResponse {
  averageSeconds: number | null;
  answered: number;
  slowestSeconds: number | null;
  slowestDay: string | null;
  slowestPlace: string | null;
  slowestKind: IncidentKind | null;
  total: number;
  open: number;
}

export interface AlertsBlock extends Block {
  byDay: AlertDay[];
  kindsPresent: IncidentKind[];
  unavailableKinds: IncidentKind[];
  response: InsightsResponse;
  comment: Comment | null;
  responseComment: Comment | null;
}

export interface LateStaff {
  personId: string;
  name: string;
  late: number;
  absent: number;
}

export interface StaffBlock extends Block {
  onTime: Measure[];
  overall: Measure;
  vsBefore: Usual;
  lateStaff: LateStaff[];
  comment: Comment | null;
}

export interface PickupsBlock extends Block {
  bucketStarts: string[];
  counts: (number | null)[];
  total: Measure;
  late: Measure;
  lateReason: BlockReason | null;
  wrongAdult: Measure;
  windowEnd: string | null;
  closing: string;
  comment: Comment | null;
}

export type LiveWhy = 'alone' | 'unconfirmed' | 'ratio';
export interface LiveRoom {
  roomId: string;
  name: string;
  why: LiveWhy;
  since: Instant | null;
}
export interface LiveStrip extends Block {
  rooms: LiveRoom[];
}

export type ReportMeasureKey =
  | 'supervision' | 'alone' | 'staffOnTime' | 'pickups' | 'unknownAdults';
export interface ReportMeasure {
  key: ReportMeasureKey;
  state: BlockState;
  reason: BlockReason | null;
  value: Measure;
  usual: Usual;
  target: Target | null;
  series: (number | null)[];
  seriesDays: string[];
  sub: Comment | null;
  /** Weekly report only: the week before. */
  before: Measure | null;
}

export interface Insights {
  period: InsightsPeriod;
  fromDate: string;
  toDate: string;
  generatedAt: Instant;
  hoursFrom: string;
  hoursTo: string;
  days: string[];
  targets: Targets;
  measures: ReportMeasure[];
  supervision: SupervisionBlock;
  heat: HeatBlock;
  ratio: RatioBlock;
  occupancy: OccupancyBlock;
  alerts: AlertsBlock;
  staff: StaffBlock;
  pickups: PickupsBlock;
  live: LiveStrip;
}

/** The engine always sends the keys; a missing one is read as "no data". */
const noMeasure = (unit: Measure['unit']): Measure => ({ value: null, unit, n: null });
const parseMeasure = (m: Measure | null | undefined, unit: Measure['unit']): Measure =>
  m ? { value: m.value ?? null, unit: m.unit ?? unit, n: m.n ?? null } : noMeasure(unit);
const parseBlock = <B extends Block>(b: B): B => ({
  ...b,
  reason: b.reason ?? null,
  reasonParams: b.reasonParams ?? null,
  recordedDays: b.recordedDays ?? null,
});
const parseComment = (c: Comment | null | undefined): Comment | null =>
  c ? { key: c.key, params: c.params ?? {} } : null;

export function parseInsights(i: Insights): Insights {
  return {
    ...i,
    measures: i.measures ?? [],
    days: i.days ?? [],
    supervision: {
      ...parseBlock(i.supervision),
      overall: parseMeasure(i.supervision.overall, 'fraction'),
      measuredSeconds: i.supervision.measuredSeconds ?? null,
      rooms: i.supervision.rooms ?? [],
      comment: parseComment(i.supervision.comment),
    },
    heat: {
      ...parseBlock(i.heat),
      slots: i.heat.slots ?? [],
      rows: i.heat.rows ?? [],
      totalAlone: parseMeasure(i.heat.totalAlone, 'minutes'),
      episodes: i.heat.episodes ?? null,
      comment: parseComment(i.heat.comment),
    },
    ratio: { ...parseBlock(i.ratio), comment: parseComment(i.ratio.comment) },
    occupancy: {
      ...parseBlock(i.occupancy),
      samplesSince: i.occupancy.samplesSince ?? null,
      slots: i.occupancy.slots ?? [],
      building: i.occupancy.building ?? [],
      peak: i.occupancy.peak ?? null,
      peakAt: i.occupancy.peakAt ?? null,
      peakDay: i.occupancy.peakDay ?? null,
      comment: parseComment(i.occupancy.comment),
    },
    alerts: {
      ...parseBlock(i.alerts),
      byDay: i.alerts.byDay ?? [],
      kindsPresent: i.alerts.kindsPresent ?? [],
      unavailableKinds: i.alerts.unavailableKinds ?? [],
      comment: parseComment(i.alerts.comment),
      responseComment: parseComment(i.alerts.responseComment),
    },
    staff: {
      ...parseBlock(i.staff),
      onTime: (i.staff.onTime ?? []).map((m) => parseMeasure(m, 'fraction')),
      overall: parseMeasure(i.staff.overall, 'fraction'),
      lateStaff: i.staff.lateStaff ?? [],
      comment: parseComment(i.staff.comment),
    },
    pickups: {
      ...parseBlock(i.pickups),
      bucketStarts: i.pickups.bucketStarts ?? [],
      counts: i.pickups.counts ?? [],
      total: parseMeasure(i.pickups.total, 'count'),
      late: parseMeasure(i.pickups.late, 'count'),
      lateReason: i.pickups.lateReason ?? null,
      wrongAdult: parseMeasure(i.pickups.wrongAdult, 'count'),
      windowEnd: i.pickups.windowEnd ?? null,
      comment: parseComment(i.pickups.comment),
    },
    live: { ...parseBlock(i.live), rooms: i.live.rooms ?? [] },
  };
}

/* The reports. Types only here; the reader that draws them is a later task. */

export interface FollowUp {
  action: Comment;
  why: Comment | null;
}

export interface RoomTimeline {
  roomId: string;
  name: string;
  segments: RoomSegment[];
}

export interface ChildRoomRow {
  roomId: string | null;
  roomName: string | null;
  enrolled: number;
  came: number;
  absent: number;
  firstIn: string | null;
}
export interface ChildRef {
  personId: string;
  name: string;
  roomName: string | null;
}
export interface MostAbsent {
  personId: string;
  name: string;
  roomName: string | null;
  daysAbsent: number;
  ofDays: number;
}

export interface ChildrenSection extends Block {
  enrolled: number | null;
  came: number | null;
  absent: number | null;
  attendance: number | null;
  absentDays: number | null;
  avgArrival: string | null;
  firstArrival: string | null;
  arrivalSlots: string[];
  arrivals: number[];
  cameByDay: (number | null)[];
  joined: number | null;
  byRoom: ChildRoomRow[];
  absentList: ChildRef[];
  mostAbsent: MostAbsent[];
  more: number;
  occupancy: OccupancyBlock;
  peakAtOnce: number | null;
}

export interface PickupException {
  id: string;
  at: Instant;
  day: string;
  childName: string;
  roomName: string | null;
  adultName: string | null;
  relation: string | null;
  result: PickupResult;
  reason: string | null;
  reasonDate: string | null;
  late: boolean;
  minutesLate: number | null;
  checkedBy: string | null;
  checkedAt: Instant | null;
}
export interface RelationCount {
  relation: string | null;
  count: number;
}
export interface PickupsSection extends Block {
  home: number | null;
  adults: number | null;
  byFace: number | null;
  byStaff: number | null;
  wrongAdult: Measure;
  late: Measure;
  lateReason: BlockReason | null;
  busiestSlot: string | null;
  busiestCount: number | null;
  slotStarts: string[];
  bySlot: number[];
  byRelation: RelationCount[];
  exceptions: PickupException[];
  lateList: PickupException[];
  unknownAdults: 'off';
}

export type StaffDayStatus = 'onTime' | 'late' | 'absent' | 'excused' | 'notRecorded';
export interface StaffRow {
  personId: string;
  name: string;
  team: string | null;
  firstIn: string | null;
  lastOut: string | null;
  hoursSeconds: number | null;
  status: StaffDayStatus;
  lateMinutes: number | null;
}
export interface StaffCell {
  day: string;
  status: StaffDayStatus;
  firstIn: string | null;
}
export interface StaffWeekRow {
  personId: string;
  name: string;
  team: string | null;
  cells: StaffCell[];
  hoursSeconds: number | null;
  late: number;
  absent: number;
}
export interface StaffSection extends Block {
  came: number | null;
  expected: number | null;
  onTime: number | null;
  late: number | null;
  absent: number | null;
  excused: number | null;
  avgIn: string | null;
  avgOut: string | null;
  totalHoursSeconds: number | null;
  rows: StaffRow[];
  weekRows: StaffWeekRow[];
  daysExpected: (number | null)[];
}

export interface DangerArea {
  zoneId: string;
  name: string;
  entries: number | null;
  times: string[];
  byDay: (number | null)[];
}
export interface DangerSection extends Block {
  areas: DangerArea[];
}

export interface ReportEvent {
  id: string;
  at: Instant;
  day: string;
  kind: IncidentKind;
  status: IncidentStatus;
  placeName: string;
  acknowledgedBy: string | null;
  seconds: number | null;
  note: string | null;
}
export interface EventsSection extends Block {
  items: ReportEvent[];
  total: number;
  answered: number;
  open: number;
  averageSeconds: number | null;
  slowestSeconds: number | null;
  byDayAverageSeconds: (number | null)[];
}

export type ReportKind = 'daily' | 'weekly';
export type ReportSource = 'rooms' | 'staff' | 'arrival' | 'pickup';

export interface ReportBase {
  kind: ReportKind;
  ref: string;
  nurseryName: string;
  initials: string;
  dateFrom: string;
  dateTo: string;
  /** Weekly: the week before (from, to); null when there is none. */
  comparedWith: [string, string] | null;
  hoursFrom: string;
  hoursTo: string;
  /** false = "so far, as at HH:MM". */
  final: boolean;
  generatedAt: Instant;
  sources: ReportSource[];
  days: string[];
  targets: Targets;
  measures: ReportMeasure[];
  summary: Comment[];
  rooms: RoomInsight[];
  roomsState: Block;
  heat: HeatBlock | null;
  children: ChildrenSection;
  pickups: PickupsSection;
  staff: StaffSection;
  danger: DangerSection;
  events: EventsSection;
  followUps: FollowUp[];
}

export interface DailyReport extends ReportBase {
  timelineFrom: Instant;
  timelineTo: Instant;
  timelines: RoomTimeline[];
}

export interface DayRow {
  date: string | null;
  childrenCame: number | null;
  supervised: number | null;
  aloneMinutes: number | null;
  aloneEpisodes: number | null;
  dangerEntries: number | null;
  staffOnTime: number | null;
  pickups: number | null;
  latePickups: number | null;
}

export interface TargetsMet {
  met: number;
  of: number;
  beforeMet: number | null;
  beforeOf: number | null;
}

export interface WeeklyReport extends ReportBase {
  targetsMet: TargetsMet;
  dayRows: DayRow[];
  weekRow: DayRow;
  wentWell: Comment[];
  needsAttention: Comment[];
}

export type NoticeState =
  | 'sent' | 'failed' | 'skipped' | 'noRecipients' | 'sendingOff' | 'notDue' | 'notRecorded';
export interface ReportListItem {
  kind: ReportKind;
  dateFrom: string;
  dateTo: string;
  ref: string;
  final: boolean;
  readyAt: Instant | null;
  notice: NoticeState;
  noticeAt: Instant | null;
}
export interface ReportList {
  items: ReportListItem[];
  dailyTime: string;
  weeklyTime: string;
}

export const parseReportList = (l: ReportList): ReportList => ({
  ...l,
  items: (l.items ?? []).map((i) => ({
    ...i, readyAt: i.readyAt ?? null, noticeAt: i.noticeAt ?? null,
  })),
});

export interface SavedRecording {
  name: string;
  cameraId: string;
  cameraName?: string | null;
  startedAt: Instant;
  seconds?: number | null;
  bytes: number;
  title?: string | null;
  note?: string | null;
  startedBy?: string | null;
}

export interface RecordingList {
  ok: boolean;
  reason?: string | null;
  storage?: {
    freeBytes: number;
    totalBytes: number;
    recordingsBytes: number;
    reserveBytes: number;
  } | null;
  items: SavedRecording[];
}
