import { useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { PickupPanel } from '@/components/pickup/PickupPanel';
import { DataNotice, Empty, LoadError } from '@/components/ui';
import { Avatar } from '@/components/v2/Avatar';
import { LiveStrip } from '@/components/v2/LiveStrip';
import { PageHead } from '@/components/v2/PageHead';
import { Segmented } from '@/components/v2/Segmented';
import { StatTile, StatTiles } from '@/components/v2/StatTiles';
import {
  exportPickups, getCameras, getPickups, getPickupSummary, getSchoolProfile,
} from '@/services/api';
import { formatCount, formatTime } from '@/services/format';
import type { PickupKind, PickupRow } from '@/services/wire';
import type { Camera } from '@/types';
import { useAccount } from '@/app/AuthContext';
import { useAsync } from '@/app/useAsync';
import { useCapability } from '@/app/CapabilityContext';
import { useLanguage, useT } from '@/app/LanguageContext';
import { useLinkedItem, LINKED_STYLE } from '@/app/useLinkedItem';
import { pathFor } from '@/app/navigation';
import { useSite } from '@/app/SiteContext';
import { useDoors } from '@/app/useDoors';
import { CHIP } from '@/app/zonesView';
import {
  adultName, childName, needsCheck, reasonText, relationLabel, resultHead, resultTone,
} from '@/app/pickupView';

/** The log changes whenever a child leaves a door. */
const REFRESH_MS = 10_000;

const NO_ROWS: PickupRow[] = [];
const NO_CAMERAS: Camera[] = [];

type ResultFilter = 'all' | 'authorised' | 'notAuthorised' | 'notSure' | 'waiting';

function matches(row: PickupRow, filter: ResultFilter): boolean {
  switch (filter) {
    case 'authorised': return row.result === 'authorised';
    case 'notAuthorised': return row.result === 'notAuthorised';
    case 'notSure': return row.result === 'notSure';
    case 'waiting': return needsCheck(row);
    default: return true;
  }
}

/** Pickup log: which child left with which adult, and when.
 *
 *  The engine decides every row (pairing, permission, how sure); this page
 *  words them. A match is "Sure" or "Not sure", never a percent. Nothing here
 *  says a message reached a parent: none is sent. A Teacher sees today only,
 *  and the request itself carries no other day (the engine refuses one). */
export function Pickup() {
  const { language } = useLanguage();
  const t = useT();
  const capability = useCapability('pickup');
  const navigate = useNavigate();
  const isAdmin = useAccount().role === 'admin';   // a hint; the server decides
  const linked = useLinkedItem('pickup');
  // The site's date, not this computer's. '' until the engine has said it.
  const today = useSite().site?.today ?? '';

  const [params] = useSearchParams();
  // Insights opens the log on a day (`?date=`); only a manager's request carries it.
  const [date, setDate] = useState(params.get('date') ?? '');
  // Only a manager who picked a day sends one. Everyone else sends none, and
  // the engine answers for the site's today: the browser clock never decides.
  const picked = isAdmin && date ? date : undefined;
  const day = picked ?? today;
  const [view, setView] = useState<PickupKind>('pickup');
  const [filter, setFilter] = useState<ResultFilter>('all');
  const [family, setFamily] = useState('');
  const [query, setQuery] = useState('');
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [exporting, setExporting] = useState(false);
  const [exportError, setExportError] = useState<string | null>(null);

  const {
    data: rows, error: rowsError, loading: rowsLoading, reload: reloadRows,
  } = useAsync(() => getPickups({ date: picked, kind: view }), [picked, view], NO_ROWS, REFRESH_MS);
  const { data: summary, error: summaryError, reload: reloadSummary } = useAsync(
    () => getPickupSummary(picked), [picked], null, REFRESH_MS);
  const { data: cameras } = useAsync(() => getCameras(language), [language], NO_CAMERAS, 15_000);
  const { data: school } = useAsync(() => (isAdmin ? getSchoolProfile() : Promise.resolve(null)), [isAdmin], null);

  // A door is a camera with the pickup feature AND a door type.
  const doors = useDoors();
  const doorIds = doors.ids;
  const doorCameras = cameras.filter((c) => doorIds.has(c.id));
  const notRunning = doors.ready && doorIds.size === 0;
  const down = rowsError !== null;

  const reloadAll = () => { reloadRows(); reloadSummary(); };
  const cameraName = (id: string) => cameras.find((c) => c.id === id)?.name ?? null;

  // An alert lands here on one row: `?pickup=` is the id the engine named.
  const opened = useRef<string | null>(null);
  // The linked row, once seen on either tab, is found for good: a later tab
  // switch by hand must not turn that into "not in this list".
  const [foundId, setFoundId] = useState<string | null>(null);
  useEffect(() => {
    if (!linked.id || opened.current === linked.id) return;
    if (!rows.some((r) => r.id === linked.id)) return;
    opened.current = linked.id;
    setFoundId(linked.id);
    setSelectedId(linked.id);
  }, [linked.id, rows]);
  // An alert can name a row on the other tab (an arrival-door row). Look for
  // it there, and switch to that tab when it is found.
  const [otherChecked, setOtherChecked] = useState<string | null>(null);
  const missingHere = linked.id !== null && foundId !== linked.id && !rowsLoading && !rowsError
    && !rows.some((r) => r.id === linked.id);
  useEffect(() => {
    if (!missingHere || !linked.id || otherChecked === `${linked.id}:${day}`) return;
    const id = linked.id;
    let live = true;
    getPickups({ date: picked, kind: view === 'pickup' ? 'arrival' : 'pickup' })
      .then((other) => {
        if (!live) return;
        setOtherChecked(`${id}:${day}`);
        if (other.some((r) => r.id === id)) {
          setFoundId(id);
          setView(view === 'pickup' ? 'arrival' : 'pickup');
          setFilter('all');
        }
      })
      .catch(() => { if (live) setOtherChecked(`${id}:${day}`); });
    return () => { live = false; };
  }, [missingHere, linked.id, day, picked, view, otherChecked]);
  const linkedGone = missingHere && otherChecked === `${linked.id}:${day}`;

  const families = useMemo(
    () => Array.from(new Set(rows.map((r) => r.family).filter((f): f is string => !!f)))
      .sort((a, b) => a.localeCompare(b)),
    [rows],
  );
  const needle = query.trim().toLowerCase();
  const shown = rows.filter((r) => {
    if (!matches(r, filter)) return false;
    if (family && r.family !== family) return false;
    if (!needle) return true;
    return [childName(t, r), adultName(t, r), r.family ?? '', relationLabel(t, r.relation)]
      .some((text) => text.toLowerCase().includes(needle));
  });
  const selected = rows.find((r) => r.id === selectedId) ?? null;

  // The tiles come from the engine's own count of the day. Without it they
  // say so with a dash: never a 0 that reads as "nothing happened".
  // No door is watched and nothing is listed: a 0 would be a count nobody made.
  const unmeasured = notRunning && rows.length === 0;
  const known = summary !== null && summaryError === null && !unmeasured;
  const dash = (n: number | undefined) => (known && n !== undefined ? formatCount(n, language) : '—');
  // The summary's result counts cover arrivals and pickups together, so the
  // result tiles are counted from this tab's own rows: a tile and the list it
  // filters always agree.
  const rowsKnown = !rowsError && !rowsLoading && !unmeasured;
  const rowDash = (count: number) => (rowsKnown ? formatCount(count, language) : '—');
  const toggle = (next: ResultFilter) => setFilter(filter === next ? 'all' : next);

  async function exportCsv() {
    setExporting(true);
    setExportError(null);
    try {
      await exportPickups(day);
    } catch (e) {
      setExportError(t('v2.pickup.exportFailed', {
        reason: e instanceof Error ? e.message : t('v2.rooms.engineRefused'),
      }));
    } finally {
      setExporting(false);
    }
  }

  const windowNote = school?.arrivalWindow && school.pickupWindow
    ? t('v2.pickup.doorNote', {
      a: t('v2.settings.hoursRange', { from: school.arrivalWindow.from, to: school.arrivalWindow.to }),
      p: t('v2.settings.hoursRange', { from: school.pickupWindow.from, to: school.pickupWindow.to }),
    })
    : undefined;

  const cols = 'pk__cols';

  return (
    <>
      <div className="pk">
        <DataNotice capability={capability} />
        <PageHead
          title={t('v2.nursery.pickup.title')}
          lead={t('v2.nursery.pickup.lead')}
          actions={isAdmin ? (
            <>
              <label className="pk__date">
                <span>{t('v2.pickup.date')}</span>
                <input type="date" className="pk__input" value={date || today} max={today || undefined}
                  aria-label={t('v2.pickup.date')} onChange={(e) => setDate(e.target.value)} />
              </label>
              <button type="button" className="zn__draw" disabled={exporting || down || !day}
                onClick={() => void exportCsv()}>
                {t(exporting ? 'v2.pickup.exporting' : 'v2.pickup.exportCsv')}
              </button>
            </>
          ) : (
            <span className="zn__readonly">{t('v2.pickup.teacherToday')}</span>
          )}
        />

        {exportError && <div className="pk__error" role="alert">{exportError}</div>}

        {doorCameras.length > 0 && (
          <LiveStrip
            cameras={doorCameras}
            filter="pickup"
            max={3}
            title={t('v2.pickup.doorLive')}
            note={windowNote}
          />
        )}

        <StatTiles minWidth={120}>
          <StatTile
            label={t(view === 'pickup' ? 'v2.pickup.tilePickups' : 'v2.pickup.tileArrivals')}
            value={dash(view === 'pickup' ? summary?.pickups : summary?.arrivals)}
            active={filter === 'all'} onClick={() => setFilter('all')} />
          <StatTile label={t('v2.pickup.tileAuthorised')} value={rowDash(rows.filter((r) => r.result === 'authorised').length)} tone="good"
            active={filter === 'authorised'} onClick={() => toggle('authorised')} />
          <StatTile label={t('v2.pickup.tileNotAuthorised')} value={rowDash(rows.filter((r) => r.result === 'notAuthorised').length)} tone="bad"
            active={filter === 'notAuthorised'} onClick={() => toggle('notAuthorised')} />
          <StatTile label={t('v2.pickup.tileNotSure')} value={rowDash(rows.filter((r) => r.result === 'notSure').length)} tone="warn"
            active={filter === 'notSure'} onClick={() => toggle('notSure')} />
          <StatTile label={t('v2.pickup.tileWaiting')} value={rowDash(rows.filter(needsCheck).length)} tone="warn"
            active={filter === 'waiting'} onClick={() => toggle('waiting')} />
          {view === 'pickup' && (
            <StatTile label={t('v2.pickup.tileCollected')} value={dash(summary?.childrenCollected)}
              note={known && summary
                ? t('v2.pickup.tileCollectedNote', { n: formatCount(summary.childrenEnrolled, language) })
                : undefined} />
          )}
        </StatTiles>

        <div className="pk__tools">
          <Segmented<PickupKind>
            value={view}
            onChange={(next) => { setView(next); setFilter('all'); setSelectedId(null); }}
            options={[
              { value: 'pickup', label: t('v2.pickup.viewPickups') },
              { value: 'arrival', label: t('v2.pickup.viewArrivals') },
            ]}
          />
          <label className="pk__date">
            <span>{t('v2.people.familyLabel')}</span>
            <select className="pk__input" value={family} onChange={(e) => setFamily(e.target.value)}
              aria-label={t('v2.people.familyLabel')}>
              <option value="">{t('v2.people.familyAll')}</option>
              {families.map((f) => <option key={f} value={f}>{t('v2.people.familyOf', { f })}</option>)}
            </select>
          </label>
          <input type="search" className="pk__input pk__search" value={query}
            placeholder={t('v2.pickup.search')} aria-label={t('v2.pickup.search')}
            onChange={(e) => setQuery(e.target.value)} />
        </div>
        {picked && today && picked !== today && <div className="pk__pastday">{t('v2.pickup.pastDay', { d: day })}</div>}

        <LoadError error={rowsError} onRetry={reloadAll} what="v2.pickup.loadWhat" />
        {linkedGone && <div className="linked-missing" role="status">{t('v2.pickup.linkedGone')}</div>}

        <div className="pk__table">
          <div className={`${cols} pk__head`}>
            <span>{t('v2.pickup.colTime')}</span>
            <span>{t('v2.pickup.colChild')}</span>
            <span>{t(view === 'pickup' ? 'v2.pickup.colAdult' : 'v2.pickup.colBroughtBy')}</span>
            <span>{t('v2.pickup.colRelation')}</span>
            <span>{t('v2.pickup.colFamily')}</span>
            <span>{t('v2.pickup.colResult')}</span>
            <span>{t('v2.pickup.colCheck')}</span>
          </div>

          {rowsLoading && rows.length === 0 && (
            <div role="status" aria-label={t('v2.pickup.loading')}>
              {[0, 1, 2, 3, 4, 5, 6].map((n) => <div key={n} className="pk__skel" aria-hidden="true" />)}
            </div>
          )}

          {shown.map((row) => {
            const tone = resultTone(row.result);
            const waiting = needsCheck(row);
            const why = reasonText(t, language, row);
            const unknown = row.reason === 'unknownFace';
            const cls = [
              'pk__row', cols,
              selectedId === row.id ? 'pk__row--on'
                : waiting && row.result === 'notAuthorised' ? 'pk__row--bad'
                  : waiting ? 'pk__row--warn' : '',
            ].filter(Boolean).join(' ');
            return (
              <button
                key={row.id}
                type="button"
                ref={row.id === linked.id ? linked.ref : undefined}
                aria-current={row.id === linked.id ? true : undefined}
                aria-pressed={selectedId === row.id}
                className={cls}
                style={row.id === linked.id ? LINKED_STYLE : undefined}
                onClick={() => setSelectedId(selectedId === row.id ? null : row.id)}
              >
                <span className="pk__time">{formatTime(row.at, language)}</span>
                <span className="pk__who">
                  <Avatar name={row.childName} size={28} />
                  <span className="pk__name">{childName(t, row)}</span>
                </span>
                <span className={`pk__name${unknown ? ' pk__name--amber' : ''}`}>{adultName(t, row)}</span>
                <span className="pk__muted">{relationLabel(t, row.relation) || '—'}</span>
                <span className="pk__muted">
                  {row.family ? t('v2.people.familyOf', { f: row.family }) : '—'}
                </span>
                <span>
                  <span className="pk__chip" style={CHIP[tone]}>{resultHead(t, row)}</span>
                  {why && <div className="pk__why">{why}</div>}
                </span>
                <span className={`pk__status ${waiting ? 'pk__status--warn' : 'pk__status--ok'}`}>
                  {waiting ? t('v2.pickup.statusWaiting') : row.checkedAt ? t('v2.pickup.checked') : ''}
                </span>
              </button>
            );
          })}

          {!rowsLoading && !rowsError && rows.length === 0 && (
            // Never demo rows. No door watched, or nothing happened: said plainly.
            <Empty className="pk__empty">
              <div>{t(notRunning ? (doors.noType ? 'v2.pickup.offNoType' : 'v2.pickup.off') : view === 'pickup' ? 'v2.pickup.empty' : 'v2.pickup.emptyArrivals')}</div>
              {isAdmin && notRunning && (
                <button type="button" className="zn__wall" onClick={() => navigate(pathFor('settings'))}>
                  {t('v2.pickup.offButton')}
                </button>
              )}
            </Empty>
          )}
          {rows.length > 0 && shown.length === 0 && (
            <div className="pk__empty">{t('v2.pickup.noMatch')}</div>
          )}
          {rows.length > 0 && (
            <div className="pk__foot">
              {t('v2.pickup.foot', {
                n: formatCount(shown.length, language), m: formatCount(rows.length, language),
              })}
            </div>
          )}
        </div>

        <div className="pk__parent">{t('v2.pickup.parentMsg')}</div>
      </div>

      {selected && (
        <PickupPanel
          row={selected}
          cameraName={cameraName(selected.cameraId)}
          isAdmin={isAdmin}
          onClose={() => setSelectedId(null)}
          onChanged={reloadAll}
          onOpenPerson={(name) => navigate(`/people?query=${encodeURIComponent(name)}`)}
        />
      )}
    </>
  );
}
