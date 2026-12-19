/** Cameras: a live view of every camera, the design's main-nav page.
 *
 *  A grid of 2x2, 3x3 or 4x4, filter chips with the real camera count for
 *  each (and No signal), a search over name, area and feature, and a tile per
 *  camera with the feature it is watched for and what that feature reads now.
 *  A tile opens the single camera full screen (`?camera=<id>`); Full screen
 *  opens the wall with the same filter and search.
 *
 *  Everything comes from one read of the engine (`useCameraBoard`). A reading
 *  the engine cannot give says so on the tile with the reason; nothing is a
 *  zero or a placeholder. An engine that cannot be reached is said plainly,
 *  never drawn as an empty grid. */

import { NoCamerasYet } from '@/components/NoCamerasYet';
import { useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useLanguage } from '@/app/LanguageContext';
import { useSiteName } from '@/app/SiteContext';
import { useCameraBoard } from '@/app/useCameraBoard';
import { BoardTile } from '@/components/cameras/BoardTile';
import { CameraView } from '@/components/cameras/CameraView';
import { FILTERS, countIn, filterLabelKey, select } from '@/components/cameras/board';
import type { BoardFilter } from '@/components/cameras/board';
import { GRID_SIZES, useBoardParams } from '@/components/cameras/useBoardParams';
import { LoadError } from '@/components/ui';
import { FilterChips } from '@/components/v2/FilterChips';
import { PageHead } from '@/components/v2/PageHead';
import { Segmented } from '@/components/v2/Segmented';
import { formatCount } from '@/services/format';

export function Cameras() {
  const { t, language } = useLanguage();
  const navigate = useNavigate();
  const board = useCameraBoard();
  const siteName = useSiteName();
  const params = useBoardParams();
  const { filter, q, n, camera } = params;

  // How many pages' worth of tiles are drawn: two to begin with, as the design
  // does, and more on request.
  const [more, setMore] = useState(1);
  useEffect(() => setMore(1), [filter, q, n]);

  const selection = useMemo(
    () => select(board.entries, filter, q, t),
    [board.entries, filter, q, t],
  );
  const drawn = selection.slice(0, n * n * 2 * more);

  const chips = useMemo(
    () => FILTERS.map((f) => ({
      value: f,
      label: t(filterLabelKey(f)),
      count: formatCount(countIn(board.entries, f), language),
      tone: f === 'offline' ? ('bad' as const) : undefined,
    })),
    [board.entries, t, language],
  );

  const walkable = selection.some((e) => e.id === camera) ? selection : board.entries;
  const noCameras = board.status === 'ready' && board.entries.length === 0;

  return (
    <div className="cb-page">
      <PageHead
        title={t('nav.cameras.label')}
        lead={siteName ? t('v2.cameras.leadNamed', { name: siteName }) : t('v2.cameras.lead')}
        actions={(
          <>
            <Segmented
              size="sm"
              label={t('v2.cameras.gridSize')}
              value={n}
              onChange={(size) => params.set({ n: size })}
              options={GRID_SIZES.map((size) => ({ value: size, label: `${size}×${size}` }))}
            />
            <button type="button" className="rec-btn" onClick={() => navigate('/cameras/recordings')}>
              {t('v2.cameras.recordings')}
            </button>
            <button
              type="button"
              className="cb-wallbtn"
              title={t('v2.cameras.wallBtnT')}
              onClick={() => {
                // Real full screen, not just the browser window. Browsers
                // only allow it from the click itself, so it is asked for
                // here; if it is refused the wall still opens, full-window.
                document.documentElement.requestFullscreen?.().catch(() => {});
                navigate(`/cameras/wall${params.query({ camera: null })}`);
              }}
              disabled={board.entries.length === 0}
            >
              <svg aria-hidden="true" width="14" height="14" viewBox="0 0 24 24" fill="none"
                stroke="currentColor" strokeWidth="2.2" strokeLinecap="round">
                <path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5" />
              </svg>
              {t('v2.cameras.wallBtn')}
            </button>
          </>
        )}
      />

      <FilterChips<BoardFilter>
        label={t('v2.cameras.filters')}
        options={chips}
        value={filter}
        onChange={(f) => params.set({ filter: f, page: 0 })}
      >
        <label className="cb-search">
          <svg aria-hidden="true" width="14" height="14" viewBox="0 0 24 24" fill="none"
            stroke="var(--tx3)" strokeWidth="2">
            <circle cx="11" cy="11" r="7" />
            <path d="m20 20-3.5-3.5" />
          </svg>
          <input
            value={q}
            onChange={(e) => params.set({ q: e.target.value, page: 0 }, true)}
            placeholder={t('v2.cameras.find')}
            aria-label={t('v2.cameras.find')}
          />
        </label>
      </FilterChips>

      <LoadError error={board.error} onRetry={board.reload} what="load.cameraList" />

      {board.status === 'loading' && <div className="cb-note">{t('v2.cameras.loading')}</div>}
      {board.status === 'error' && board.entries.length === 0 && (
        <div className="cb-note">{t('v2.cameras.loadFailed')}</div>
      )}
      {noCameras && <NoCamerasYet />}
      {board.status === 'ready' && !noCameras && selection.length === 0 && (
        <div className="cb-note">
          {t('v2.cameras.noMatch')}
        </div>
      )}

      {drawn.length > 0 && (
        <div className={`cb-grid cb-grid--n${n}`}>
          {drawn.map((entry) => (
            <BoardTile
              key={entry.id}
              entry={entry}
              filter={filter}
              onOpen={() => params.set({ camera: entry.id })}
            />
          ))}
        </div>
      )}

      {selection.length > 0 && (
        <div className="cb-foot">
          <span>
            {t('v2.cameras.foot', {
              n: formatCount(drawn.length, language),
              m: formatCount(selection.length, language),
            })}
          </span>
          {drawn.length < selection.length && (
            <button type="button" className="linkbtn" onClick={() => setMore((m) => m + 1)}>
              {t('v2.cameras.showMore')}
            </button>
          )}
        </div>
      )}

      {camera && board.status === 'ready' && (
        <CameraView
          entries={walkable}
          currentId={camera}
          filter={filter}
          onChange={(id) => params.set({ camera: id }, true)}
          onClose={() => params.set({ camera: null }, true)}
        />
      )}
    </div>
  );
}
