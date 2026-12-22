/** The developer console's only way out: its own local server on this PC
 *  (`engine/tools/dev_console.py`). That server signs each command with the
 *  developer key file and carries it to the box; this page never holds a key.
 *
 *  Every call carries `X-VG-Console: 1`, which the server requires so that
 *  no other web page can drive it. */

import type { AccountsView, Box, EngineLog, FileOffer, KeyFile, LogEntry, Machine, ModelsView, PlanView, RoleRow, SiteView, Via, Whoami } from './types';

export class ConsoleError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

export interface Reply<T> {
  data: T;
  via: Via | null;
}

export async function call<T>(method: string, path: string, body?: unknown): Promise<Reply<T>> {
  let response: Response;
  try {
    response = await fetch(path, {
      method,
      headers: {
        'X-VG-Console': '1',
        ...(body === undefined ? {} : { 'Content-Type': 'application/json' }),
      },
      body: body === undefined ? undefined : JSON.stringify(body),
      cache: 'no-store',
    });
  } catch {
    throw new ConsoleError('The console program on this PC is not running. Close this window and open VisionGuard Developer again.', 0);
  }
  const via = (response.headers.get('x-vg-via') as Via | null) ?? null;
  if (response.status === 204) return { data: undefined as T, via };
  const text = await response.text();
  let parsed: unknown = null;
  try {
    parsed = text ? JSON.parse(text) : null;
  } catch {
    parsed = null;
  }
  if (!response.ok) {
    const detail =
      parsed && typeof parsed === 'object' && 'detail' in parsed && typeof parsed.detail === 'string'
        ? parsed.detail
        : `The answer was ${response.status} with no reason given.`;
    throw new ConsoleError(detail, response.status);
  }
  return { data: parsed as T, via };
}

export const local = {
  key: () => call<KeyFile>('GET', '/local/key'),
  boxes: () => call<Box[]>('GET', '/local/boxes'),
  addBox: (name: string, localAddress: string, relay: string) =>
    call<Box>('POST', '/local/boxes', {
      name,
      local: localAddress.trim() || null,
      relay: relay.trim() || null,
    }),
  editBox: (id: string, changes: { name?: string; local?: string; relay?: string }) =>
    call<Box>('PATCH', `/local/boxes/${encodeURIComponent(id)}`, changes),
  removeBox: (id: string) => call<void>('DELETE', `/local/boxes/${encodeURIComponent(id)}`),
  accounts: () => call<AccountsView>('GET', '/local/accounts'),
  assign: (userId: string, siteId: string, role: 'admin' | 'it') =>
    call<unknown>('POST', '/local/accounts/assign', { user_id: userId, site_id: siteId, role }),
  unassign: (userId: string) => call<unknown>('POST', '/local/accounts/unassign', { user_id: userId }),
  alert: (userId: string, siteId: string, on: boolean) =>
    call<unknown>('POST', '/local/accounts/alert', { user_id: userId, site_id: siteId, on }),
  /** Developer access (every site) can be taken away here, never given. */
  endDeveloper: (userId: string) => call<unknown>('POST', '/local/accounts/end-developer', { user_id: userId }),
  addAccount: (name: string, email: string, siteId: string, role: 'admin' | 'it') =>
    call<{ id: string; email: string; password: string; warning: string | null }>('POST', '/local/accounts/add', { name, email, site_id: siteId, role }),
  newPassword: (userId: string) =>
    call<{ id: string; email: string; password: string }>('POST', '/local/accounts/new-password', { user_id: userId }),
  deleteAccount: (userId: string) => call<unknown>('POST', '/local/accounts/delete', { user_id: userId }),
  createSite: (id: string, name: string) =>
    call<{ id: string; name: string; linkCode: string }>('POST', '/local/sites', { id, name }),
};

/** One part of a file, as bytes. */
async function rawPart(path: string, method = 'GET', body?: ArrayBuffer): Promise<ArrayBuffer> {
  const response = await fetch(path, {
    method,
    headers: { 'X-VG-Console': '1', ...(body ? { 'Content-Type': 'application/octet-stream' } : {}) },
    body,
    cache: 'no-store',
  });
  if (!response.ok) {
    let detail = `The answer was ${response.status}.`;
    try {
      detail = ((await response.json()) as { detail?: string }).detail ?? detail;
    } catch {
      /* not JSON */
    }
    throw new ConsoleError(detail, response.status);
  }
  return response.arrayBuffer();
}

async function sha256Hex(data: ArrayBuffer): Promise<string> {
  const digest = await crypto.subtle.digest('SHA-256', data);
  return Array.from(new Uint8Array(digest), (b) => b.toString(16).padStart(2, '0')).join('');
}

/** Commands to one box. The path after `/developer/` is the box's contract. */
export function box(id: string) {
  const base = `/local/boxes/${encodeURIComponent(id)}/developer`;
  return {
    whoami: () => call<Whoami>('GET', `${base}/whoami`),
    log: (limit = 200) => call<LogEntry[]>('GET', `${base}/log?limit=${limit}`),
    roles: () => call<RoleRow[]>('GET', `${base}/roles`),
    machine: () => call<Machine>('GET', `${base}/machine`),
    engineLog: (errorsOnly: boolean) =>
      call<EngineLog>('GET', `${base}/log/engine?lines=200&errors=${errorsOnly ? 'true' : 'false'}`),
    bundle: () => call<FileOffer>('POST', `${base}/bundle`),
    restart: (target: 'engine' | 'box') => call<{ message: string }>('POST', `${base}/restart`, { target }),
    plan: () => call<PlanView>('GET', `${base}/plan`),
    applyPlan: (body: unknown) => call<PlanView>('POST', `${base}/apply`, body),
    site: () => call<SiteView>('GET', `${base}/site`),
    saveSite: (body: unknown) => call<SiteView>('POST', `${base}/site`, body),
    testEmail: () => call<{ sent: boolean; reason: string | null }>('POST', `${base}/site/test-email`),
    accounts: () => call<{ id: string; name: string; email: string; role: string; disabled: boolean }[]>('GET', `${base}/accounts`),
    oneTimePassword: (id: string) =>
      call<{ password: string; name: string; note: string }>('POST', `${base}/accounts/${encodeURIComponent(id)}/one-time-password`),
    backup: () => call<FileOffer>('POST', `${base}/backup`),
    restore: (uploadId: string) => call<{ message: string }>('POST', `${base}/restore`, { uploadId }),
    storage: () =>
      call<{ diskUsedGb: number | null; diskTotalGb: number | null; diskReason: string | null; clipDays: number; clipChoices: number[]; historyNote: string }>('GET', `${base}/storage`),
    saveStorage: (clipDays: number) => call<unknown>('POST', `${base}/storage`, { clipDays }),
    version: () =>
      call<{
        installed: { sha: string | null; date: string | null; line: string | null };
        previous: { sha: string } | null;
        system: string | null;
        lastAction: import('./types').HelperResult | null;
        canInstall: import('./types').Ability;
      }>('GET', `${base}/version`),
    installUpdate: (uploadId: string) => call<{ message: string }>('POST', `${base}/update`, { uploadId }),
    rollback: () => call<{ message: string }>('POST', `${base}/rollback`),
    models: () => call<ModelsView>('GET', `${base}/models`),
    rebuild: (name: string) => call<{ message: string }>('POST', `${base}/models/${encodeURIComponent(name)}/rebuild`),
    tuning: (values: Record<string, number>) => call<ModelsView>('POST', `${base}/tuning`, values),
    fps: (camera: string, fps: number) => call<ModelsView>('POST', `${base}/cameras/${encodeURIComponent(camera)}/fps`, { fps }),
    measure: () => call<{ message: string }>('POST', `${base}/measure`),
    saveAsk: (device: string, dailyTokens: number) => call<ModelsView>('POST', `${base}/ask`, { device, dailyTokens }),
    restartAsk: () => call<{ message: string }>('POST', `${base}/ask/restart`),
    clear: () => call<{ rows: number; removed: Record<string, number>; note: string }>('POST', `${base}/clear`, { confirm: 'CLEAR' }),

    /** Fetch a file the box offers, part by part, check it, and save it. */
    async download(offer: FileOffer, onProgress?: (done: number, total: number) => void) {
      const chunks: ArrayBuffer[] = [];
      for (let n = 0; n < offer.parts; n++) {
        chunks.push(await rawPart(`${base}/files/${offer.fileId}/parts/${n}`));
        onProgress?.(n + 1, offer.parts);
      }
      const whole = await new Blob(chunks).arrayBuffer();
      if ((await sha256Hex(whole)) !== offer.sha256) {
        throw new ConsoleError('The file arrived changed on the way. Try again.', 0);
      }
      const url = URL.createObjectURL(new Blob([whole], { type: 'application/zip' }));
      const a = document.createElement('a');
      a.href = url;
      a.download = offer.name || 'visionguard-file.zip';
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 10_000);
    },

    /** Send a file to the box in parts; returns its upload id once checked. */
    async upload(file: File, kind: 'update' | 'backup', onProgress?: (done: number, total: number) => void) {
      const data = await file.arrayBuffer();
      const begun = await call<{ uploadId: string; partSize: number; parts: number }>('POST', `${base}/uploads`, {
        kind,
        size: data.byteLength,
        sha256: await sha256Hex(data),
        name: file.name,
      });
      const { uploadId, partSize, parts } = begun.data;
      for (let n = 0; n < parts; n++) {
        await rawPart(`${base}/uploads/${uploadId}/parts/${n}`, 'PUT', data.slice(n * partSize, (n + 1) * partSize));
        onProgress?.(n + 1, parts);
      }
      await call<FileOffer>('POST', `${base}/uploads/${uploadId}/finish`);
      return uploadId;
    },
    call,
    base,
  };
}
