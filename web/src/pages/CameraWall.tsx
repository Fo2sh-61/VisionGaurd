/** The camera wall: a dark grid of the Cameras page's current filter and
 *  search, in its grid size, paged when the cameras do not fit. The Full
 *  screen button puts the screen into real full screen (no browser bar, no
 *  taskbar); leaving full screen leaves the wall. Opened any other way (a
 *  link, a reload) it fills the window instead.
 *
 *  Top bar: title (page and filter), cameras up of total, alerts waiting, the
 *  real clock, grid size, pager (n / m), Exit. Escape exits, the left and
 *  right arrows turn the page, and a tile opens the single camera on top of
 *  the wall (Escape then closes only that).
 *
 *  A tile shows only its name, picture state, feature and reading (a plate
 *  chip for a gate). Rings come from real events and clear when the cause
 *  clears: amber for an unknown plate or a station away, red for a person in
 *  a restricted zone or a station absent, and each is named in words too.
 *
 *  It is the same page at a different route, not a new mode of the engine:
 *  tiles are quiet (they never raise a camera's analysis), draw no overlay
 *  but the zone picture, and ask for pictures only while on screen. */

import { useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useLanguage } from '@/app/LanguageContext';
import { useSite, useSiteName } from '@/app/SiteContext';
import { useAttention } from '@/app/useAttention';
import { useCameraBoard } from '@/app/useCameraBoard';
import { BoardTile } from '@/components/cameras/BoardTile';
import { CameraView } from '@/components/cameras/CameraView';
import { filterLabelKey, select } from '@/components/cameras/board';
import { GRID_SIZES, useBoardParams } from '@/components/cameras/useBoardParams';
import { formatCount } from '@/services/format';
import { NoCamerasYet } from '@/components/NoCamerasYet';

/** The site's clock: weekday, day, month and time, in the chosen language. */
function useWallClock(language: string, offsetMinutes: number | null): string {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1_000);
    return () => clearInterval(timer);
  }, []);
  // The site's own clock when the engine has told us its offset; otherwise the
  // computer's. Never one passed off as the other.
  const when = offsetMinutes === null ? new Date(now) : new Date(now + offsetMinutes * 60_000);
  try {
    return new Intl.DateTimeFormat(language === 'ar' ? 'ar-EG' : 'en-GB', {
      weekday: 'short', day: 'numeric', month: 'short',
      hour: 'numeric', minute: '2-digit',
      ...(offsetMinutes === null ? {} : { timeZone: 'UTC' }),
    }).format(when);
  } catch {
    return when.toISOString();
  }
}

export function CameraWall() {
  const { t, language } = useLanguage();
  const navigate = useNavigate();
  const site = useSite().site;
  const siteName = useSiteName();
  const board = useCameraBoard();
  const attention = useAttention();
  const params = useBoardParams();
  const { filter, q, n, camera } = params;
  const clock = useWallClock(language, site ? site.tzOffsetMinutes : null);

  const selection = useMemo(
    () => select(board.entries, filter, q, t),
    [board.entries, filter, q, t],
  );
  const per = n * n;
  const pages = Math.max(1, Math.ceil(selection.length / per));
  // If the selection shrinks while on a later page, the wall returns to the
  // last page that exists.
  const page = Math.min(params.page, pages - 1);
  const tiles = selection.slice(page * per, page * per + per);

  const leave = () => navigate(`/cameras${params.query({ camera: null })}`);
  // In real full screen, Exit leaves full screen first; the listener below
  // then leaves the wall, so both ways out end in the same place.
  const exit = () => {
    if (document.fullscreenElement) void document.exitFullscreen().catch(leave);
    else leave();
  };

  // The browser takes Escape for itself in full screen and never passes it
  // on, so leaving full screen (Escape, F11, the browser's own bar) is what
  // closes the wall. A wall opened without full screen is left alone here.
  const leaveRef = useRef(leave);
  leaveRef.current = leave;
  useEffect(() => {
    let wasFull = document.fullscreenElement !== null;
    const onChange = () => {
      if (document.fullscreenElement) wasFull = true;
      else if (wasFull) leaveRef.current();
    };
    document.addEventListener('fullscreenchange', onChange);
    return () => {
      document.removeEventListener('fullscreenchange', onChange);
      // Leaving the wall by any other route (back button, a link) must not
      // strand the console in full screen.
      if (document.fullscreenElement) void document.exitFullscreen().catch(() => {});
    };
  }, []);
  const turn = (d: number) => params.set({ page: (page + d + pages) % pages }, true);

  // Escape and the arrows, unless the single camera is open over the wall
  // (it stops these first).
  const latest = useRef({ exit, turn, open: camera !== null });
  latest.current = { exit, turn, open: camera !== null };
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (latest.current.open) return;
      if (e.key === 'Escape') latest.current.exit();
      else if (e.key === 'ArrowRight') latest.current.turn(1);
      else if (e.key === 'ArrowLeft') latest.current.turn(-1);
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, []);

  const alertsText =
    attention.status === 'error'
      ? t('v2.cameras.wallAlertsUnavailable')
      : attention.status === 'loading' ? null
        : attention.items.length === 1
          ? t('v2.cameras.wallAlert')
        : attention.items.length > 0
          ? t('v2.cameras.wallAlerts', { n: formatCount(attention.items.length, language) })
          : null;
  const alertsFailed = attention.status === 'error';

  const walkable = selection.some((e) => e.id === camera) ? selection : board.entries;

  return (
    <div className="cb-wall" role="dialog" aria-label={t('v2.cameras.wallBtn')}>
      <div className="cb-wall__bar">
        <span className="cb-wall__title">
          {filter === 'all'
            ? (siteName
              ? t('v2.cameras.wallTitleAll', { name: siteName })
              : t('v2.cameras.wallTitleAllNoName'))
            : t('v2.cameras.wallTitle', { filter: t(filterLabelKey(filter)) })}
        </span>
        <span className="cb-wall__up">
          <i />
          {board.status === 'ready'
            ? t('v2.shell.camsUp', {
                up: formatCount(board.up, language),
                total: formatCount(board.total, language),
              })
            : t(board.status === 'loading' ? 'v2.cameras.loading' : 'v2.cameras.loadFailed')}
        </span>
        {alertsText && (
          <span className={`cb-wall__alerts${alertsFailed ? ' cb-wall__alerts--unknown' : ''}`}>
            <i />
            {alertsText}
          </span>
        )}
        <span className="cb-wall__spacer" />
        <span className="cb-wall__clock" dir="ltr">{clock}</span>

        <div className="cb-wall__grids" role="group" aria-label={t('v2.cameras.gridSize')}>
          {GRID_SIZES.map((size) => (
            <button
              key={size}
              type="button"
              className={size === n ? 'is-on' : ''}
              aria-pressed={size === n}
              onClick={() => params.set({ n: size, page: 0 }, true)}
            >
              {size}×{size}
            </button>
          ))}
        </div>

        <div className="cb-pager cb-pager--wall" dir="ltr" style={{ opacity: pages > 1 ? 1 : 0.4 }}>
          <button type="button" onClick={() => turn(-1)} title={t('v2.cameras.prevPage')}
            aria-label={t('v2.cameras.prevPage')} disabled={pages < 2}>‹</button>
          <span>{t('v2.cameras.pageOf', { n: page + 1, m: pages })}</span>
          <button type="button" onClick={() => turn(1)} title={t('v2.cameras.nextPage')}
            aria-label={t('v2.cameras.nextPage')} disabled={pages < 2}>›</button>
        </div>

        <button type="button" className="cb-wall__exit" onClick={exit} title={t('v2.cameras.wallExit')}>
          <svg aria-hidden="true" width="13" height="13" viewBox="0 0 24 24" fill="none"
            stroke="currentColor" strokeWidth="2.2" strokeLinecap="round">
            <path d="M9 4v5H4M15 4v5h5M9 20v-5H4M15 20v-5h5" />
          </svg>
          {t('v2.cameras.wallExitShort')}
        </button>
      </div>

      {tiles.length === 0 ? (
        <div className="cb-wall__empty">
          {board.status !== 'ready' ? ''
            : board.entries.length === 0 ? <NoCamerasYet />
              : t('v2.cameras.wallEmpty')}
        </div>
      ) : (
        <div
          className="cb-wall__grid"
          style={{
            gridTemplateColumns: `repeat(${n}, minmax(0, 1fr))`,
            gridTemplateRows: `repeat(${n}, minmax(0, 1fr))`,
          }}
        >
          {tiles.map((entry) => (
            <BoardTile
              key={entry.id}
              entry={entry}
              filter={filter}
              variant="wall"
              columns={n}
              onOpen={() => params.set({ camera: entry.id })}
            />
          ))}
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
