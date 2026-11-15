/** The gate cameras on the Car plates page: one tile per camera, and the one
 *  camera opened large over the page.
 *
 *  One click SELECTS a tile (the car profile beside the page switches to the
 *  car it is reading); a double-click or the ⤢ corner ENLARGES it. The page
 *  owns which camera is selected or enlarged, and the arrow keys.
 *
 *  The picture is the camera's own, with the plate boxes only (rule 3: this
 *  page asks about plates, so it draws plates). The plate it is reading, its
 *  status and its confidence come from the gate reader and the day's passes;
 *  a camera with nothing in front of it says when it last read a car. */

import { useState } from 'react';
import { useLanguage, useT } from '@/app/LanguageContext';
import { CameraFrame } from '@/components/CameraFrame';
import { CameraModal } from '@/components/CameraModal';
import { Plate } from '@/components/Plate';
import { RecordControl } from '@/components/cameras/RecordControl';
import { PageCover } from '@/components/v2/PageCover';
import { formatCount, formatTime, plateLatin } from '@/services/format';
import type * as W from '@/services/wire';
import type { Camera } from '@/types';
import { BOX, KIND_LABEL, type Kind } from './kit';

/** One gate camera, joined with what it reads. */
export interface GateCam {
  camera: Camera;
  /** The engine's own facing for this camera; null when the reader does not
   *  know the camera yet. */
  exit: boolean | null;
  gate: number | null;
  gateName: string | null;
  /** The plate in front of it now, or the last one it read today. */
  reading: { display: string; plate: string } | null;
  /** True while a car is in front of it; false for "last read". */
  now: boolean;
  /** The pass the reading became, when it has become one. */
  pass: W.VehiclePass | null;
  kind: Kind | null;
}

const ENLARGE_ICON = (
  <svg aria-hidden="true" width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round">
    <path d="M14 4h6v6M10 20H4v-6M20 4l-7 7M4 20l7-7" />
  </svg>
);

export const FULL_ICON = (
  <svg aria-hidden="true" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round">
    <path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5" />
  </svg>
);

function dirLabel(cam: GateCam, t: ReturnType<typeof useT>) {
  if (cam.exit === null) return null;
  return t(cam.exit ? 'v2.plates.outLbl' : 'v2.plates.inLbl');
}

/** "8:41 · 94%" for a reading that became a pass; "last read 8:41" for one
 *  that is not in front of the camera any more. */
function readLine(cam: GateCam, t: ReturnType<typeof useT>, language: 'en' | 'ar') {
  if (!cam.pass) return '';
  const time = formatTime(cam.pass.at, language);
  if (!cam.now) return t('v2.plates.lastRead', { time });
  return `${time} · ${formatCount(Math.round(cam.pass.confidence * 100), language)}%`;
}

export function GateCamTiles({ cams, selected, onSelect, onEnlarge }: {
  cams: GateCam[];
  /** The selected camera, only while the profile is about its car. */
  selected: string | null;
  onSelect: (cam: GateCam) => void;
  onEnlarge: (cam: GateCam) => void;
}) {
  const t = useT();
  const { language } = useLanguage();

  return (
    <div
      className="pl1__cams"
      style={{ gridTemplateColumns: `repeat(${Math.max(1, Math.min(4, cams.length))}, minmax(0, 1fr))` }}
    >
      {cams.map((cam) => {
        const down = !!cam.camera.offline;
        const picked = selected === cam.camera.id;
        const box = cam.kind ? BOX[cam.kind] : 'transparent';
        const ring = picked ? 'var(--ac)'
          : !down && cam.kind && cam.kind !== 'known' ? box : 'transparent';
        const dir = dirLabel(cam, t);
        return (
          <div key={cam.camera.id} className="pl1__camwrap">
            <button
              type="button"
              className={`pl1__cam${picked ? ' pl1__cam--on' : ''}`}
              style={{ outlineColor: ring }}
              aria-label={cam.camera.name}
              aria-pressed={picked}
              onClick={() => onSelect(cam)}
              onDoubleClick={() => onEnlarge(cam)}
            >
              <span className="pl1__campic" aria-hidden="true">
                <CameraFrame
                  camera={cam.camera}
                  fill
                  chrome={false}
                  notices={false}
                  badge={null}
                  feature="vehicles"
                  tileOverlay
                  detections
                  quiet
                  glow
                />
              </span>
              <span className="pl1__camtop">
                <span className="pl1__camname">{cam.camera.name}</span>
                <span className="pl1__camtags">
                  {dir && <span className="pl1__camdir">{dir}</span>}
                  <i style={{ background: down ? 'var(--det-red)' : 'var(--det-green)' }} />
                </span>
              </span>
              {down ? (
                <span className="pl1__camdown">
                  <b>{t('v2.scene.noSignal')}</b>
                  {cam.camera.time ? t('v2.scene.since', { time: cam.camera.time }) : cam.camera.offlineReason}
                </span>
              ) : cam.reading && cam.now ? (
                <span className="pl1__camplate" style={{ borderColor: box }}>
                  <Plate display={cam.reading.display} compact />
                </span>
              ) : <span />}
              <span className="pl1__cambot">
                <span style={{ color: down ? '#9aa59f' : cam.kind && cam.now ? (cam.kind === 'known' ? '#7cc3a9' : box) : '#9aa59f' }}>
                  {down ? t('v2.scene.offline')
                    : cam.kind && cam.now ? t(KIND_LABEL[cam.kind]) : t('v2.plates.nothingNow')}
                </span>
                <span>{readLine(cam, t, language)}</span>
              </span>
            </button>
            <button
              type="button"
              className="pl1__enlarge"
              title={t('v2.plates.enlarge')}
              aria-label={`${t('v2.plates.enlarge')} · ${cam.camera.name}`}
              onClick={() => onEnlarge(cam)}
            >
              {ENLARGE_ICON}
            </button>
          </div>
        );
      })}
    </div>
  );
}

/** One gate camera over the page. The car profile beside it stays open. */
export function GateCamCover({ cams, index, onClose, onStep, onPick, onFull }: {
  cams: GateCam[];
  index: number;
  onClose: () => void;
  /** -1 / +1: the previous or next gate camera. */
  onStep: (delta: number) => void;
  onPick: (cam: GateCam) => void;
  /** The full-screen overlay opened or closed: the page's arrow keys must
   *  not move the camera hidden behind it. */
  onFull: (open: boolean) => void;
}) {
  const t = useT();
  const { language } = useLanguage();
  const [full, setFullState] = useState(false);
  const setFull = (open: boolean) => { setFullState(open); onFull(open); };
  const cam = cams[index];
  const down = !!cam.camera.offline;
  const box = cam.kind ? BOX[cam.kind] : 'var(--det-green)';
  const reading = cam.reading && cam.now ? cam.reading : null;
  const sub = [
    cam.exit === null ? null : t(cam.exit ? 'v2.plates.exitCam' : 'v2.plates.entryCam'),
    cam.gateName,
  ].filter(Boolean).join(' · ');

  return (
    <PageCover
      title={cam.camera.name}
      sub={sub || undefined}
      onClose={onClose}
      escape={!full}
      actions={(
        <>
          <RecordControl cameraId={cam.camera.id} noSignal={down} />
          <button
            type="button"
            className="pl1__iconbtn"
            title={t('v2.cameras.wallBtn')}
            aria-label={t('v2.cameras.wallBtn')}
            onClick={() => setFull(true)}
          >
            {FULL_ICON}
          </button>
        </>
      )}
    >
      <div className="pl1__cover">
        <div className="pl1__coverpic" dir="ltr">
          <CameraFrame
            key={cam.camera.id}
            camera={cam.camera}
            live
            fill
            chrome={false}
            badge={null}
            feature="vehicles"
            detections
            glow
          />

          {!down && (
            <div className="pl1__status">
              <span className="pl1__pill" style={{ background: reading && cam.kind ? box : '#3b4741', color: reading && cam.kind ? '#0b1a12' : '#e4eae5' }}>
                <i style={{ background: reading && cam.kind ? '#0b1a12' : '#e4eae5' }} />
                {reading && cam.kind ? t(KIND_LABEL[cam.kind]) : t('v2.plates.nothingNow')}
              </span>
              <div className="pl1__statusgrid">
                <div>
                  <small>{t('v2.plates.nowReading')}</small>
                  <b dir="ltr" className="pl1__mono">{reading ? plateLatin(reading.display) : '—'}</b>
                </div>
                <div>
                  <small>{t('v2.plates.readConf')}</small>
                  <b>
                    {reading && cam.pass
                      ? `${formatCount(Math.round(cam.pass.confidence * 100), language)}%` : '—'}
                    {reading && cam.pass && (
                      <span className="pl1__at"> · {formatTime(cam.pass.at, language)}</span>
                    )}
                  </b>
                </div>
              </div>
            </div>
          )}

          {cams.length > 1 && (
            <>
              <button type="button" className="pl1__step pl1__step--prev" title={t('v2.plates.prevCam')} aria-label={t('v2.plates.prevCam')} onClick={() => onStep(-1)}>‹</button>
              <button type="button" className="pl1__step pl1__step--next" title={t('v2.plates.nextCam')} aria-label={t('v2.plates.nextCam')} onClick={() => onStep(1)}>›</button>
            </>
          )}
        </div>

        <div className="pl1__strip">
          <div
            className="pl1__stripcams"
            style={{ gridTemplateColumns: `repeat(${Math.max(1, Math.min(4, cams.length))}, minmax(0, 1fr))` }}
          >
            {cams.map((c, i) => {
              const on = i === index;
              const ring = on ? 'var(--ac)'
                : c.kind && c.now && c.kind !== 'known' ? BOX[c.kind] : 'transparent';
              return (
                <button
                  type="button"
                  key={c.camera.id}
                  className={`pl1__thumb${on ? ' pl1__thumb--on' : ''}`}
                  style={{ outlineColor: ring }}
                  aria-pressed={on}
                  aria-label={c.camera.name}
                  onClick={() => onPick(c)}
                >
                  <i style={{ background: c.camera.offline ? 'var(--det-red)' : 'var(--det-green)' }} />
                  <span>
                    <b>{c.camera.name}</b>
                    <small>
                      {[dirLabel(c, t),
                        c.camera.offline ? t('v2.scene.offline')
                          : c.kind && c.now ? t(KIND_LABEL[c.kind]) : t('v2.plates.nothingNow'),
                      ].filter(Boolean).join(' · ')}
                    </small>
                  </span>
                </button>
              );
            })}
          </div>
          <span className="pl1__hint">{t('v2.plates.arrowsHint')}</span>
        </div>
      </div>

      {full && (
        <CameraModal
          camera={cam.camera}
          feature="vehicles"
          onClose={() => setFull(false)}
        />
      )}
    </PageCover>
  );
}
