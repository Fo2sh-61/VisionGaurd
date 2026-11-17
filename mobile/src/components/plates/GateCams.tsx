/** The gate cameras on the Car plates page, on a phone: a strip of tiles you
 *  swipe, and the one camera opened full screen (the console's
 *  `web/src/components/plates/GateCams.tsx`, same props where it can be).
 *
 *  A tap on a tile SELECTS it (the page opens the car that camera is reading);
 *  the round enlarge button on its corner is always visible and opens the
 *  camera's own screen - a phone has no double-tap to rely on.
 *
 *  The picture is the camera's own with the plate boxes only (rule 3: this
 *  page asks about plates, so it draws plates; no name ever appears here). The
 *  plate it is reading, its status and its confidence come from the gate
 *  reader and the day's passes and are drawn under the picture in the cover,
 *  so they never hide a plate box. */

import { useLanguage, useT } from '@/app/LanguageContext';
import { CameraFrame } from '@/components/CameraFrame';
import { Plate } from '@/components/Plate';
import { RecordControl } from '@/components/cameras/RecordControl';
import { useFullscreen } from '@/components/cameras/useFullscreen';
import { formatCount, formatTime, plateLatin } from '@/services/format';
import { BOX, type GateCam, KIND_LABEL } from './kit';

const ENLARGE_ICON = (
  <svg aria-hidden="true" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round">
    <path d="M14 4h6v6M10 20H4v-6M20 4l-7 7M4 20l7-7" />
  </svg>
);

const FULL_ICON = (
  <svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round">
    <path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5" />
  </svg>
);

const EXIT_ICON = (
  <svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round">
    <path d="M9 4v5H4M15 4v5h5M9 20v-5H4M15 20v-5h5" />
  </svg>
);

const CHEVRON = (
  <svg className="mirror-rtl" aria-hidden="true" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round">
    <path d="m9 5 7 7-7 7" />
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
    <div className="plp-cams">
      {cams.map((cam) => {
        const down = !!cam.camera.offline;
        const picked = selected === cam.camera.id;
        const box = cam.kind ? BOX[cam.kind] : 'transparent';
        const ring = picked ? 'var(--ac)'
          : !down && cam.kind && cam.kind !== 'known' ? box : 'transparent';
        const dir = dirLabel(cam, t);
        return (
          <div key={cam.camera.id} className="plp-cam">
            <button
              type="button"
              className="plp-cam__btn"
              style={{ outlineColor: ring }}
              aria-label={cam.camera.name}
              aria-pressed={picked}
              onClick={() => onSelect(cam)}
            >
              <span className="plp-cam__pic" aria-hidden="true">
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
              <span className="plp-cam__top">
                <span className="plp-cam__name">{cam.camera.name}</span>
                <span className="plp-cam__tags">
                  {dir && <span className="plp-cam__dir">{dir}</span>}
                  <i style={{ background: down ? 'var(--det-red)' : 'var(--det-green)' }} />
                </span>
              </span>
              {down ? (
                <span className="plp-cam__down">
                  <b>{t('v2.scene.noSignal')}</b>
                  {cam.camera.time ? t('v2.scene.since', { time: cam.camera.time }) : cam.camera.offlineReason}
                </span>
              ) : cam.reading && cam.now ? (
                <span className="plp-cam__plate" style={{ borderColor: box }}>
                  <Plate display={cam.reading.display} compact />
                </span>
              ) : <span />}
              <span className="plp-cam__bot">
                <span style={{ color: down ? '#9aa59f' : cam.kind && cam.now ? (cam.kind === 'known' ? '#7cc3a9' : box) : '#9aa59f' }}>
                  {down ? t('v2.scene.offline')
                    : cam.kind && cam.now ? t(KIND_LABEL[cam.kind]) : t('v2.plates.nothingNow')}
                </span>
                <span>{readLine(cam, t, language)}</span>
              </span>
            </button>
            <button
              type="button"
              className="plp-cam__big"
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

/** One gate camera, full screen. The shell's Back closes it. The picture sits
 *  edge to edge at the top; what it is reading and the sibling cameras are
 *  under it, and turned sideways the two sit side by side. */
export function GateCamCover({ cams, index, onStep, onPick }: {
  cams: GateCam[];
  index: number;
  /** -1 / +1: the previous or next gate camera. */
  onStep: (delta: number) => void;
  onPick: (cam: GateCam) => void;
}) {
  const t = useT();
  const { language } = useLanguage();
  const full = useFullscreen<HTMLDivElement>();
  const cam = cams[index];
  const down = !!cam.camera.offline;
  const box = cam.kind ? BOX[cam.kind] : 'var(--det-green)';
  const reading = cam.reading && cam.now ? cam.reading : null;
  const sub = [
    cam.exit === null ? null : t(cam.exit ? 'v2.plates.exitCam' : 'v2.plates.entryCam'),
    cam.gateName,
  ].filter(Boolean).join(' · ');

  return (
    <div className="plp-cov">
      <div className={`plp-cov__pic${full.on ? ' plp-cov__pic--full' : ''}`} ref={full.ref}>
        <div className="plp-cov__frame" dir="ltr">
          <CameraFrame
            key={cam.camera.id}
            camera={cam.camera}
            live
            fill
            chrome={false}
            notices={false}
            badge={null}
            feature="vehicles"
            detections
            glow
          />
          {down && <span className="plp-cov__nosig">{t('v2.scene.noSignal')}</span>}
        </div>
        <button
          type="button"
          className="plp-round plp-cov__fullbtn"
          aria-label={t(full.on ? 'v2.cameras.viewExitFull' : 'v2.cameras.viewFull')}
          onClick={full.toggle}
        >
          {full.on ? EXIT_ICON : FULL_ICON}
        </button>
        {cams.length > 1 && (
          <>
            <button type="button" className="plp-round plp-cov__step plp-cov__step--prev"
              aria-label={t('v2.plates.prevCam')} onClick={() => onStep(-1)}>{CHEVRON}</button>
            <button type="button" className="plp-round plp-cov__step plp-cov__step--next"
              aria-label={t('v2.plates.nextCam')} onClick={() => onStep(1)}>{CHEVRON}</button>
          </>
        )}
      </div>

      <div className="plp-cov__side">
        {sub && <div className="plp-cov__sub">{sub}</div>}

        {down ? (
          <div className="plp-cov__card plp-cov__card--down">
            <b>{t('v2.scene.noSignal')}</b>
            <span>{cam.camera.time ? t('v2.scene.since', { time: cam.camera.time }) : cam.camera.offlineReason}</span>
          </div>
        ) : (
          <div className="plp-cov__card">
            <span
              className="plp-pill"
              style={{ background: reading && cam.kind ? box : '#3b4741', color: reading && cam.kind ? '#0b1a12' : '#e4eae5' }}
            >
              <i style={{ background: reading && cam.kind ? '#0b1a12' : '#e4eae5' }} />
              {reading && cam.kind ? t(KIND_LABEL[cam.kind]) : t('v2.plates.nothingNow')}
            </span>
            <div className="plp-cov__grid">
              <div>
                <small>{t('v2.plates.nowReading')}</small>
                <b dir="ltr" className="plp-mono">{reading ? plateLatin(reading.display) : '—'}</b>
              </div>
              <div>
                <small>{t('v2.plates.readConf')}</small>
                <b>
                  {reading && cam.pass
                    ? `${formatCount(Math.round(cam.pass.confidence * 100), language)}%` : '—'}
                  {reading && cam.pass && (
                    <span className="plp-cov__at"> · {formatTime(cam.pass.at, language)}</span>
                  )}
                </b>
              </div>
            </div>
          </div>
        )}

        <RecordControl cameraId={cam.camera.id} noSignal={down} />

        {cams.length > 1 && (
          <div className="plp-cov__sibs" role="group">
            {cams.map((c, i) => {
              const on = i === index;
              const ring = on ? 'var(--ac)'
                : c.kind && c.now && c.kind !== 'known' ? BOX[c.kind] : 'transparent';
              return (
                <button
                  type="button"
                  key={c.camera.id}
                  className={`plp-sib${on ? ' plp-sib--on' : ''}`}
                  style={{ outlineColor: ring }}
                  aria-pressed={on}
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
        )}
      </div>
    </div>
  );
}
