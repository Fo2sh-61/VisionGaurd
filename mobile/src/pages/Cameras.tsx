import '@/styles/cameras.css';
import { NoCamerasYet } from '@/components/NoCamerasYet';
import { useEffect, useMemo, useState } from 'react';
import { Navigate, useNavigate, useSearchParams } from 'react-router-dom';
import { useLanguage } from '@/app/LanguageContext';
import { useCameraBoard } from '@/app/useCameraBoard';
import { CamTile } from '@/components/cameras/CamTile';
import { FILTERS, countIn, filterLabelKey, select } from '@/components/cameras/board';
import { useBoardParams } from '@/components/cameras/useBoardParams';
import { LoadError } from '@/components/ui';
import { FilterChips } from '@/components/v2/FilterChips';
import { formatCount } from '@/services/format';

/*  Cameras on a phone (spec 030, slice 3): the console's Cameras page, laid
 *  out for a thumb. Every camera as a 16:9 tile, two across, behind the same
 *  seven chips with their real counts. One read of the camera board
 *  (`useCameraBoard`) feeds the chips, the tiles and the count under them, so
 *  they cannot disagree.
 *
 *  A tile opens the camera on its own screen (`/cameras/:id`), carrying the
 *  chip and search so Previous / Next walk what you came from. The old
 *  console-shaped link `?camera=<id>` is sent there too. The Full screen
 *  button opens the wall on the same selection.
 *
 *  Honest states: loading, "could not be loaded" (never an empty grid for an
 *  engine that did not answer), no cameras set up, nothing matches. The
 *  face overlay is for administrators and only on an attendance camera
 *  (`overlayFor`); every other tile is nameless. */

/** Tiles shown first, and added by each "Show more": two columns by four
 *  rows, so no odd tile is left on its own. */
const PAGE = 8;

export function Cameras() {
  const { t, language } = useLanguage();
  const navigate = useNavigate();
  const board = useCameraBoard();
  const params = useBoardParams();
  const [raw] = useSearchParams();
  const asked = raw.get('camera');
  const { filter, q } = params;
  const [shown, setShown] = useState(PAGE);

  const selection = useMemo(
    () => select(board.entries, filter, q, t),
    [board.entries, filter, q, t],
  );

  // A different chip or search starts from the first rows again.
  useEffect(() => setShown(PAGE), [filter, q]);

  if (asked) {
    return <Navigate to={`/cameras/${encodeURIComponent(asked)}${params.query({ camera: null })}`} replace />;
  }

  const ready = board.status === 'ready';
  const tiles = selection.slice(0, shown);

  const openWall = () => {
    // Only a tap may ask for full screen. Where the browser says no (an
    // iPhone) the wall simply opens in the window.
    try {
      void document.documentElement.requestFullscreen?.().catch(() => {});
    } catch {
      /* not available here */
    }
    navigate(`/cameras/wall${params.query()}`);
  };

  const chips = FILTERS.map((f) => ({
    value: f,
    label: t(filterLabelKey(f)),
    count: ready ? formatCount(countIn(board.entries, f), language) : undefined,
    tone: f === 'offline' ? ('bad' as const) : undefined,
  }));

  return (
    <div className="cx">
      <div className="cx__head">
        <div className="cx__headtext">
          <h1 className="ph1">{t('nav.tab.cameras')}</h1>
          <div className="plead">{t('v2.cameras.lead')}</div>
        </div>
        <button
          type="button"
          className="lic-btn cx__wallbtn"
          onClick={openWall}
          disabled={board.entries.length === 0}
          title={t('v2.cameras.wallBtnT')}
          aria-label={t('v2.cameras.wallBtnT')}
        >
          <svg aria-hidden="true" width="15" height="15" viewBox="0 0 24 24" fill="none"
            stroke="currentColor" strokeWidth="2.2" strokeLinecap="round">
            <path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5" />
          </svg>
          {t('v2.cameras.wallBtn')}
        </button>
      </div>

      <FilterChips
        options={chips}
        value={filter}
        onChange={(f) => params.set({ filter: f, page: 0 }, true)}
        label={t('nav.tab.cameras')}
      >
        <label className="cx-search">
          <svg aria-hidden="true" width="16" height="16" viewBox="0 0 24 24" fill="none"
            stroke="var(--tx3)" strokeWidth="2">
            <circle cx="11" cy="11" r="7" />
            <path d="m20 20-3.5-3.5" />
          </svg>
          <input
            value={q}
            onChange={(e) => params.set({ q: e.target.value, page: 0 }, true)}
            placeholder={t('v2.cameras.find')}
            aria-label={t('v2.cameras.find')}
            enterKeyHint="search"
          />
        </label>
      </FilterChips>

      {/* The last good answer stays up when a refresh fails; say so. */}
      {board.error && board.entries.length > 0 && (
        <LoadError error={board.error} onRetry={board.reload} what="load.cameraList" />
      )}

      {board.status === 'loading' ? (
        <div className="cx__note" role="status">{t('v2.cameras.loading')}</div>
      ) : board.status === 'error' ? (
        <>
          <div className="cx__note" role="status">{t('v2.cameras.loadFailed')}</div>
          <LoadError error={board.error} onRetry={board.reload} what="load.cameraList" />
        </>
      ) : board.entries.length === 0 ? (
        <NoCamerasYet />
      ) : selection.length === 0 ? (
        <div className="cx__note">{t('v2.cameras.noMatch')}</div>
      ) : (
        <>
          <div className="cx-grid">
            {tiles.map((entry) => (
              <CamTile
                key={entry.id}
                entry={entry}
                filter={filter}
                variant="grid"
                onOpen={() => navigate(`/cameras/${encodeURIComponent(entry.id)}${params.query()}`)}
              />
            ))}
          </div>
          <div className="cx-foot">
            <span>
              {t('v2.cameras.foot', {
                n: formatCount(tiles.length, language),
                m: formatCount(selection.length, language),
              })}
            </span>
            {selection.length > shown && (
              <button type="button" className="lic-btn" onClick={() => setShown((n) => n + PAGE)}>
                {t('v2.cameras.showMore')}
              </button>
            )}
          </div>
        </>
      )}
    </div>
  );
}
