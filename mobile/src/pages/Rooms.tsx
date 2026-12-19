import '@/styles/nursery/rooms.css';
import { useEffect, useRef, useState } from 'react';
import { RoomEditor } from '@/components/rooms/RoomEditor';
import { RoomPanel } from '@/components/rooms/RoomPanel';
import { RoomScene } from '@/components/rooms/RoomScene';
import { DayStrip, DayLegend } from '@/components/rooms/DayStrip';
import { DataNotice, Empty, LoadError } from '@/components/ui';
import { FilterSheet } from '@/components/v2/FilterSheet';
import { PageCover } from '@/components/v2/PageCover';
import { PageHead } from '@/components/v2/PageHead';
import { StatTile, StatTiles } from '@/components/v2/StatTiles';
import { createRoom, deleteRoom, getCameras, getRooms, getSchoolProfile, updateRoom } from '@/services/api';
import type { Camera, Room, RoomDraft } from '@/types';
import { useCapability } from '@/app/CapabilityContext';
import { useAccount } from '@/app/AuthContext';
import { useAsync } from '@/app/useAsync';
import { useCameraBoard } from '@/app/useCameraBoard';
import { useLinkedItem } from '@/app/useLinkedItem';
import { useLanguage, useT } from '@/app/LanguageContext';
import { useToast } from '@/app/ToastContext';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { formatCount, formatPercent } from '@/services/format';
import { CHIP } from '@/app/zonesView';
import { NoCamerasYet, useNoCameras } from '@/components/NoCamerasYet';
import {
  chipText, matchesFilter, overPlaces, rangeText, ratioText, roomTone, roomTotals, whyText, type RoomFilter,
} from '@/app/roomsView';

/** Room state changes when a teacher walks in or out. */
const ROOM_REFRESH_MS = 5_000;

const NO_ROOMS: Room[] = [];
const NO_CAMERAS: Camera[] = [];

/** Now, ticking once a second, for "alone for 0:45" and the strips. */
function useNow(): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1_000);
    return () => clearInterval(timer);
  }, []);
  return now;
}

/** Rooms: is a teacher with the children, right now, in every room?
 *
 *  A room is a floor drawn on one camera. The page says what the engine
 *  decided - never a child's name, never one number where there are four
 *  sources (a range, each source on its own in the panel), never a figure the
 *  engine could not give. */
export function Rooms() {
  const { language } = useLanguage();
  const capability = useCapability('rooms');
  const t = useT();
  const toast = useToast();
  const navigate = useNavigate();
  const isAdmin = useAccount().role === 'admin';   // a hint; the server decides
  const noCameras = useNoCameras();
  const now = useNow();
  // An alert lands here on one room: `?room=` is the one the engine named.
  const linked = useLinkedItem('room');

  const {
    data: rooms, error: roomsError, loading: roomsLoading, reload,
  } = useAsync(() => getRooms(), [], NO_ROOMS, ROOM_REFRESH_MS);
  const { data: cameras } = useAsync(() => getCameras(language), [language], NO_CAMERAS, 15_000);
  const { data: school } = useAsync(() => getSchoolProfile(), [], null);
  const board = useCameraBoard();
  const roomCameras = board.entries.some((e) => (e.features as string[]).includes('rooms'));
  const hours = school?.hoursFrom ? { from: school.hoursFrom, to: school.hoursTo } : null;

  const [filter, setFilter] = useState<RoomFilter>('all');
  const [query, setQuery] = useState('');
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [big, setBig] = useState(false);   // the picture shown full size
  const [editing, setEditing] = useState<string | 'new' | null>(null);
  const [busy, setBusy] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  const opened = useRef<string | null>(null);
  useEffect(() => {
    if (!linked.id || opened.current === linked.id) return;
    if (!rooms.some((r) => r.id === linked.id)) return;
    opened.current = linked.id;
    setSelectedId(linked.id);
  }, [linked.id, rooms]);

  // Ctrl K's "Draw a room" lands as `?new=1`. Read once, then dropped from the
  // address so a refresh does not open the editor again. A Teacher never gets
  // the editor, so for them it is only dropped.
  const [searchParams, setSearchParams] = useSearchParams();
  const wantsNew = searchParams.get('new') === '1';
  useEffect(() => {
    if (!wantsNew) return;
    if (isAdmin) { setEditing('new'); setFormError(null); }
    const next = new URLSearchParams(searchParams);
    next.delete('new');
    setSearchParams(next, { replace: true });
  }, [wantsNew, isAdmin, searchParams, setSearchParams]);

  const cameraOf = (id: string) => cameras.find((c) => c.id === id);
  // A link (a bell item, an old bookmark) names a room that is gone: say so.
  const linkedGone = linked.id !== null && !roomsLoading && !roomsError
    && !rooms.some((r) => r.id === linked.id);
  const selected = rooms.find((r) => r.id === selectedId) ?? null;
  const editingRoom = editing && editing !== 'new' ? rooms.find((r) => r.id === editing) : undefined;
  // The engine does not answer: what is on screen may be old, so no number
  // and no state is shown as current (rule 4).
  const down = roomsError !== null;
  const totals = roomTotals(rooms);
  const notRunning = !roomsLoading && !roomsError && rooms.length === 0
    && board.status === 'ready' && !roomCameras;

  const needle = query.trim().toLowerCase();
  const shown = rooms.filter((r) => matchesFilter(r, filter) && (!needle || r.name.toLowerCase().includes(needle)));

  async function run(action: () => Promise<unknown>, done: string, failure: string) {
    setBusy(true);
    setFormError(null);
    try {
      await action();
      toast.show(done, 'good');
      reload();
      return true;
    } catch (error) {
      const reason = error instanceof Error ? error.message : t('v2.rooms.engineRefused');
      setFormError(t('v2.rooms.notChanged', { what: failure, reason }));
      return false;
    } finally {
      setBusy(false);
    }
  }

  async function save(draft: RoomDraft) {
    const ok = await run(
      () => (editingRoom ? updateRoom(editingRoom.id, draft) : createRoom(draft)),
      t('v2.rooms.toastSaved'), draft.name);
    if (ok) setEditing(null);
  }

  async function remove(room: Room) {
    const ok = await run(() => deleteRoom(room.id), t('v2.rooms.toastDeleted'), room.name);
    if (ok) {
      setEditing(null);
      setSelectedId(null);
    }
  }

  function startEdit(room: Room | null) {
    if (!isAdmin) return;   // a Teacher never reaches the editor
    setEditing(room ? room.id : 'new');
    setFormError(null);
  }

  function openWall() {
    navigate('/cameras/wall?filter=rooms');
  }

  const toggleTile = (next: RoomFilter) => setFilter(filter === next ? 'all' : next);
  const dash = (n: number) => (down ? '—' : formatCount(n, language));

  if (editing !== null) {
    return (
      <RoomEditor
        room={editingRoom ?? null}
        cameras={cameras}
        hours={hours}
        busy={busy}
        error={formError}
        onSave={(draft) => void save(draft)}
        onCancel={() => { setEditing(null); setFormError(null); }}
        onDelete={editingRoom ? () => void remove(editingRoom) : undefined}
      />
    );
  }

  const chips: { value: RoomFilter; label: string }[] = [
    { value: 'all', label: t('v2.rooms.filterAll') },
    { value: 'attention', label: t('v2.rooms.filterAttention') },
    { value: 'ok', label: t('v2.rooms.filterOk') },
  ];

  const bigCamera = selected && big && !down ? cameraOf(selected.cameraId) : undefined;

  return (
    <>
      <div className="rm__page">
        <DataNotice capability={capability} />
        <PageHead
          title={t('v2.nursery.rooms.title')}
          lead={t('v2.nursery.rooms.lead')}
          actions={(
            <>
              {!isAdmin && <span className="rm__readonly">{t('v2.rooms.readOnly')}</span>}
              <button type="button" className="rm__wall" title={t('v2.rooms.wallT')}
                disabled={!roomCameras} onClick={openWall}>
                <svg aria-hidden="true" width="14" height="14" viewBox="0 0 24 24" fill="none"
                  stroke="currentColor" strokeWidth="2.2" strokeLinecap="round">
                  <path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5" />
                </svg>
                {t('v2.rooms.wall')}
              </button>
              {isAdmin && (
                <button type="button" className="rm__draw" onClick={() => startEdit(null)}>
                  + {t('v2.rooms.addRoom')}
                </button>
              )}
            </>
          )}
        />

        <StatTiles>
          <StatTile label={t('v2.rooms.tileOk')} value={dash(totals.ok)} tone="good"
            active={filter === 'ok'} onClick={() => toggleTile('ok')} />
          <StatTile label={t('v2.rooms.tileAlone')} value={dash(totals.alone)} tone="bad"
            note={t('v2.rooms.tileAloneNote')}
            active={filter === 'alone'} onClick={() => toggleTile('alone')} />
          <StatTile label={t('v2.rooms.tileCant')} value={dash(totals.cant)} tone="warn"
            active={filter === 'cantConfirm'} onClick={() => toggleTile('cantConfirm')} />
          <StatTile label={t('v2.rooms.tileBelow')} value={dash(totals.below)} tone="warn"
            note={t('v2.rooms.tileBelowNote')}
            active={filter === 'below'} onClick={() => toggleTile('below')} />
          <StatTile label={t('v2.rooms.tileNotWatched')} value={dash(totals.notWatched)} muted
            active={filter === 'notWatched'} onClick={() => toggleTile('notWatched')} />
        </StatTiles>

        <FilterSheet active={(filter !== 'all' ? 1 : 0) + (needle ? 1 : 0)}>
          <div className="rm__chips">
            {chips.map((c) => (
              <button key={c.value} type="button" aria-pressed={filter === c.value}
                className={`rm__chip${filter === c.value ? ' rm__chip--on' : ''}`}
                onClick={() => setFilter(c.value)}>
                {c.label}
              </button>
            ))}
          </div>
          <input type="search" className="rm__search" value={query} placeholder={t('v2.rooms.search')}
            aria-label={t('v2.rooms.search')} onChange={(e) => setQuery(e.target.value)} />
        </FilterSheet>
        <DayLegend />

        <LoadError error={roomsError} onRetry={reload} what="v2.rooms.loadWhat" />
        {linkedGone && <div className="linked-missing" role="status">{t('v2.rooms.linkedGone')}</div>}
        <LoadError error={formError} what="v2.rooms.loadWhat" />
        {roomsLoading && rooms.length === 0 && (
          <div className="rm__grid" role="status" aria-label={t('v2.rooms.loading')}>
            {[0, 1, 2, 3, 4, 5].map((n) => (
              <div key={n} className="rm__item rm__item--skeleton" aria-hidden="true">
                <div className="rm__pic rm__skel" />
                <div className="rm__skelbody"><div className="rm__skelbar" /><div className="rm__skelbar rm__skelbar--short" /></div>
              </div>
            ))}
          </div>
        )}
        {!roomsLoading && !roomsError && rooms.length === 0 && (
          // Never demo rooms. None drawn is an empty list, said plainly.
          noCameras ? <NoCamerasYet /> : (
          <Empty>
            <div>{t(notRunning ? 'v2.rooms.off' : isAdmin ? 'v2.rooms.emptyManager' : 'v2.rooms.emptyTeacher')}</div>
            {isAdmin && (
              <button type="button" className="rm__draw" onClick={() => startEdit(null)}>
                + {t('v2.rooms.addRoom')}
              </button>
            )}
          </Empty>
          )
        )}
        {rooms.length > 0 && shown.length === 0 && <div className="rm__statenote">{t('v2.rooms.noMatch')}</div>}

        <div className="rm__grid">
          {shown.map((room) => (
            <RoomCard key={room.id} room={room} camera={cameraOf(room.cameraId)} down={down} nowMs={now}
              hours={hours} selected={selectedId === room.id}
              linkRef={room.id === linked.id ? linked.ref : undefined}
              onOpen={() => { setSelectedId(room.id); setBig(false); }} />
          ))}
        </div>

        <div className="rm__foot">{t('v2.rooms.foot')}</div>
      </div>

      {selected && bigCamera && (
        <PageCover
          title={selected.name}
          sub={(
            <>
              <span className="rm__state" style={CHIP[roomTone(selected.state)]}>
                {selected.state === 'alone' && <i className="rm__dot" />}
                {chipText(selected, t, now)}
              </span>
              {' '}{t('v2.rooms.bigCam', { camera: bigCamera.name })}
            </>
          )}
          onClose={() => setBig(false)}
          actions={(
            <>
              <button type="button" className="rm__wall" title={t('v2.rooms.wallT')}
                disabled={!roomCameras} onClick={openWall}>
                {t('v2.rooms.wall')}
              </button>
              <button type="button" className="rm__wall" onClick={() => setBig(false)}>
                {t('v2.rooms.smaller')}
              </button>
            </>
          )}
        >
          <div className="rm__bigpic" dir="ltr">
            <RoomScene camera={bigCamera} room={selected} variant="detail" />
          </div>
        </PageCover>
      )}

      {selected && (
        <RoomPanel
          room={selected}
          camera={cameraOf(selected.cameraId)}
          isAdmin={isAdmin}
          down={down}
          hours={hours}
          nowMs={now}
          onClose={() => { setSelectedId(null); setBig(false); }}
          enlarged={!!bigCamera}
          onEnlarge={() => setBig((v) => !v)}
          wallDisabled={!roomCameras}
          onWall={openWall}
          onEdit={() => startEdit(selected)}
          onChanged={reload}
        />
      )}
    </>
  );
}

function RoomCard({ room, camera, down, nowMs, hours, selected, linkRef, onOpen }: {
  room: Room;
  camera: Camera | undefined;
  down: boolean;
  nowMs: number;
  hours: { from: string; to: string } | null;
  selected: boolean;
  linkRef?: (el: HTMLElement | null) => void;
  onOpen: () => void;
}) {
  const t = useT();
  const { language } = useLanguage();
  const notWatched = room.state === 'notWatched';
  const range = rangeText(room.children, language);
  const people = rangeText(room.sources.peopleInView, language);
  const places = formatCount(room.places, language);
  const staff = room.sources.staffByFace;
  const ratio = ratioText(room, language);
  const sup = room.supervisedToday;
  const needsTeacher = room.state === 'alone' || room.state === 'cantConfirm';
  const chip = down || notWatched || room.state === 'noOneSeen' ? CHIP.neutral : CHIP[roomTone(room.state)];

  // The bar: solid to the low end, faint to the high end.
  const cap = room.children && room.places > 0
    ? { lo: Math.min(room.children.lo / room.places, 1), hi: Math.min(room.children.hi / room.places, 1) }
    : null;
  const capClass = overPlaces(room) ? 'rm__cap--rd' : cap && cap.lo >= 0.85 ? 'rm__cap--am' : '';

  const line1 = down ? '—'
    : range ? t('v2.rooms.lineChildren', { range, places })
      : people ? t('v2.rooms.linePeople', { range: people, places })
        : t('v2.rooms.lineNone', { places });
  const byModel = room.sources.adultsByModel ?? 0;
  const faceText = down || notWatched || staff === null ? t('v2.rooms.teachersDash')
    : staff > 0 ? t('v2.rooms.teachersFace', { n: formatCount(staff, language) })
      : t('v2.rooms.teachersNone');
  const modelText = !down && !notWatched && byModel > 0
    ? t('v2.rooms.teachersModel', { n: formatCount(byModel, language) }) : null;
  const teachers = modelText ? (staff === 0 ? modelText : `${faceText} · ${modelText}`) : faceText;

  return (
    <div
      ref={linkRef}
      aria-current={linkRef ? true : undefined}
      className={`rm__item${selected ? ' rm__item--selected' : room.state === 'alone' && !down ? ' rm__item--alert' : ''}`}
    >
      <button type="button" className="rm__card" aria-pressed={selected}
        aria-label={t('v2.rooms.openRoom', { name: room.name })} onClick={onOpen}>
        <div className="rm__pic" dir="ltr">
          {camera
            ? <RoomScene camera={camera} room={room} variant="card" quiet />
            : <div className="rm__nopic">{t('v2.rooms.cameraGone')}</div>}
          <span className="rm__piccam">{camera?.name ?? '—'}</span>
        </div>
        <div className="rm__cardbody">
          <div className="rm__namerow">
            <span className="rm__name" title={room.name}>{room.name}</span>
            <span className="rm__sup" title={t('v2.rooms.supervisedTitle')}
              style={needsTeacher && !down ? CHIP.warn : CHIP.good}>
              {down || sup === null || notWatched ? '—' : formatPercent(sup, language, 1)}
            </span>
            <span className="rm__state" style={chip}>
              {room.state === 'alone' && !down && <i className="rm__dot" />}
              {down ? t('v2.rooms.stateNoData') : chipText(room, t, nowMs)}
            </span>
          </div>
          <div className="rm__line">
            <span>{line1}</span>
            {!down && overPlaces(room) && <span className="rm__over">{t('v2.rooms.overPlaces')}</span>}
          </div>
          {!down && cap && (
            <div className={`rm__cap ${capClass}`} dir="ltr" aria-hidden="true">
              <i className="is-range" style={{ width: `${cap.hi * 100}%` }} />
              <i style={{ width: `${cap.lo * 100}%` }} />
            </div>
          )}
          {down && <div className="rm__why">{t('v2.rooms.down')}</div>}
          {!down && notWatched && <div className="rm__why">{whyText(room, t)}</div>}
          {!down && room.state === 'alone' && room.aloneUntested && (
            <div className="rm__why">{t('v2.rooms.untested')}</div>
          )}
          <div className={`rm__line${room.state === 'alone' && staff === 0 ? ' rm__hot' : needsTeacher && staff === 0 ? ' rm__warn' : ''}`}>
            <span>{teachers}</span>
          </div>
          <div className={`rm__line${room.belowTarget && !down ? ' rm__warn rm__strong' : ''}`}>
            <span>
              {ratio && !down
                ? t('v2.rooms.ratio', { ratio, t: formatCount(room.targetRatio, language) })
                : t('v2.rooms.ratioDash', { t: formatCount(room.targetRatio, language) })}
            </span>
          </div>
          {!down && room.belowTarget && <div className="rm__why rm__warn">{t('v2.rooms.belowInfo')}</div>}
          {!down && <DayStrip room={room} hours={hours} nowMs={nowMs} />}
        </div>
      </button>
    </div>
  );
}
