/** Wire types of the developer console (spec 032; contracts/developer-api.md).
 *  The site console never imports this folder. */

/** A box in the owner's list (`~/.visionguard/boxes.json`). */
export interface Box {
  id: string;
  name: string;
  serial: string;
  local: string | null;
  relay: string | null;
  addedAt: string;
}

export interface KeyFile {
  present: boolean;
  path: string;
  publicHex: string | null;
  matchesThisCheckout: boolean;
}

export interface Whoami {
  serial: string | null;
  serialProblem: string | null;
  boxTime: { utc: string; tzOffsetMinutes: number };
  developerKey: boolean;
  developerProblem: string | null;
}

export interface LogEntry {
  at: string;
  via: string;
  action: string;
  detail: string | null;
  outcome: string | null;
}

export interface RoleRow {
  label: string;
  admin: boolean;
  it: boolean;
  developer: boolean;
}

/** A reading from the box, or the reason there is none. Never a stand-in zero. */
export interface Reading {
  value: number | null;
  unit: string;
  note: string | null;
  reason: string | null;
  total?: number;
  tight?: boolean;
}

export interface HelperResult {
  action: string;
  started: string;
  finished: string | null;
  outcome: 'running' | 'done' | 'rolled_back' | 'failed';
  detail: string;
  running: string | null;
}

export interface Ability {
  ok: boolean;
  reason: string | null;
}

export interface Machine {
  tiles: { memory: Reading; gpu: Reading; temperature: Reading; disk: Reading; uptime: Reading };
  breakdown: {
    ask: number | null;
    engine: number | null;
    system: number | null;
    free: number | null;
    total: number | null;
    reason: string | null;
  };
  canRestart: Ability;
  lastAction: HelperResult | null;
}

export interface EngineLog {
  lines: string[];
  file: string | null;
  reason: string | null;
}

export interface FileOffer {
  fileId: string;
  kind: string;
  name: string;
  size: number;
  sha256: string;
  parts: number;
  partSize: number;
}

export type Mode = 'plan' | 'on' | 'off';

export interface PlanView {
  plan: 'free' | 'pro';
  until: string | null;
  keyPlan: 'free' | 'pro';
  keyUntil: string | null;
  overridden: boolean;
  cameraLimit: number | null;
  placesAllowed: number | null;
  features: { id: string; label: string; mode: Mode; inPlan: boolean; on: boolean; perCamera: boolean }[];
  cameras: { id: string; name: string; features: string[]; fps: number; enabled: boolean }[];
  camerasProblem: string | null;
  itPages: { id: string; label: string; note: string; visible: boolean }[];
  problems?: string[];
}

export interface SiteView {
  name: string;
  timezone: string;
  timezones: string[];
  hoursFrom: string;
  hoursTo: string;
  language: 'en' | 'ar';
  email: { address: string | null; set: boolean };
}

export interface Job {
  kind: string;
  detail: string;
  started: number;
  finished?: number;
  outcome?: string;
}

export interface ModelsView {
  models: { id: string; name: string; form: string; sizeMb: number | null; present: boolean; canRebuild: boolean; why: string | null }[];
  tuning: { id: string; label: string; value: number; shipped: number; live: boolean }[];
  cameras: { id: string; name: string; fps: number; enabled: boolean }[];
  cameraLimit: { limit: number; basis: string; measured_at: string } | null;
  job: Job | null;
  lastJob: Job | null;
  ask: { device: 'gpu' | 'cpu'; running: 'gpu' | 'cpu'; dailyTokens: number; questionsApprox: number; provider: string };
}

/** How the last call reached the box: straight, or through the relay. */
export type Via = 'local' | 'relay';

/** The shared accounts (spec 035). The engine side is `vg/developer/accounts.py`. */
export type AccountsState = 'ok' | 'no_key' | 'unreachable' | 'invalid' | 'refused' | 'conflict';

export interface SharedAccount {
  id: string;
  email: string;
  name: string;
  createdAt: string | null;
  lastSignInAt: string | null;
  assignment: { siteId: string; role: 'admin' | 'it'; alert: boolean } | null;
  alerts: string[];
  isSuper: boolean;
}

export interface SharedSite {
  id: string;
  name: string;
  createdAt: string | null;
}

export interface AccountsView {
  state: AccountsState;
  message: string | null;
  since: string | null;
  accounts?: SharedAccount[];
  sites?: SharedSite[];
}

/** The free cloud trial (spec 037): developer only. `settings` is the shape
 *  `engine.yaml`'s `cloud:` block uses (snake_case), sent back as it is. */
export type CloudState = 'off' | 'waiting_for_limits' | 'on' | 'paused_quota' | 'cloud_unreachable';

export interface CloudLimit {
  per_day: number;
  per_minute?: number;
  tokens_per_minute?: number;
}

export interface CloudSettings {
  enabled: boolean;
  hours: { from: string; to: string };
  sweep_every_min: number;
  model: string;
  second_model: string;
  overflow_model: string;
  alert_reserve: number;
  cameras: string[];
  limits: Record<string, CloudLimit>;
}

export interface CloudView {
  settings: CloudSettings;
  status: {
    state: CloudState;
    reason: string;
    problem: string | null;
    since: string | null;
    resetsAt: string | null;
    usedToday: number | null;
    limitToday: number | null;
    everyMin: number | null;
    reduced: boolean;
    waitingAlerts: number;
  };
  keySet: boolean;
  cameras: { id: string; name: string; enabled: boolean }[];
  notes: { camera: string; at: string; source: 'sweep' | 'alert'; model: string | null; text: string | null; reason: string | null }[];
}
