import '@/styles/cameras.css';
import { useEffect, useMemo, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { useAccount } from '@/app/AuthContext';
import { useLanguage } from '@/app/LanguageContext';
import { usePageTitle } from '@/app/PageChrome';
import { useAsync } from '@/app/useAsync';
import { useCameraBoard } from '@/app/useCameraBoard';
import { CameraStepper } from '@/components/cameras/CameraStepper';
import { FeaturePanel } from '@/components/cameras/FeaturePanel';
import { OtherCameras } from '@/components/cameras/OtherCameras';
import { PictureStage } from '@/components/cameras/PictureStage';
import { RecordControl } from '@/components/cameras/RecordControl';
import { pictureKind, readOf, select, tileFeature } from '@/components/cameras/board';
import { useBoardParams } from '@/components/cameras/useBoardParams';
import { useFullscreen } from '@/components/cameras/useFullscreen';
import { overlayFor, stepIn, viewNote, viewSub } from '@/components/cameras/viewWords';
import { getCameraSources } from '@/services/api';

/*  One camera on a phone (spec 030, slice 3), at `/cameras/:id`. The shell's
 *  back header carries the camera's name; Back leaves the camera, because
 *  Previous / Next and "Other cameras" replace the address instead of adding
 *  to it.
 *
 *  Three blocks, so a turned phone can set them in two columns (picture and
 *  controls left, the rest right; see cameras.css):
 *    1. the line under the name with the LIVE pill, and the 16:9 picture
 *    2. Previous / n of m / Next, and Record
 *    3. the feature panel, the note, the stream address (administrators only),
 *       and the other cameras
 *
 *  It walks the selection it was opened from (`?filter=&q=` ride on the
 *  address), else every camera. The picture draws only its own feature's
 *  boxes; the face overlay is an administrator's, and IT gets a plain picture
 *  on an attendance camera (rules 1 and 3). One feature per camera is shown:
 *  no switch, no following. The full-screen button uses the browser's full
 *  screen where it is allowed and the page's own where not; it never turns
 *  the phone. */

export function CameraView() {
  const { t, language } = useLanguage();
  const navigate = useNavigate();
  const { id = '' } = useParams();
  const board = useCameraBoard();
  const params = useBoardParams();
  const admin = useAccount().role === 'admin';
  const [recording, setRecording] = useState(false);
  const full = useFullscreen<HTMLDivElement>();
  const { filter, q } = params;

  const entry = board.entries.find((e) => e.id === id) ?? null;
  usePageTitle(entry?.name);

  // The cameras Previous / Next walk: what was on the list, else everything.
  const walkable = useMemo(() => {
    const chosen = select(board.entries, filter, q, t);
    return chosen.some((e) => e.id === id) ? chosen : board.entries;
  }, [board.entries, filter, q, t, id]);

  const go = (to: string) => navigate(`/cameras/${encodeURIComponent(to)}${params.query()}`, { replace: true });
  const step = (d: number) => {
    const next = stepIn(walkable, id, d);
    if (next) go(next.id);
  };

  // An address is an administrator's: IT never sees one.
  const sources = useAsync(
    () => (admin ? getCameraSources() : Promise.resolve([])),
    [admin],
    [],
  );
  const address = admin ? sources.data.find((s) => s.id === id)?.ip ?? null : null;

  // The wall's full screen came along when a camera was opened from it. If the
  // app now leaves the camera pages (a tab, the bell), give it back, so no
  // other page is stranded in full screen. Back to the wall keeps it.
  useEffect(() => () => {
    window.setTimeout(() => {
      if (document.fullscreenElement === document.documentElement
          && !window.location.pathname.startsWith('/cameras/')) {
        void document.exitFullscreen().catch(() => {});
      }
    }, 0);
  }, []);

  // A camera that is not there cannot be in full screen.
  const { on: fullOn, exit: leaveFull } = full;
  useEffect(() => {
    if (!entry && fullOn) leaveFull();
  }, [entry, fullOn, leaveFull]);

  if (!entry) {
    return (
      <div className="cx-cam cx-cam--empty">
        <div className="cx__note" role="status">
          {board.status === 'loading' ? t('v2.cameras.loading')
            : board.status === 'error' ? t('v2.cameras.loadFailed')
              : t('v2.cameras.notFound')}
        </div>
      </div>
    );
  }

  const kind = pictureKind(entry);
  const down = kind === 'noSignal' || kind === 'off';
  const feature = tileFeature(entry, filter);
  const read = readOf(t, language, entry, feature);
  const overlay = overlayFor(feature, admin);
  const index = walkable.findIndex((e) => e.id === id);

  return (
    <div className={`cx-cam${full.on ? ' cx-cam--fs' : ''}`} ref={full.ref}>
      <PictureStage
        entry={entry}
        kind={kind}
        sub={viewSub(t, language, entry, kind, feature, read)}
        overlay={overlay}
        read={read}
        full={full.on}
        onFull={full.toggle}
        onExit={full.exit}
      />

      <div className="cx-ctl">
        <CameraStepper index={index} count={walkable.length} onStep={step} />
        <RecordControl cameraId={entry.id} noSignal={down} onRecording={setRecording} />
      </div>

      <div className="cx-body">
        <FeaturePanel entry={entry} kind={kind} feature={feature} admin={admin} />
        <div className="cx-note">
          {viewNote(t, language, { entry, kind, feature, admin, recording })}
          {address && (
            <>
              {' '}
              <span className="cx-addr" dir="ltr" title={t('v2.cameras.address')}>{address}</span>
            </>
          )}
        </div>
        <OtherCameras entries={walkable} currentId={id} onOpen={go} />
      </div>
    </div>
  );
}
