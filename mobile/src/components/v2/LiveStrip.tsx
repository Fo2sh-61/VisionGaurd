import { useNavigate } from 'react-router-dom';
import { useAccount } from '@/app/AuthContext';
import { useLanguage } from '@/app/LanguageContext';
import { useCameraBoard } from '@/app/useCameraBoard';
import {
  READ_COLOUR, STATUS_COLOUR, ageText, cameraOf, featureLabelKey, pictureKind, readOf, tileFeature,
} from '@/components/cameras/board';
import { CameraFrame } from '@/components/CameraFrame';
import type { CameraFeature } from '@/services/api';
import type { CameraWallEntry, WallFeature } from '@/services/wire';

/** The phone's strip of live camera tiles: a header, an optional note, and
 *  the tiles to swipe through (spec 030; Home, Attendance and Population).
 *
 *  Everything a tile says comes from the camera board (`useCameraBoard`, one
 *  request polled every two seconds whoever asks) through the shared
 *  `board.ts`: the picture's state, how long a camera has been down, and the
 *  reading the engine has for it. The console's LiveStrip reads the roster
 *  instead; the words and rules are the same.
 *
 *  Props:
 *    title     the header line. Default: "Live cameras".
 *    feature   only cameras running this feature, and their tiles show it
 *              (Attendance: 'attendance', Population: 'counting').
 *    ids       only these cameras (Attendance passes the register's doorway
 *              cameras, so the strip is exactly the ones the register reads).
 *    note      a grey line under the header, for something true to say.
 *    emptyText what to say when no camera is left after filtering.
 *
 *  Honesty: a tile says Live only once its picture is current; a camera with
 *  no signal says how long ago its last picture came; when the engine stops
 *  answering the strip says so and the tiles claim no state or reading. The
 *  face overlay carries names, so it is drawn for administrators only. */

/** Cameras that watch a zone first, then the rest that are up, then the
 *  ones that are down, then the ones switched off (the console's order). */
function stripOrder(entries: CameraWallEntry[]): CameraWallEntry[] {
  const rank = (e: CameraWallEntry) => (e.signal === 'off' ? 3 : e.signal !== 'ok' ? 2 : e.features.includes('intrusion') ? 0 : 1);
  return [...entries].sort((a, b) => rank(a) - rank(b));
}

/** The overlay a tile draws: its own feature's boxes (rule 3), as the
 *  console's strips do (`overlayFor` in the console's CameraView). */
function overlayOf(feature: WallFeature | null, admin: boolean): CameraFeature | null {
  switch (feature) {
    case 'attendance': return admin ? 'attendance' : null;
    case 'counting': return 'counting';
    case 'vehicles': return 'vehicles';
    default: return null;
  }
}

export function LiveStrip({ title, feature, ids, note, emptyText }: {
  title?: string;
  feature?: WallFeature;
  ids?: string[];
  note?: string;
  emptyText?: string;
}) {
  const { t } = useLanguage();
  const navigate = useNavigate();
  const board = useCameraBoard();
  const entries = board.entries.filter((e) => (!feature || e.features.includes(feature))
    && (!ids || ids.includes(e.id)));
  // A later poll failed: the tiles below are the last answer, not now.
  const stale = board.error !== null && entries.length > 0;
  const heading = title ?? t('v2.phone.liveCams');

  if (board.status === 'ready' && entries.length === 0) {
    return <div className="pstrip__none">{emptyText ?? t('v2.scene.stripNone')}</div>;
  }

  return (
    <section className="pstrip" aria-label={heading}>
      <div className="pstrip__head">
        <span className="pstrip__dot" aria-hidden="true" />
        <span className="pstrip__title">{heading}</span>
        <button type="button" className="pstrip__all" onClick={() => navigate('/cameras')}>
          {t('v2.scene.allCameras')}
        </button>
      </div>
      {note && <div className="pstrip__note">{note}</div>}
      {board.status === 'loading' ? (
        <div className="pstrip__none">{t('v2.home.loading')}</div>
      ) : board.status === 'error' && entries.length === 0 ? (
        <div className="pstrip__none">{t('topbar.engineUnreachable')}</div>
      ) : (
        <>
          {stale && <div className="pstrip__none" role="status">{t('topbar.engineUnreachable')}</div>}
          <div className="pstrip__tiles">
            {stripOrder(entries).map((entry) => (
              <StripTile
                key={entry.id}
                entry={entry}
                feature={feature}
                stale={stale}
                onOpen={() => navigate(`/cameras/${encodeURIComponent(entry.id)}`)}
              />
            ))}
          </div>
        </>
      )}
    </section>
  );
}

/** "Live · 3 of 4 cameras up" for the cameras a strip shows: switched-off
 *  cameras are not down, so they are counted out (the console's rule). */
export function stripCount(entries: CameraWallEntry[]): { up: number; total: number } {
  const on = entries.filter((e) => e.signal !== 'off');
  return { up: on.filter((e) => e.signal === 'ok').length, total: on.length };
}

function StripTile({ entry, feature: only, stale, onOpen }: {
  entry: CameraWallEntry;
  feature?: WallFeature;
  /** The engine stopped answering: no state or reading is claimed for now. */
  stale: boolean;
  onOpen: () => void;
}) {
  const { t, language } = useLanguage();
  const admin = useAccount().role === 'admin';
  const kind = pictureKind(entry);
  const feature = tileFeature(entry, only ?? 'all');
  const overlay = overlayOf(feature, admin);
  const read = stale ? null : readOf(t, language, entry, feature);

  const statusText =
    kind === 'live' ? t('v2.scene.live')
      : kind === 'stale' ? t('v2.cameras.stale', { age: ageText(t, entry.ageSeconds ?? 0, language) })
        : kind === 'noSignal' ? t('v2.scene.offline')
          : t('v2.cameras.switchedOff');
  const since = kind === 'noSignal'
    ? entry.ageSeconds !== null && entry.ageSeconds !== undefined
      ? t('v2.cameras.lastPicture', { age: ageText(t, entry.ageSeconds, language) })
      : t('v2.cameras.neverPicture')
    : kind === 'off' ? t('v2.cameras.switchedOffNote') : '';

  return (
    <button
      type="button"
      className="ptile"
      aria-label={[entry.name, stale ? null : statusText, read?.text].filter(Boolean).join(', ')}
      onClick={onOpen}
    >
      {(kind === 'live' || kind === 'stale') && (
        <span className="ptile__pic" aria-hidden="true">
          <CameraFrame
            camera={cameraOf(entry)}
            badge={null}
            feature={overlay ?? undefined}
            tileOverlay={overlay !== null}
            detections={overlay !== null}
          />
        </span>
      )}
      <span className="ptile__over">
        <span className="ptile__row">
          <span className="ptile__name">{entry.name}</span>
          {!stale && (
            <span className="ptile__st" style={{ color: STATUS_COLOUR[kind] }}>
              <i aria-hidden="true" />
              {statusText}
            </span>
          )}
        </span>
        {since && !stale && <span className="ptile__since">{since}</span>}
        <span className="ptile__row">
          {feature ? <span className="ptile__feat">{t(featureLabelKey(feature))}</span> : <span />}
          {read && (
            <span className="ptile__read" style={{ color: READ_COLOUR[read.tone] }}>{read.text}</span>
          )}
        </span>
      </span>
    </button>
  );
}
