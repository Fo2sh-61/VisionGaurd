/** A camera picture with its restricted zones and the zone-entry animation.
 *
 *  What it draws, from the reference clip Mohamed liked:
 *
 *    - each zone as a red hatched fill with a glowing dashed edge and a
 *      RESTRICTED ZONE chip at its top corner (grey while it is not watched);
 *    - every body in view with faint white corner brackets and a dot at the
 *      feet;
 *    - a body whose FEET are inside a watched zone: red brackets, a pulsing
 *      ring under the feet, and a chip above it - ENTERED ZONE for the first
 *      two seconds after stepping in, IN ZONE while it stays;
 *    - a status panel, top right: a green ZONE CLEAR pill that flips to a red
 *      ALERT pill, "In zone now" and "Entries today", and a small +1 that
 *      floats up when a new entry is logged.
 *
 *  **None of the "who is inside" is decided here.** The engine's restricted-
 *  zone overlay (`feature="intrusion"`) sends every body with the zones its
 *  feet are inside and when it stepped in - the zones feature's own decision,
 *  with its schedule and pause applied. This file only draws it. A paused zone
 *  therefore never flags anybody, and a body is never marked from a guess in
 *  the browser. "Just entered" is the engine's `enteredAt` against the
 *  engine's own frame time, so a wrong clock on this computer cannot change it.
 *
 *  Everything is positioned in fractions of the PICTURE (the stage inside
 *  `CameraFrame`), never pixels (rule 6). It draws no name, ever: a body is a
 *  body (rule 1). Zone geometry and the day's entry counts come from the zones
 *  endpoint, one shared poll for every scene on the page.
 *
 *  Props:
 *    camera   the camera to show
 *    variant  'card' | 'tile'  compact: no RESTRICTED ZONE chip, no panel
 *             'detail' | 'wall' full: chip and status panel
 *    zoneId   draw only this zone (and count only it); default every zone of
 *             the camera
 *    panel    force the status panel on or off (default: on for detail/wall) */

import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from 'react';
import type { CSSProperties, ReactNode } from 'react';
import { useT } from '@/app/LanguageContext';
import { getZoneCards } from '@/services/api';
import type { MessageKey } from '@/i18n';
import type { Camera, DetectionBox, ZoneCard } from '@/types';
import { CameraFrame } from './CameraFrame';
import type { SmoothBox } from './smoothBoxes';
import type { PictureState } from './CameraFrame';
import { liveBadge } from '@/services/liveWords';

export type ZoneSceneVariant = 'card' | 'tile' | 'detail' | 'wall';

/** How long after stepping in a body wears ENTERED ZONE before IN ZONE. */
const ENTERED_SECONDS = 2;

/** How long LEFT ZONE shows on a body that stepped out of a zone. */
const LEFT_MS = 2_000;

/** How long the zone flashes when somebody steps in. Matches the keyframes. */
const FLASH_MS = 1_000;

/** How long the +1 stays before it is gone. Matches the keyframes. */
const POP_MS = 1_800;

/** How often the zones are asked for again. Geometry hardly ever changes; the
 *  counts move once a visit is confirmed. */
const ZONES_REFRESH_MS = 3_000;

/* ---------- one shared poll of the zones ---------- */

interface ZonesState {
  cards: ZoneCard[] | null;
  failed: boolean;
}

let zonesState: ZonesState = { cards: null, failed: false };
const zonesListeners = new Set<() => void>();
let zonesTimer: ReturnType<typeof setInterval> | undefined;

function loadZones(): void {
  if (document.visibilityState === 'hidden') return;
  // Language only changes the wording of fields this file does not read.
  getZoneCards('en')
    .then((cards) => {
      zonesState = { cards, failed: false };
    })
    .catch(() => {
      zonesState = { cards: zonesState.cards, failed: true };
    })
    .finally(() => zonesListeners.forEach((l) => l()));
}

function subscribeZones(listener: () => void): () => void {
  zonesListeners.add(listener);
  if (zonesListeners.size === 1) {
    loadZones();
    zonesTimer = setInterval(loadZones, ZONES_REFRESH_MS);
  }
  return () => {
    zonesListeners.delete(listener);
    if (zonesListeners.size === 0) clearInterval(zonesTimer);
  };
}

const readZones = (): ZonesState => zonesState;

/* ---------- geometry helpers ---------- */

const pointsOf = (zone: ZoneCard): string =>
  zone.polygon.map((p) => `${p.x * 100},${p.y * 100}`).join(' ');

const clipOf = (zone: ZoneCard): string =>
  `polygon(${zone.polygon.map((p) => `${p.x * 100}% ${p.y * 100}%`).join(', ')})`;

/** The corner the RESTRICTED ZONE chip hangs from: the highest vertex, the
 *  leftmost of those. */
function topCorner(zone: ZoneCard): { x: number; y: number } {
  return zone.polygon.reduce((best, p) =>
    p.y < best.y || (p.y === best.y && p.x < best.x) ? p : best,
  );
}

/** A zone is watched when the engine says it answered: someone inside, or
 *  clear. Paused, outside its hours, camera offline and detector stopped are
 *  not the same as clear, and are drawn grey. */
const isWatched = (zone: ZoneCard): boolean =>
  zone.status === 'personInZone' || zone.status === 'clear';

/** Seconds between two instants, or null when either is missing. */
function secondsBetween(later?: string, earlier?: string): number | null {
  if (!later || !earlier) return null;
  const a = Date.parse(later);
  const b = Date.parse(earlier);
  return Number.isFinite(a) && Number.isFinite(b) ? (a - b) / 1000 : null;
}

/* ---------- the layer drawn over the picture ---------- */

function Warning(): ReactNode {
  return (
    <svg className="zscene__warn" viewBox="0 0 24 24" aria-hidden="true">
      <path d="M12 3 2 21h20L12 3Z" fill="currentColor" />
      <path d="M12 9.5v5" stroke="#e5564a" strokeWidth="2.4" strokeLinecap="round" />
      <circle cx="12" cy="17.6" r="1.3" fill="#e5564a" />
    </svg>
  );
}

function ZoneLayer({
  zones,
  boxes,
  drawn,
  glideMs,
  at,
  polled,
  variant,
  showPanel,
  entriesKnown,
}: {
  zones: ZoneCard[];
  /** The engine's boxes: what is counted. */
  boxes: DetectionBox[];
  /** The same boxes as drawn, gliding and fading. Never counted. */
  drawn: SmoothBox[];
  glideMs: number;
  at?: string;
  polled: boolean;
  variant: ZoneSceneVariant;
  showPanel: boolean;
  entriesKnown: boolean;
}) {
  const t = useT();
  const full = variant === 'detail' || variant === 'wall';

  const watchedIds = new Set(zones.filter(isWatched).map((z) => z.id));
  const inside = (b: DetectionBox): boolean =>
    !!b.zoneIds?.some((id) => watchedIds.has(id));

  // How many are in a zone right now. From the same poll as the red brackets
  // when one has answered, so the pill and the picture never disagree; the
  // zones' own count until then.
  const bodiesInside = boxes.filter(inside).length;
  const countFromZones = zones
    .filter(isWatched)
    .reduce((n, z) => n + (z.inZoneNow ?? 0), 0);
  const inNow = watchedIds.size === 0 ? null : polled ? bodiesInside : countFromZones;

  // Entries logged today, and a +1 the moment the total goes up. The first
  // reading is a baseline, not an entry.
  const total = entriesKnown ? zones.reduce((n, z) => n + z.detectionsToday, 0) : null;
  const lastTotal = useRef<number | null>(null);
  const [pop, setPop] = useState<{ id: number; shown: boolean }>({ id: 0, shown: false });
  useEffect(() => {
    if (total === null) return;
    const before = lastTotal.current;
    lastTotal.current = total;
    if (before === null || total <= before) return;
    setPop((p) => ({ id: p.id + 1, shown: true }));
    const timer = setTimeout(() => setPop((p) => ({ ...p, shown: false })), POP_MS);
    return () => clearTimeout(timer);
  }, [total]);

  // Who stepped OUT of a zone, from the engine's own per-body decision: a
  // body (same drawn key) that was inside on the last answer and is outside
  // now. It wears LEFT ZONE for LEFT_MS (Mohamed, 15 Nov 2026). Keys are
  // positions followed from answer to answer, never who anybody is.
  const wasInside = useRef(new Map<string, boolean>());
  const leftAt = useRef(new Map<string, number>());
  const [, setLeftTick] = useState(0);
  const now = performance.now();
  for (const b of drawn) {
    if (b.leaving) continue;
    const here = inside(b);
    if (wasInside.current.get(b.key) && !here) leftAt.current.set(b.key, now);
    if (here) leftAt.current.delete(b.key);
    wasInside.current.set(b.key, here);
  }
  for (const [key, when] of leftAt.current) {
    if (now - when >= LEFT_MS) leftAt.current.delete(key);
  }
  const anyLeft = leftAt.current.size > 0;
  useEffect(() => {
    if (!anyLeft) return;
    const timer = setTimeout(() => setLeftTick((n) => n + 1), LEFT_MS);
    return () => clearTimeout(timer);
  }, [anyLeft, drawn]);

  // The zone flashes whenever more bodies are inside than on the last answer.
  const lastInside = useRef(0);
  const [flash, setFlash] = useState(0);
  useEffect(() => {
    const before = lastInside.current;
    lastInside.current = bodiesInside;
    if (bodiesInside > before) setFlash((n) => n + 1);
  }, [bodiesInside]);
  const [flashing, setFlashing] = useState(false);
  useEffect(() => {
    if (flash === 0) return;
    setFlashing(true);
    const timer = setTimeout(() => setFlashing(false), FLASH_MS);
    return () => clearTimeout(timer);
  }, [flash]);

  // The first non-watched status stands for the camera when nothing is being
  // watched: Paused, Outside its hours, Camera offline, Not being watched.
  const idleStatus = zones[0]?.status;

  const pill =
    watchedIds.size === 0 || inNow === null
      ? 'idle'
      : inNow > 0
        ? 'alert'
        : 'clear';

  return (
    <div className={`zscene zscene--${variant}`}>
      {zones.map((zone) => {
        const watched = isWatched(zone);
        const hot = zone.status === 'personInZone';
        const corner = topCorner(zone);
        const flip = corner.x > 0.62;
        const below = corner.y < 0.12;
        return (
          <div key={zone.id} className={`zscene__zone${watched ? '' : ' is-idle'}${hot ? ' is-hot' : ''}`}>
            <div className="zscene__fill" style={{ clipPath: clipOf(zone) }} />
            {watched && flashing && (
              <div key={flash} className="zscene__flash" style={{ clipPath: clipOf(zone) }} />
            )}
            <svg
              className="zscene__edge"
              viewBox="0 0 100 100"
              preserveAspectRatio="none"
              aria-hidden="true"
            >
              <polygon points={pointsOf(zone)} vectorEffect="non-scaling-stroke" />
            </svg>
            {full && (
              <span
                className={`zscene__tag${flip ? ' is-flipped' : ''}${below ? ' is-below' : ''}`}
                style={{ left: `${corner.x * 100}%`, top: `${corner.y * 100}%` }}
              >
                <Warning />
                {t('v2.scene.restrictedZone')}
              </span>
            )}
          </div>
        );
      })}

      {drawn.map((b) => {
        const here = inside(b);
        const age = here ? secondsBetween(at, b.enteredAtUtc) : null;
        // ENTERED ZONE only when the engine's clock says so; without a time
        // it is IN ZONE, which is true either way.
        const fresh = age !== null && age >= 0 && age < ENTERED_SECONDS;
        const left = !here && leftAt.current.has(b.key);
        const footX = b.x + b.w / 2;
        const footY = b.y + b.h;
        return (
          <div key={b.key}
            className={`zscene__who${here ? ' is-in' : ''}${here && fresh ? ' is-fresh' : ''}${left ? ' is-left' : ''}${b.leaving ? ' is-leaving' : ''}`}
            style={{ ['--move' as string]: `${glideMs}ms` }}>
            <div
              className="zscene__body"
              style={{ left: `${b.x}%`, top: `${b.y}%`, width: `${b.w}%`, height: `${b.h}%` }}
            >
              <i className="zscene__c zscene__c--tl" />
              <i className="zscene__c zscene__c--tr" />
              <i className="zscene__c zscene__c--bl" />
              <i className="zscene__c zscene__c--br" />
              {here && variant !== 'tile' && (
                <span key={fresh ? 'entered' : 'inzone'} className="zscene__chip">
                  <Warning />
                  {fresh ? t('v2.scene.enteredZone') : t('v2.scene.inZone')}
                </span>
              )}
              {left && variant !== 'tile' && (
                <span key="left" className="zscene__chip zscene__chip--left">
                  {t('v2.scene.leftZone')}
                </span>
              )}
            </div>
            <span className="zscene__foot" style={{ left: `${footX}%`, top: `${footY}%` }} />
            {here && (
              <span
                className="zscene__ring"
                style={
                  {
                    left: `${footX}%`,
                    top: `${footY}%`,
                    width: `${Math.max(b.w * 1.15, 3)}%`,
                  } as CSSProperties
                }
              />
            )}
          </div>
        );
      })}

      {showPanel && zones.length > 0 && (
        <div className="zscene__panel">
          <div className={`zscene__pill zscene__pill--${pill}`}>
            {pill === 'alert' ? <Warning /> : <span className="zscene__pilldot" />}
            <span>
              {pill === 'alert'
                ? t('v2.scene.alertInZone')
                : pill === 'clear'
                  ? t('v2.scene.zoneClear')
                  : idleStatus
                    ? t(`zones.status.${idleStatus}` as MessageKey)
                    : ''}
            </span>
          </div>
          <div className="zscene__counts">
            <div className="zscene__count">
              <span className="zscene__label">{t('v2.scene.inZoneNow')}</span>
              <b className={inNow !== null && inNow > 0 ? 'is-hot' : ''}>
                {inNow === null ? '—' : inNow}
              </b>
            </div>
            <div className="zscene__count">
              <span className="zscene__label">{t('v2.scene.entriesToday')}</span>
              <b>{total === null ? '—' : total}</b>
              {pop.shown && (
                <i key={pop.id} className="zscene__plus" aria-hidden="true">
                  +1
                </i>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

/* ---------- the scene ---------- */

export function ZoneScene({
  camera,
  variant,
  zoneId,
  panel,
  fill,
  onState,
  quiet,
}: {
  camera: Camera;
  variant: ZoneSceneVariant;
  zoneId?: string;
  panel?: boolean;
  /** Fill the positioned parent instead of taking the picture's own shape.
   *  Default: on for 'tile', off for the rest. */
  fill?: boolean;
  /** Told whenever the state of the picture changes. */
  onState?: (state: PictureState) => void;
  /** Look without raising the camera's analysis rate. The Cameras grid and
   *  wall set it: sixteen tiles must not make sixteen cameras work harder. */
  quiet?: boolean;
}) {
  const t = useT();
  const [picture, setPicture] = useState<PictureState>('none');
  const tellState = useCallback(
    (next: PictureState) => {
      setPicture(next);
      onState?.(next);
    },
    [onState],
  );
  const fills = fill ?? variant === 'tile';
  const { cards, failed } = useSyncExternalStore(subscribeZones, readZones);

  const zones = (cards ?? []).filter(
    (z) => z.cameraId === camera.id && !z.deleted && (!zoneId || z.id === zoneId),
  );
  const full = variant === 'detail' || variant === 'wall';

  return (
    <div
      className="zscene-wrap"
      style={fills ? { position: 'absolute', inset: 0 } : { position: 'relative' }}
    >
      <CameraFrame
        camera={camera}
        fill={fills}
        chrome={false}
        notices={variant === 'detail' || variant === 'wall'}
        onState={tellState}
        size={full ? 'lg' : 'sm'}
        feature="intrusion"
        live={variant === 'detail'}
        tileOverlay={variant !== 'detail'}
        drawBoxes={false}
        badge={null}
        quiet={quiet}
        overlay={({ boxes, drawn, at, polled, glideMs }) => (
          <ZoneLayer
            zones={zones}
            boxes={boxes}
            drawn={drawn}
            glideMs={glideMs}
            at={at}
            polled={polled}
            variant={variant}
            showPanel={panel ?? full}
            entriesKnown={cards !== null}
          />
        )}
      />
      {full && picture === 'shown' && !camera.offline && (
        <span className="zscene__live">
          <i />
          {liveBadge(t)}
        </span>
      )}
      {failed && cards === null && (
        <span className="zscene__note">{t('v2.scene.zonesUnavailable')}</span>
      )}
    </div>
  );
}
