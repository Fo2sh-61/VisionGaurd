import '@/styles/cameras.css';
import { NoCamerasYet } from '@/components/NoCamerasYet';
import { useEffect, useMemo, useRef } from 'react';
import { useNavigate } from 'react-router-dom';
import { useLanguage } from '@/app/LanguageContext';
import { usePageAction, usePageTitle } from '@/app/PageChrome';
import { useAttention } from '@/app/useAttention';
import { useCameraBoard } from '@/app/useCameraBoard';
import { CamTile } from '@/components/cameras/CamTile';
import { filterLabelKey, select } from '@/components/cameras/board';
import { useBoardParams } from '@/components/cameras/useBoardParams';
import { pageSlice, wallAlertsText } from '@/components/cameras/viewWords';
import { formatCount } from '@/services/format';

/*  The camera wall on a phone (spec 030, slice 3): the Cameras list's current
 *  chip and search as pages of nine pictures, two across. It opens either way
 *  up and never turns the phone; "Cameras · {filter}" is the shell's back
 *  header, the pager sits at its far end, and under it the cameras-up line
 *  and the alerts waiting.
 *
 *  A tile shows its name and state dot, the feature's reading as a figure or
 *  a plate, and, only while the picture is live, a ring (amber: an unknown
 *  plate, a station away; red: a person in a zone, a station absent) named in
 *  words as well as colour. A camera with no signal is red and says NO SIGNAL.
 *  Tiles are quiet: they never raise a camera's analysis, and the picture
 *  budget is shared by the tiles on screen.
 *
 *  Full screen: the list's button asks the browser for it from the tap. If
 *  the wall was entered in full screen, leaving full screen leaves the wall;
 *  leaving the wall any other way leaves full screen too, so the app is never
 *  stranded. */

const PER_PAGE = 9;

export function CameraWall() {
  const { t, language } = useLanguage();
  const navigate = useNavigate();
  const board = useCameraBoard();
  const attention = useAttention();
  const params = useBoardParams();
  const { filter, q } = params;

  const selection = useMemo(
    () => select(board.entries, filter, q, t),
    [board.entries, filter, q, t],
  );
  const { tiles, page, pages } = pageSlice(selection, PER_PAGE, params.page);

  usePageTitle(t('v2.cameras.wallTitle', { filter: t(filterLabelKey(filter)) }));

  const turn = (d: number) => params.set({ page: (page + d + pages) % pages }, true);
  usePageAction(
    <div className="cx-pager" dir="ltr" style={{ opacity: pages > 1 ? 1 : 0.4 }}>
      <button type="button" onClick={() => turn(-1)} aria-label={t('v2.cameras.prevPage')}
        disabled={pages < 2}>‹</button>
      <span>{t('v2.cameras.pageOf', { n: page + 1, m: pages })}</span>
      <button type="button" onClick={() => turn(1)} aria-label={t('v2.cameras.nextPage')}
        disabled={pages < 2}>›</button>
    </div>,
    [page, pages, language, params.filter, params.q],
  );

  // Leaving full screen (the browser's own gesture) leaves the wall, as on
  // the console. A wall opened without full screen is left alone. Opening a
  // camera keeps full screen, as the console's camera opens over its wall;
  // the camera page gives it back if the app leaves the camera pages.
  const toCamera = useRef(false);
  useEffect(() => {
    let wasFull = document.fullscreenElement !== null;
    const onChange = () => {
      if (document.fullscreenElement) wasFull = true;
      else if (wasFull) navigate(-1);
    };
    document.addEventListener('fullscreenchange', onChange);
    return () => {
      document.removeEventListener('fullscreenchange', onChange);
      if (!toCamera.current && document.fullscreenElement) {
        void document.exitFullscreen().catch(() => {});
      }
    };
  }, [navigate]);

  const alerts = wallAlertsText(t, language, attention);
  const up = board.status === 'ready'
    ? t('v2.shell.camsUp', { up: formatCount(board.up, language), total: formatCount(board.total, language) })
    : t(board.status === 'loading' ? 'v2.cameras.loading' : 'v2.cameras.loadFailed');

  return (
    <div className="cx-wall">
      <div className="cx-wall__info">
        <span className="cx-wall__up">{up}</span>
        {alerts && (
          <span className={`cx-wall__alerts${attention.status === 'error' ? ' cx-wall__alerts--unknown' : ''}`}>
            {alerts}
          </span>
        )}
      </div>

      {tiles.length === 0 ? (
        board.status === 'ready' && board.entries.length === 0
          ? <NoCamerasYet />
          : <div className="cx__note">{board.status === 'ready' ? t('v2.cameras.wallEmpty') : ''}</div>
      ) : (
        <div className="cx-grid cx-grid--wall">
          {tiles.map((entry) => (
            <CamTile
              key={entry.id}
              entry={entry}
              filter={filter}
              variant="wall"
              onOpen={() => {
                toCamera.current = true;
                navigate(`/cameras/${encodeURIComponent(entry.id)}${params.query()}`);
              }}
            />
          ))}
        </div>
      )}
    </div>
  );
}
