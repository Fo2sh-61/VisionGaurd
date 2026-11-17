/** The "glow" look for live plate boxes, after the plate-reading video
 *  Mohamed chose on 14 Nov 2026: corner brackets around the plate, a glowing
 *  outline on the plate itself, and a card above it joined by a thin line.
 *
 *  What the colours mean, and what they do not:
 *   - The brackets are cyan while the reader has found a plate but not read
 *     it yet, and green once it has. That says "read or not", nothing more.
 *     The one exception is a blacklisted car, which stays red: a green box
 *     around a car security must stop would read as "all clear".
 *   - Whether the car may come in is the card's status dot, and only the dot:
 *     green registered, amber no valid permit (not on the register, or its
 *     permit has expired), red blacklisted. It is the register's answer,
 *     exactly the colour the engine already sent (`boxColor`).
 *   - The number on the card is the plate reader's own confidence in what it
 *     read. A plate not read yet shows no number, because there is none.
 *
 *  Geometry arrives as percentages of the picture (rule 6) and is drawn in
 *  CameraFrame's stage, which is pinned dir="ltr". */

import { useLayoutEffect, useMemo, useRef, useState } from 'react';
import { useT } from '@/app/LanguageContext';
import { plateWidthTone } from '@/services/format';
import type { BoxColor, DetectionBox } from '@/types';

/** Whether the plate look draws this box. */
export function isPlateBox(b: DetectionBox): boolean {
  return b.kind === 'plate';
}

const DOT: Record<BoxColor, string> = {
  green: 'var(--det-green)',
  amber: 'var(--det-amber)',
  red: 'var(--det-red)',
  blue: 'var(--det-blue)',
};

const STATUS: Record<BoxColor, 'registered' | 'noPermit' | 'blacklisted'> = {
  green: 'registered',
  amber: 'noPermit',
  red: 'blacklisted',
  // A plate is never blue (`boxColor`); if one ever were, it is not "registered".
  blue: 'noPermit',
};

/** First-render card sizes, in em of the card's font. Only a starting guess:
 *  each card is measured once drawn, and placed again by its real size. */
const GUESS_EM = { read: { w: 15, h: 3.5 }, reading: { w: 12, h: 1.8 } };
const GAP_PX = 6;

/** Gives each plate a key that follows it from poll to poll by position.
 *  Not by its text: a raw read can change by a character between polls, and
 *  the box must glide rather than start over. */
function useFollowKeys(plates: DetectionBox[]): string[] {
  const before = useRef<Array<{ key: string; cx: number; cy: number; size: number }>>([]);
  const counter = useRef(0);
  // Runs once per poll; caching on the array keeps StrictMode's double render
  // from handing out a second set of keys.
  const cache = useRef<{ plates: DetectionBox[]; keys: string[] } | null>(null);

  return useMemo(() => {
    if (cache.current && cache.current.plates === plates) return cache.current.keys;
    const taken = new Set<string>();
    const now = plates.map((b) => ({ cx: b.x + b.w / 2, cy: b.y + b.h / 2, size: Math.max(b.w, b.h, 0.5) }));
    const keys = now.map((p) => {
      let best: string | null = null;
      let bestDist = Infinity;
      for (const old of before.current) {
        if (taken.has(old.key)) continue;
        const dist = Math.hypot(old.cx - p.cx, old.cy - p.cy);
        // A car moves a few plate-widths between polls at most.
        if (dist < Math.max(p.size, old.size) * 3 && dist < bestDist) {
          best = old.key;
          bestDist = dist;
        }
      }
      const key = best ?? `pl${counter.current++}`;
      taken.add(key);
      return key;
    });
    before.current = now.map((p, i) => ({ key: keys[i], ...p }));
    cache.current = { plates, keys };
    return keys;
  }, [plates]);
}

export function PlateGlow({
  plates,
  stage,
  large,
  glideMs,
}: {
  plates: DetectionBox[];
  /** The picture's size in CSS pixels. */
  stage: { width: number; height: number };
  large: boolean;
  /** How long a box takes to glide to its next place: the poll interval. */
  glideMs: number;
}) {
  const t = useT();
  const keys = useFollowKeys(plates);

  // The cards' real sizes, measured after they are drawn.
  const cards = useRef(new Map<string, HTMLDivElement>());
  const [sizes, setSizes] = useState<Record<string, { w: number; h: number }>>({});
  useLayoutEffect(() => {
    let changed = false;
    const next: Record<string, { w: number; h: number }> = {};
    for (const key of keys) {
      const el = cards.current.get(key);
      if (!el) continue;
      const w = el.offsetWidth;
      const h = el.offsetHeight;
      const old = sizes[key];
      next[key] = { w, h };
      if (!old || Math.abs(old.w - w) > 1 || Math.abs(old.h - h) > 1) changed = true;
    }
    if (changed || Object.keys(sizes).length !== Object.keys(next).length) setSizes(next);
  });

  if (stage.width <= 0 || stage.height <= 0) return null;

  const fontPx = Math.max(10, Math.min(15, stage.width / 46));
  const thick = large ? 3 : 2;

  return (
    <>
      {plates.map((b, i) => {
        const key = keys[i];
        const read = b.plateText !== undefined;

        // The plate, in picture pixels.
        const px = (b.x / 100) * stage.width;
        const py = (b.y / 100) * stage.height;
        const pw = (b.w / 100) * stage.width;
        const ph = (b.h / 100) * stage.height;

        // The bracketed area: the plate with room around it, kept in the picture.
        const padX = Math.max(8, pw * 0.35);
        const padY = Math.max(8, ph * 0.9);
        const fx = Math.max(0, px - padX);
        const fy = Math.max(0, py - padY);
        const fw = Math.min(stage.width, px + pw + padX) - fx;
        const fh = Math.min(stage.height, py + ph + padY) - fy;
        const arm = Math.max(7, Math.min(18, Math.min(fw, fh) * 0.28));

        // The card: centred over the plate, above the brackets when it fits,
        // under them when the plate is near the top edge, never outside the
        // picture. Placed by its measured size once it has one.
        const guess = read ? GUESS_EM.read : GUESS_EM.reading;
        const cardW = sizes[key]?.w ?? guess.w * fontPx;
        const cardH = sizes[key]?.h ?? guess.h * fontPx;
        // Like the video, the card floats a little above the car, with the line
        // running down to the plate. How far is only a look, scaled to the
        // plate, and given up first when the picture has no room.
        const lift = Math.min(pw * 2.2, stage.height * 0.2);
        const above = fy - GAP_PX - cardH >= 0;
        const cardTop = above
          ? Math.max(0, fy - GAP_PX - cardH - lift)
          : Math.min(fy + fh + GAP_PX, stage.height - cardH);
        const centre = px + pw / 2;
        const cardLeft = Math.max(0, Math.min(stage.width - cardW, centre - cardW / 2));

        // The thin line from the card to the plate.
        const stemTop = above ? cardTop + cardH : py + ph;
        const stemBottom = above ? py : cardTop;

        // The aiming aid sits right of the brackets, or left of them when the
        // plate is at the right edge of the picture.
        const pxLabelW = 4 * fontPx * 0.8;
        const pxLeft = fx + fw + 3 + pxLabelW <= stage.width ? fx + fw + 3 : Math.max(0, fx - 3 - pxLabelW);

        const tone = b.color === 'red' ? 'red' : read ? 'green' : 'cyan';
        const status = STATUS[b.color];

        return (
          <div
            key={key}
            className={`pgx pgx--${tone}${b.leaving ? ' is-leaving' : ''}`}
            style={{
              ['--pgx-arm' as string]: `${arm}px`,
              ['--pgx-line' as string]: `${thick}px`,
              ['--pgx-glide' as string]: `${glideMs}ms`,
            }}
          >
            <div className="pgx__frame" style={{ left: fx, top: fy, width: fw, height: fh }}>
              <i className="pgx__c pgx__c--tl" />
              <i className="pgx__c pgx__c--tr" />
              <i className="pgx__c pgx__c--bl" />
              <i className="pgx__c pgx__c--br" />
            </div>

            <div
              className={`pgx__plate${read ? '' : ' is-reading'}`}
              style={{ left: px, top: py, width: pw, height: ph }}
            />

            {stemBottom - stemTop > 1 && (
              <div className="pgx__stem" style={{ left: centre, top: stemTop, height: stemBottom - stemTop }} />
            )}

            {/* The aiming aid, kept from the stock look: how wide the plate is
                in the camera's own pixels, so an installer can tell whether
                the camera is close enough to read at all. */}
            {b.plateWidthPx !== undefined && (
              <span
                className="pgx__px"
                style={{
                  left: pxLeft,
                  top: fy + fh - fontPx * 1.2,
                  fontSize: fontPx * 0.8,
                  color: DOT[plateWidthTone(b.plateWidthPx)],
                }}
              >
                {b.plateWidthPx}px
              </span>
            )}

            <div
              ref={(el) => {
                if (el) cards.current.set(key, el);
                else cards.current.delete(key);
              }}
              className={read ? 'pgx__card' : 'pgx__tag'}
              style={{ left: cardLeft, top: cardTop, fontSize: fontPx }}
              dir={read ? undefined : 'auto'}
            >
              {read ? (
                <>
                  <b className="pgx__num" dir="auto">{b.plateText}</b>
                  <span className="pgx__stat" dir="auto">
                    <i style={{ background: DOT[b.color] }} />
                    {t(`v2.scene.plate.${status}`)}
                    {b.plateConfidence !== undefined && (
                      <>
                        {' · '}
                        {t('v2.scene.plate.read', { score: String(Math.round(b.plateConfidence * 100)) })}
                      </>
                    )}
                  </span>
                </>
              ) : (
                t('v2.scene.plate.reading')
              )}
            </div>
          </div>
        );
      })}
    </>
  );
}
