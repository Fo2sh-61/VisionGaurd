/** Camera pictures through the relay (spec 020, T034).
 *
 *  Through the relay an `<img src>` cannot work: it cannot carry the sealed
 *  header and it points at the wrong origin. So two things replace it, and both
 *  hand the page a Blob URL made from bytes this app opened itself:
 *
 *  - Tiles: ONE page-level poller asks `GET /cameras/tiles` for every tile on
 *    screen at once (contracts/tiles.md), at most every `TILE_MIN_INTERVAL_MS`.
 *    A screen of tiles costs one relay call per refresh, not two per tile.
 *  - The enlarged view: `relay.stream` carries the camera's MJPEG, cut into
 *    pictures here.
 *
 *  Nothing here runs when the app is not paired; `CameraFrame` keeps its
 *  ordinary `<img src>` then. */

import type { DetectionBox } from '@/types';
import type { Instant } from './wire';
import { toDetectionBox } from './format';
import { ApiError, authHeaders, getBytes } from './http';
import { KIND_DATA, KIND_END, KIND_HEAD, relayQueueLength, stream as relayStream } from './relay';

/** The fastest the tile poller ever asks. The relay allows five calls a second
 *  in all; this leaves the rest for everything else the page does. */
export const TILE_MIN_INTERVAL_MS = 500;
/** The most tiles one call may name (contracts/tiles.md). */
export const MAX_TILES_PER_CALL = 24;

const TILE_WIDTH = 320;
const TILE_FPS = 2;
/** A replaced picture is let go a moment later, so an `<img>` that is still
 *  decoding it is not left with a dead address. */
const REVOKE_DELAY_MS = 1_500;

type WireBox = Parameters<typeof toDetectionBox>[0];

/** What a tile is told after each refresh. */
export interface TileView {
  /** A Blob URL for the latest picture, or null when the camera has none. */
  picture: string | null;
  boxes: DetectionBox[];
  people: number | null;
  /** The engine says this picture is old. It is not shown as current. */
  stale: boolean;
  /** Why there is no picture ("no frames yet"), else null. */
  error: string | null;
  /** The measured time between this tile's last two pictures, null before the
   *  second one. The label says this, never a promised rate. */
  intervalMs: number | null;
}

interface WireTile {
  id: string;
  bytes?: number;
  stale?: boolean;
  boxes?: WireBox[];
  people?: number | null;
  error?: string | null;
}

export interface ParsedTile {
  id: string;
  jpeg: Uint8Array | null;
  stale: boolean;
  boxes: DetectionBox[];
  people: number | null;
  error: string | null;
}

/** Read an `application/x-vg-tiles` body: a JSON head, a newline, then each
 *  camera's JPEG one after the other in head order. Throws if there is no
 *  head; a picture that is cut short becomes that camera's error, never a
 *  broken image. */
export function parseTiles(body: ArrayBuffer): ParsedTile[] {
  const bytes = new Uint8Array(body);
  const cut = bytes.indexOf(0x0a);
  if (cut < 0) throw new Error('tiles answer has no head');
  const head = JSON.parse(new TextDecoder().decode(bytes.subarray(0, cut))) as { cameras?: WireTile[] };
  let at = cut + 1;
  return (head.cameras ?? []).map((tile) => {
    const size = tile.bytes ?? 0;
    let jpeg: Uint8Array | null = null;
    let error = tile.error ?? null;
    if (size > 0) {
      if (at + size <= bytes.length) jpeg = bytes.subarray(at, at + size);
      else error = error ?? 'picture cut short';
      at += size;
    }
    if (!jpeg && !error) error = 'no picture';
    return {
      id: tile.id,
      jpeg,
      stale: !!tile.stale,
      boxes: (tile.boxes ?? []).map(toDetectionBox),
      people: tile.people ?? null,
      error,
    };
  });
}

// ---------------------------------------------------------------- tile poller

interface Subscriber {
  id: string;
  feature: string | undefined;
  deliver: (view: TileView) => void;
}

const subscribers = new Set<Subscriber>();
const pictureUrls = new Map<string, string>();
const lastSeen = new Map<string, { at: number; intervalMs: number | null }>();
let generation = 0;
let running = false;

function retire(url: string | undefined): void {
  if (url) setTimeout(() => URL.revokeObjectURL(url), REVOKE_DELAY_MS);
}

function forgetPicture(id: string): void {
  retire(pictureUrls.get(id));
  pictureUrls.delete(id);
  lastSeen.delete(id);
}

function deliverAll(id: string, feature: string | undefined, view: TileView): void {
  for (const sub of subscribers) {
    if (sub.id === id && sub.feature === feature) sub.deliver(view);
  }
}

function noPicture(error: string): TileView {
  return { picture: null, boxes: [], people: null, stale: false, error, intervalMs: null };
}

async function askOnce(ids: string[], feature: string | undefined): Promise<void> {
  try {
    const body = await getBytes('/cameras/tiles', {
      ids: ids.join(','),
      ...(feature ? { feature } : {}),
      width: TILE_WIDTH,
      fps: TILE_FPS,
    });
    const answered = new Set<string>();
    for (const tile of parseTiles(body)) {
      answered.add(tile.id);
      let picture: string | null = null;
      if (tile.jpeg) {
        retire(pictureUrls.get(tile.id));
        picture = URL.createObjectURL(new Blob([tile.jpeg as BlobPart], { type: 'image/jpeg' }));
        pictureUrls.set(tile.id, picture);
      } else {
        forgetPicture(tile.id);
      }
      const now = performance.now();
      const before = lastSeen.get(tile.id);
      const intervalMs = picture && before ? now - before.at : null;
      if (picture) lastSeen.set(tile.id, { at: now, intervalMs: intervalMs ?? before?.intervalMs ?? null });
      deliverAll(tile.id, feature, {
        picture,
        boxes: tile.boxes,
        people: tile.people,
        stale: tile.stale,
        error: tile.error,
        intervalMs: intervalMs ?? before?.intervalMs ?? null,
      });
    }
    // A camera the answer did not mention has no picture. Say so.
    for (const id of ids) {
      if (answered.has(id)) continue;
      forgetPicture(id);
      deliverAll(id, feature, noPicture('no picture'));
    }
  } catch (error) {
    // The whole call failed (offline, the site is off, 5xx). No tile keeps
    // showing its last picture as if it were current.
    const reason = error instanceof ApiError && error.identityMismatch ? 'identity' : 'unreachable';
    for (const id of ids) {
      forgetPicture(id);
      deliverAll(id, feature, noPicture(reason));
    }
  }
}

/** How often a waiting tile poll looks again for a free turn. */
const SPARE_TURN_CHECK_MS = 100;

/** Wait until nothing else is queued for the relay. Pictures use only the
 *  turns the page's own data leaves over: with the two competing equally, the
 *  pictures kept the five-a-second relay full and the page's data waited
 *  until it timed out (2 Dec 2026). Gives up with false once nobody watches. */
async function spareTurn(mine: number): Promise<boolean> {
  while (relayQueueLength() > 0) {
    if (subscribers.size === 0 || mine !== generation) return false;
    await new Promise((resolve) => setTimeout(resolve, SPARE_TURN_CHECK_MS));
  }
  return subscribers.size > 0 && mine === generation;
}

async function cycle(mine: number): Promise<void> {
  const byFeature = new Map<string | undefined, Set<string>>();
  for (const sub of subscribers) {
    const set = byFeature.get(sub.feature) ?? new Set<string>();
    set.add(sub.id);
    byFeature.set(sub.feature, set);
  }
  for (const [feature, set] of byFeature) {
    const ids = [...set];
    for (let i = 0; i < ids.length; i += MAX_TILES_PER_CALL) {
      if (!(await spareTurn(mine))) return;
      await askOnce(ids.slice(i, i + MAX_TILES_PER_CALL), feature);
    }
  }
}

async function loop(mine: number): Promise<void> {
  running = true;
  try {
    while (subscribers.size > 0 && mine === generation) {
      const started = performance.now();
      await cycle(mine);
      const wait = TILE_MIN_INTERVAL_MS - (performance.now() - started);
      if (wait > 0) await new Promise((resolve) => setTimeout(resolve, wait));
    }
  } finally {
    running = false;
  }
}

/** Ask to be told each time the picture for camera `id` changes. Call it only
 *  for a tile that is on screen, and call the returned function the moment it
 *  is not: with nobody watching the poller stops and asks for nothing.
 *  `feature` is the overlay the page wants boxes for, if any. */
export function watchTile(
  id: string,
  feature: string | undefined,
  deliver: (view: TileView) => void,
): () => void {
  const sub: Subscriber = { id, feature, deliver };
  subscribers.add(sub);
  if (!running) void loop(++generation);
  return () => {
    subscribers.delete(sub);
    for (const other of subscribers) if (other.id === id) return;
    forgetPicture(id);
  };
}

// ------------------------------------------------------------------ live view

/** Why a live view ended. `failed` is the stream not starting or breaking. */
export type LiveEnd =
  | { reason: 'paused' | 'budget' | 'slots' | 'closed'; until: Instant | null }
  | { reason: 'failed'; until: null };

/** Cuts the camera's MJPEG (parts of `--vgframe`, each with a Content-Length)
 *  into pictures, however the bytes arrive. */
export class MjpegParser {
  private buffer = new Uint8Array(0);

  push(chunk: Uint8Array): Uint8Array[] {
    const joined = new Uint8Array(this.buffer.length + chunk.length);
    joined.set(this.buffer, 0);
    joined.set(chunk, this.buffer.length);
    this.buffer = joined;
    const out: Uint8Array[] = [];
    for (;;) {
      const end = this.findHeaderEnd();
      if (end < 0) break;
      const header = new TextDecoder().decode(this.buffer.subarray(0, end));
      const length = /content-length:\s*(\d+)/i.exec(header)?.[1];
      if (!length) {
        // A part we cannot size: drop its header and look for the next one.
        this.buffer = this.buffer.slice(end + 4);
        continue;
      }
      const start = end + 4;
      const size = Number(length);
      if (this.buffer.length < start + size) break;
      out.push(this.buffer.slice(start, start + size));
      this.buffer = this.buffer.slice(start + size);
    }
    return out;
  }

  /** Where the blank line that ends a part's headers starts, or -1. */
  private findHeaderEnd(): number {
    const b = this.buffer;
    for (let i = 0; i + 3 < b.length; i++) {
      if (b[i] === 0x0d && b[i + 1] === 0x0a && b[i + 2] === 0x0d && b[i + 3] === 0x0a) return i;
    }
    return -1;
  }
}

function asInstant(value: unknown): Instant | null {
  if (!value || typeof value !== 'object') return null;
  const v = value as { utc?: string; tzOffsetMinutes?: number; tz_offset_minutes?: number };
  if (typeof v.utc !== 'string') return null;
  return { utc: v.utc, tzOffsetMinutes: v.tzOffsetMinutes ?? v.tz_offset_minutes ?? 0 };
}

/** Open the enlarged live view. `onPicture` gets a Blob URL for each picture
 *  as it arrives; `onEnd` says why it stopped. Returns the function that
 *  closes it (which lets go of the last picture). */
export function openLiveView(
  cameraId: string,
  onPicture: (url: string) => void,
  onEnd: (end: LiveEnd) => void,
): () => void {
  const controller = new AbortController();
  const parser = new MjpegParser();
  let current: string | null = null;
  let ended = false;
  const finish = (end: LiveEnd) => {
    if (ended || controller.signal.aborted) return;
    ended = true;
    onEnd(end);
  };

  void relayStream(
    `/cameras/${encodeURIComponent(cameraId)}/stream`,
    authHeaders(),
    (kind, payload) => {
      if (controller.signal.aborted) return;
      if (kind === KIND_HEAD) {
        try {
          const head = JSON.parse(new TextDecoder().decode(payload)) as { s?: number };
          if (head.s !== undefined && head.s !== 200) finish({ reason: 'failed', until: null });
        } catch {
          /* a head we cannot read says nothing; the pictures decide */
        }
      } else if (kind === KIND_DATA) {
        for (const jpeg of parser.push(payload)) {
          const url = URL.createObjectURL(new Blob([jpeg as BlobPart], { type: 'image/jpeg' }));
          retire(current ?? undefined);
          current = url;
          onPicture(url);
        }
      } else if (kind === KIND_END) {
        try {
          const end = JSON.parse(new TextDecoder().decode(payload)) as { end?: string; until?: unknown };
          const reason = end.end === 'paused' || end.end === 'budget' || end.end === 'slots'
            ? end.end : 'closed';
          finish({ reason, until: asInstant(end.until) });
        } catch {
          finish({ reason: 'closed', until: null });
        }
      }
    },
    controller.signal,
  ).then(
    () => finish({ reason: 'closed', until: null }),
    () => finish({ reason: 'failed', until: null }),
  );

  return () => {
    controller.abort();
    retire(current ?? undefined);
    current = null;
  };
}
