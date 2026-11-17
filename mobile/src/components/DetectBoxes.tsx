/** The "glow" look for live person and face boxes: a colour of their own,
 *  L-shaped corner brackets with a soft glow, a faint outline, and - only
 *  where a page allows names - a name card with a live face picture.
 *
 *  What it must never do (AGENTS.md):
 *   - A face names a person; the card's status dot keeps that meaning (green
 *     identified, amber no match, blue matched by clothing). The box colour
 *     is only "which body", and says nothing about identity (rule 1).
 *   - The colour follows the BODY between polls, by trackId or by overlap with
 *     the previous poll's boxes. Never by name: a name is a per-frame
 *     annotation, not a binding carried forward (rule 2).
 *   - The face picture is cut live from the picture the frame is showing right
 *     now. Nothing is stored and the engine is never asked for an image.
 *   - No score is invented: a face that was seen but not matched shows none
 *     (rule 5).
 *
 *  Geometry arrives as percentages of the picture (rule 6) and is drawn in the
 *  stage, which is pinned dir="ltr". */

import { useEffect, useMemo, useRef } from 'react';
import { useT } from '@/app/LanguageContext';
import { identifiedByFace } from '@/services/format';
import type { DetectionBox } from '@/types';

export const PALETTE = [
  '#f5c400', // yellow
  '#22d3ee', // cyan
  '#f0569b', // pink
  '#ff7a2f', // orange
  '#4ade80', // green
  '#a78bfa', // purple
  '#60a5fa', // blue
] as const;

/** Whether the glow look draws this box. Plates, weapons and the rest keep
 *  their own look and meaning colours. */
export function isBodyBox(b: DetectionBox): boolean {
  return (b.kind === 'person' || b.kind === 'face' || b.kind === 'match') && b.color !== 'red';
}

interface Remembered {
  id: string;
  trackId?: string;
  colour: number;
  x: number;
  y: number;
  w: number;
  h: number;
  seen: number;
}

export interface BodyBox {
  id: string;
  colour: string;
  box: DetectionBox;
}

/** How long a body that vanished is remembered, so one missed poll does not
 *  change its colour when it comes back. */
const GHOST_MS = 2_000;

function hashIndex(text: string): number {
  let h = 0;
  for (let i = 0; i < text.length; i++) h = (h * 31 + text.charCodeAt(i)) >>> 0;
  return h % PALETTE.length;
}

function overlap(a: Remembered, b: DetectionBox): number {
  const ix = Math.max(0, Math.min(a.x + a.w, b.x + b.w) - Math.max(a.x, b.x));
  const iy = Math.max(0, Math.min(a.y + a.h, b.y + b.h) - Math.max(a.y, b.y));
  const inter = ix * iy;
  const union = a.w * a.h + b.w * b.h - inter;
  return union > 0 ? inter / union : 0;
}

function centreCost(a: Remembered, b: DetectionBox): number {
  const dx = a.x + a.w / 2 - (b.x + b.w / 2);
  const dy = a.y + a.h / 2 - (b.y + b.h / 2);
  return Math.hypot(dx, dy) / Math.max(a.w, a.h, b.w, b.h, 0.001);
}

/** Gives each body box a colour that stays with that body from poll to poll. */
export function useBodyColours(boxes: DetectionBox[]): BodyBox[] {
  const memory = useRef<Remembered[]>([]);
  const counter = useRef(0);
  // The pass below changes the refs, so it must run once per poll. Caching on
  // the boxes array keeps React's double render (StrictMode) from running it twice.
  const cache = useRef<{ boxes: DetectionBox[]; out: BodyBox[] } | null>(null);

  return useMemo(() => {
    if (cache.current && cache.current.boxes === boxes) return cache.current.out;
    const now = performance.now();
    const before = memory.current.filter((m) => now - m.seen <= GHOST_MS);
    const taken = new Set<string>();
    const out: Array<BodyBox | null> = boxes.map(() => null);
    const kept: Remembered[] = [];

    const accept = (i: number, from: Remembered | null) => {
      const b = boxes[i];
      const colour = from
        ? from.colour
        : b.trackId
          ? hashIndex(b.trackId)
          : leastUsed(kept);
      const id = from ? from.id : b.trackId ? `t:${b.trackId}` : `b:${counter.current++}`;
      if (from) taken.add(from.id);
      kept.push({ id, trackId: b.trackId, colour, x: b.x, y: b.y, w: b.w, h: b.h, seen: now });
      out[i] = { id, colour: PALETTE[colour], box: b };
    };

    // A track id is the body's own identity: match on it first.
    boxes.forEach((b, i) => {
      if (!b.trackId) return;
      const same = before.find((m) => m.trackId === b.trackId && !taken.has(m.id));
      accept(i, same ?? null);
    });

    // The rest follow the previous poll by overlap, then by how near the centres are.
    const pairs: Array<{ i: number; m: Remembered; cost: number }> = [];
    boxes.forEach((b, i) => {
      if (out[i]) return;
      for (const m of before) {
        if (m.trackId || taken.has(m.id)) continue;
        const iou = overlap(m, b);
        const dist = centreCost(m, b);
        if (iou >= 0.2 || dist < 0.6) pairs.push({ i, m, cost: dist - iou });
      }
    });
    pairs.sort((a, b) => a.cost - b.cost);
    for (const p of pairs) {
      if (out[p.i] || taken.has(p.m.id)) continue;
      accept(p.i, p.m);
    }
    boxes.forEach((_, i) => {
      if (!out[i]) accept(i, null);
    });

    // Unmatched recent bodies stay remembered, for colour only.
    memory.current = [...kept, ...before.filter((m) => !taken.has(m.id))];
    cache.current = { boxes, out: out as BodyBox[] };
    return cache.current.out;
  }, [boxes]);
}

function leastUsed(kept: Remembered[]): number {
  const counts = PALETTE.map(() => 0);
  for (const k of kept) counts[k.colour] += 1;
  let best = 0;
  for (let i = 1; i < counts.length; i++) if (counts[i] < counts[best]) best = i;
  return best;
}

/* ---------- the status line on a card ---------- */

type Dot = 'green' | 'amber' | 'blue' | 'grey';

const DOT: Record<Dot, string> = {
  green: 'var(--det-green)',
  amber: 'var(--det-amber)',
  blue: 'var(--det-blue)',
  grey: '#9aa59f',
};

/** What a card says about a box. The dot keeps the old meaning. */
function status(
  b: DetectionBox,
): { dot: Dot; named: boolean; score: number | undefined; tooFar?: boolean } {
  // Found but too small to name: nobody was compared with it, so it must
  // not read "no match".
  if (b.kind === 'face' && b.tooFar) return { dot: 'amber', named: false, score: undefined, tooFar: true };
  const byFace = b.matchKind === 'face';
  if (byFace && identifiedByFace(b.name)) return { dot: 'green', named: true, score: b.score };
  if (b.kind !== 'face' && b.matchKind === 'appearance') {
    return { dot: 'blue', named: false, score: undefined };
  }
  // A body from the person detector: no face was looked at, so it can say
  // neither "no match" nor "face not visible" - only "a person", and how
  // sure the detector is of that.
  if (b.kind === 'person') return { dot: 'grey', named: false, score: b.personConfidence };
  return { dot: 'amber', named: false, score: undefined };
}

/* ---------- the live face picture ---------- */

/** Cuts the box's region out of the picture on screen right now. */
function drawFace(canvas: HTMLCanvasElement, img: HTMLImageElement, b: DetectionBox): boolean {
  const nw = img.naturalWidth;
  const nh = img.naturalHeight;
  if (!img.complete || nw <= 0 || nh <= 0) return false;
  const bw = (b.w / 100) * nw;
  const bh = (b.h / 100) * nh;
  const bx = (b.x / 100) * nw;
  const by = (b.y / 100) * nh;
  // A face is cut square around its centre; a whole body, square from the top.
  const side = Math.max(2, Math.min(b.kind === 'person' ? bw : Math.max(bw, bh), nw, nh));
  const cx = bx + bw / 2;
  const cy = b.kind === 'person' ? by + side / 2 : by + bh / 2;
  const sx = Math.min(Math.max(0, cx - side / 2), nw - side);
  const sy = Math.min(Math.max(0, cy - side / 2), nh - side);
  try {
    const ctx = canvas.getContext('2d');
    if (!ctx) return false;
    ctx.drawImage(img, sx, sy, side, side, 0, 0, canvas.width, canvas.height);
    return true;
  } catch {
    return false;
  }
}

function Silhouette() {
  return (
    <svg className="dbx__sil" viewBox="0 0 24 24" aria-hidden="true">
      <circle cx="12" cy="8.5" r="4" />
      <path d="M4 21c0-4.4 3.6-7 8-7s8 2.6 8 7z" />
    </svg>
  );
}

/* ---------- the boxes ---------- */

const CARD_PX = { height: 3.6, width: 13 }; // in em, for placing the card inside the picture

export function DetectBoxes({
  bodies,
  stage,
  large,
  cards,
  glideMs,
  getImage,
}: {
  bodies: BodyBox[];
  /** The picture's size in CSS pixels. */
  stage: { width: number; height: number };
  large: boolean;
  cards: boolean;
  /** How long a box takes to glide to its next place: the poll interval. */
  glideMs: number;
  /** The picture the frame is showing right now. */
  getImage: () => HTMLImageElement | null;
}) {
  const t = useT();
  const canvases = useRef(new Map<string, HTMLCanvasElement>());

  // A new poll, a new face picture: cut from whatever the frame shows now.
  useEffect(() => {
    if (!cards) return;
    const img = getImage();
    for (const body of bodies) {
      const canvas = canvases.current.get(body.id);
      if (!canvas) continue;
      // A failed cut clears the flag so the silhouette shows, not a stale picture.
      if (img && drawFace(canvas, img, body.box)) canvas.dataset.ok = '1';
      else delete canvas.dataset.ok;
    }
  }, [bodies, cards, getImage]);

  const fontPx = Math.max(9, Math.min(14, stage.width / 50));
  const thick = large ? 3 : 2;

  return (
    <>
      {bodies.map(({ id, colour, box: b }) => {
        const wPx = (b.w / 100) * stage.width;
        const hPx = (b.h / 100) * stage.height;
        const arm = Math.max(8, Math.min(22, Math.min(wPx, hPx) * 0.18));
        const st = cards ? status(b) : null;
        const topPx = (b.y / 100) * stage.height;
        const leftPx = (b.x / 100) * stage.width;
        const cardH = CARD_PX.height * fontPx + 6;
        const cardW = CARD_PX.width * fontPx;
        const inside = topPx < cardH;
        const alignRight = leftPx + cardW > stage.width && wPx > cardW * 0.5;

        return (
          <div
            key={id}
            className={`dbx${b.leaving ? ' is-leaving' : ''}`}
            style={{
              left: `${b.x}%`,
              top: `${b.y}%`,
              width: `${b.w}%`,
              height: `${b.h}%`,
              color: colour,
              ['--dbx-arm' as string]: `${arm}px`,
              ['--dbx-line' as string]: `${thick}px`,
              ['--dbx-glide' as string]: `${glideMs}ms`,
            }}
          >
            <i className="dbx__c dbx__c--tl" />
            <i className="dbx__c dbx__c--tr" />
            <i className="dbx__c dbx__c--bl" />
            <i className="dbx__c dbx__c--br" />

            {st && (
              <div
                className={`dbx__card${inside ? ' is-inside' : ''}${alignRight ? ' is-right' : ''}`}
                style={{ fontSize: fontPx }}
              >
                <span className="dbx__pic">
                  <Silhouette />
                  <canvas
                    width={64}
                    height={64}
                    ref={(el) => {
                      if (el) canvases.current.set(id, el);
                      else canvases.current.delete(id);
                    }}
                  />
                </span>
                <span className="dbx__txt">
                  <b className="dbx__name">{st.named ? b.name : t('v2.scene.det.unknown')}</b>
                  <span className="dbx__stat">
                    <i style={{ background: DOT[st.dot] }} />
                    {st.dot === 'green'
                      ? st.score !== undefined
                        ? t('v2.scene.det.identified', { score: String(Math.round(st.score * 100)) })
                        : t('v2.scene.det.identifiedNoScore')
                      : st.dot === 'blue'
                        ? t('v2.scene.det.byClothing')
                        : st.dot === 'grey'
                          ? st.score !== undefined
                            ? t('v2.scene.det.person', { score: String(Math.round(st.score * 100)) })
                            : t('v2.scene.det.personNoScore')
                          : st.tooFar
                            ? t('v2.scene.det.tooFar')
                            : t('v2.scene.det.noMatch')}
                  </span>
                </span>
              </div>
            )}
          </div>
        );
      })}
    </>
  );
}
