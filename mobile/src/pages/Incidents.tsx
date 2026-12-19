import { useEffect, useMemo, useRef, useState } from 'react';
import { useLocation, useNavigate, useSearchParams } from 'react-router-dom';
import { IncidentPanel } from '@/components/incidents/IncidentPanel';
import { KindIcon } from '@/components/incidents/KindIcon';
import { DataNotice, Empty, LoadError } from '@/components/ui';
import { FilterSheet } from '@/components/v2/FilterSheet';
import '@/styles/nursery/incidents.css';
import { FilterChips } from '@/components/v2/FilterChips';
import { PageHead } from '@/components/v2/PageHead';
import { Segmented } from '@/components/v2/Segmented';
import { StatTile, StatTiles } from '@/components/v2/StatTiles';
import { exportIncidents, getIncident, getIncidents } from '@/services/api';
import { formatCount, formatList } from '@/services/format';
import type { Incident, IncidentKind, IncidentList } from '@/services/wire';
import { useAccount } from '@/app/AuthContext';
import { useAsync } from '@/app/useAsync';
import { useCapability } from '@/app/CapabilityContext';
import { useLanguage, useT } from '@/app/LanguageContext';
import { useLinkedItem, LINKED_STYLE } from '@/app/useLinkedItem';
import { useSite } from '@/app/SiteContext';
import { CHIP } from '@/app/zonesView';
import { NoCamerasYet, useNoCameras } from '@/components/NoCamerasYet';
import {
  CHIP_KINDS, averageText, countKind, countOpen, coverText, filterIncidents, kindLabel,
  periodRange, placeLabel, placeOptions, slowestFirst, statusText, statusTone, whenText,
  type Period,
} from '@/app/incidentsView';

/** The list changes whenever an alert is raised, acknowledged or ends. */
const REFRESH_MS = 10_000;

const NO_ITEMS: Incident[] = [];

/** Incidents: everything that needed attention, with what was done.
 *
 *  The engine works every row out (kind, times, status, who acknowledged and
 *  how fast, the clip when one was saved); this page words them. Nothing here
 *  is a sample: an empty period says so, a failed load says so, and the
 *  average response is a real mean or "No data yet". A Teacher sees today only
 *  and the request itself carries no date (the engine decides today); notes and
 *  the CSV are the Manager's. */
export function Incidents() {
  const { language } = useLanguage();
  const t = useT();
  const capability = useCapability('incidents');
  const navigate = useNavigate();
  const isAdmin = useAccount().role === 'admin';   // a hint; the server decides
  const linked = useLinkedItem('incident');
  const today = useSite().site?.today ?? '';

  // Insights links here with what its card showed: `?period=&kind=&room=&sort=`.
  // Read once, on arrival; a value this page does not know is ignored.
  const [params, setParams] = useSearchParams();
  const visit = useLocation().key;
  const askedPeriod = params.get('period');
  const askedKind = params.get('kind');
  const askedRoom = params.get('room');

  const [period, setPeriod] = useState<Period>(
    () => (isAdmin && (askedPeriod === 'week' || askedPeriod === 'month') ? askedPeriod : 'today'));
  const [kind, setKind] = useState<IncidentKind | 'all'>(
    () => (CHIP_KINDS.find((k) => k === askedKind) ?? 'all'));
  // The exact dates the Insights figure covered (`?from=&to=`), kept until the
  // person picks a period themselves.
  const [linkedRange, setLinkedRange] = useState<{ from: string; to: string } | null>(() => {
    const from = params.get('from');
    const to = params.get('to');
    const ok = (d: string | null): d is string => d !== null && /^\d{4}-\d{2}-\d{2}$/.test(d);
    return isAdmin && ok(from) && ok(to) && from <= to ? { from, to } : null;
  });
  // The same link arriving while this page is already open (Ctrl K, a day
  // result) moves the range; a link with no dates leaves it alone.
  const linkFrom = params.get('from');
  const linkTo = params.get('to');
  useEffect(() => {
    const ok = (d: string | null): d is string => d !== null && /^\d{4}-\d{2}-\d{2}$/.test(d);
    if (isAdmin && ok(linkFrom) && ok(linkTo) && linkFrom <= linkTo) {
      setLinkedRange((now) => (now && now.from === linkFrom && now.to === linkTo ? now : { from: linkFrom, to: linkTo }));
    }
  }, [isAdmin, linkFrom, linkTo]);
  const [openOnly, setOpenOnly] = useState(false);
  const [slowest, setSlowest] = useState(() => params.get('sort') === 'slowest');
  const [place, setPlace] = useState(() => (askedRoom ? `room:${askedRoom}` : ''));
  const [query, setQuery] = useState('');
  const [selectedId, setSelectedId] = useState<string | null>(null);
  // An incident a link named that is not in this period's list.
  const [extra, setExtra] = useState<Incident | null>(null);
  const [exporting, setExporting] = useState(false);
  const [exportError, setExportError] = useState<string | null>(null);

  // A Teacher always asks for today, and sends no date at all.
  const effective: Period = isAdmin ? period : 'today';
  const range = linkedRange ?? periodRange(effective, today);

  const { data: list, error, loading, reload } = useAsync<IncidentList | null>(
    () => (range === null ? Promise.resolve(null) : getIncidents(range ?? {})),
    [effective, range?.from, range?.to], null, REFRESH_MS);
  const rows = list?.items ?? NO_ITEMS;
  const down = error !== null;

  // An alert lands here on one incident: `?incident=` is the id the engine named.
  // `opened` is only claimed once, and the fetch is never cancelled by a
  // refresh or a re-render: its answer is dropped only when the link changed.
  // Claimed once per visit (the router's location key) so picking the same
  // incident again from Ctrl K opens it again after the panel was closed.
  const opened = useRef<string | null>(null);
  const wanted = useRef<string | null>(null);
  // Set while the address is being rewritten without `clip`: that rewrite is
  // not a new visit.
  const stripping = useRef<string | null>(null);
  const [gone, setGone] = useState<string | null>(null);
  // The incident whose clip a link asked to play; `clip=1` is consumed here.
  const [clipFor, setClipFor] = useState<string | null>(null);
  const wantsClip = params.get('clip') === '1';
  wanted.current = linked.id ?? null;
  useEffect(() => {
    const id = linked.id;
    if (!id) return;
    const claim = `${visit}|${id}`;
    if (opened.current === claim) return;
    if (stripping.current === id && !wantsClip) { stripping.current = null; opened.current = claim; return; }
    if (loading || list === null) return;
    opened.current = claim;
    setGone(null);
    if (wantsClip) {
      setClipFor(id);
      const next = new URLSearchParams(params);
      next.delete('clip');
      stripping.current = id;
      setParams(next, { replace: true });
    } else setClipFor(null);
    if (rows.some((r) => r.id === id)) { setSelectedId(id); return; }
    getIncident(id)
      .then((one) => { if (wanted.current === id) { setExtra(one); setSelectedId(one.id); } })
      .catch(() => { if (wanted.current === id) setGone(id); });
  }, [linked.id, visit, list, loading, rows, wantsClip, params, setParams]);

  const places = useMemo(() => placeOptions(rows, t), [rows, t]);
  // A chosen place that this list does not have would filter with no visible cause.
  // Only once a list has arrived: a place named by a link is kept while loading.
  useEffect(() => {
    if (list !== null && place && !places.some((p) => p.key === place)) setPlace('');
  }, [places, place, list]);
  const filtered = filterIncidents(t, rows, { kind, openOnly, place, query });
  const shown = slowest ? slowestFirst(filtered) : filtered;
  // A filter that hides a listed row closes its panel; a linked incident that
  // is not in the list at all (`extra`) stays until closed.
  const selected = shown.find((r) => r.id === selectedId)
    ?? (extra && extra.id === selectedId ? extra : null);

  // Without an answer a tile says so with a dash: never a 0 that reads as
  // "nothing happened".
  const known = list !== null && !down;
  const dash = (n: number) => (known ? formatCount(n, language) : '—');
  // A kind whose source is not running has no count: a dash, not a 0.
  const offKinds = list?.tiles.unavailable ?? [];
  const kindDash = (k: IncidentKind) => (offKinds.includes(k) ? '—' : dash(countKind(rows, k)));
  const cover = coverText(t, language, list);
  const answered = list?.tiles.answered ?? 0;

  // Sources that are not running, so their incidents cannot be listed. The
  // unknown-adult slot is always off until the owner's model exists and has no
  // chip or tile, so it is not announced here.
  const off = (list?.tiles.unavailable ?? []).filter((k) => k !== 'unknownAdult');

  const noCameras = useNoCameras();
  const pick = (next: IncidentKind) => { setKind(kind === next ? 'all' : next); setSelectedId(null); };

  async function exportCsv() {
    if (!list) return;
    setExporting(true);
    setExportError(null);
    try {
      await exportIncidents(list.fromDate, list.toDate);
    } catch (e) {
      setExportError(t('v2.incidents.exportFailed', {
        reason: e instanceof Error ? e.message : t('v2.rooms.engineRefused'),
      }));
    } finally {
      setExporting(false);
    }
  }

  function changed(updated: Incident) {
    if (extra && extra.id === updated.id) setExtra(updated);
    reload();
  }

  return (
    <>
      <div className="inc">
        <DataNotice capability={capability} />
        <PageHead
          title={t('v2.nursery.incidents.title')}
          lead={(
            <>
              {t('v2.nursery.incidents.lead')}
              {cover && <span className="inc__cover"> · {cover}</span>}
            </>
          )}
          actions={isAdmin ? (
            <>
              <Segmented<Period>
                label={t('v2.incidents.periodLabel')}
                value={period}
                onChange={(next) => { setLinkedRange(null); setPeriod(next); setPlace(''); setSelectedId(null); }}
                options={[
                  { value: 'today', label: t('v2.incidents.periodToday') },
                  { value: 'week', label: t('v2.incidents.periodWeek') },
                  { value: 'month', label: t('v2.incidents.periodMonth') },
                ]}
              />
              <button type="button" className="zn__draw" disabled={exporting || down || !list}
                onClick={() => void exportCsv()}>
                {t(exporting ? 'v2.incidents.exporting' : 'v2.incidents.exportCsv')}
              </button>
            </>
          ) : (
            <span className="zn__readonly">{t('v2.incidents.teacherToday')}</span>
          )}
        />

        {exportError && <div className="inc__error" role="alert">{exportError}</div>}

        <StatTiles>
          <StatTile label={t('v2.incidents.tileOpen')} value={dash(countOpen(rows))} tone="bad"
            active={openOnly} onClick={() => { setOpenOnly(!openOnly); setSelectedId(null); }} />
          <StatTile label={t('v2.incidents.tileAlone')} value={kindDash('alone')} tone="bad"
            active={kind === 'alone'} onClick={() => pick('alone')} />
          <StatTile label={t('v2.incidents.tileDanger')} value={kindDash('danger')} tone="bad"
            active={kind === 'danger'} onClick={() => pick('danger')} />
          <StatTile label={t('v2.incidents.tileAverage')}
            value={known ? averageText(t, language, list.tiles) : '—'}
            note={known && answered > 0
              ? t('v2.incidents.averageNote', { n: formatCount(answered, language) })
              : undefined}
            active={slowest} onClick={() => setSlowest(!slowest)} />
        </StatTiles>

        <FilterSheet active={(kind !== 'all' ? 1 : 0) + (place ? 1 : 0) + (query.trim() ? 1 : 0)}>
          <FilterChips<IncidentKind | 'all'>
            label={t('v2.incidents.kindsLabel')}
            value={kind}
            onChange={(next) => { setKind(next); setSelectedId(null); }}
            options={[
              { value: 'all', label: t('v2.incidents.chipAll') },
              ...CHIP_KINDS.map((k) => ({ value: k, label: kindLabel(t, k) })),
            ]}
          />
          <div className="inc__tools">
            <select className="inc__input" value={place} onChange={(e) => setPlace(e.target.value)}
              aria-label={t('v2.incidents.placeLabel')}>
              <option value="">{t('v2.incidents.placeAll')}</option>
              {places.map((p) => <option key={p.key} value={p.key}>{p.name}</option>)}
            </select>
            <input type="search" className="inc__input inc__search" value={query}
              placeholder={t('v2.incidents.search')} aria-label={t('v2.incidents.search')}
              onChange={(e) => setQuery(e.target.value)} />
          </div>
        </FilterSheet>

        {slowest && <div className="inc__banner" role="status">{t('v2.incidents.sortSlowest')}</div>}
        {off.length > 0 && (
          <div className="inc__unavailable" role="status">
            {t('v2.incidents.unavailable', { kinds: formatList(off.map((k) => kindLabel(t, k)), language) })}
          </div>
        )}

        <LoadError error={error} onRetry={reload} what="v2.incidents.loadWhat" />
        {range === null && (
          <div className="linked-missing" role="status">{t('v2.incidents.dateUnknown')}</div>
        )}
        {gone && gone === linked.id && (
          <div className="linked-missing" role="status">{t('v2.incidents.linkedGone')}</div>
        )}

        <div className="inc__table">
          {loading && list === null && (
            <div role="status" aria-label={t('v2.incidents.loading')}>
              {[0, 1, 2, 3, 4].map((n) => <div key={n} className="inc__skel" aria-hidden="true" />)}
            </div>
          )}

          {shown.map((row) => (
              <button
                key={row.id}
                type="button"
                ref={row.id === linked.id ? linked.ref : undefined}
                aria-current={row.id === linked.id ? true : undefined}
                aria-pressed={selectedId === row.id}
                className={`inc__row${selectedId === row.id ? ' inc__row--on' : ''}`}
                style={row.id === linked.id ? LINKED_STYLE : undefined}
                onClick={() => setSelectedId(selectedId === row.id ? null : row.id)}
              >
                <KindIcon kind={row.kind} />
                <span className="inc__title">
                  <span className="inc__name">{`${kindLabel(t, row.kind)} · ${placeLabel(t, row)}`}</span>
                  <span className="inc__sub">{kindLabel(t, row.kind)}</span>
                </span>
                <span className="inc__when">{whenText(t, language, row)}</span>
                {row.clip ? (
                  <span className="inc__thumb" dir="ltr" aria-hidden="true">
                    {row.clip.thumbnailUrl
                      ? <img src={row.clip.thumbnailUrl} alt="" loading="lazy" />
                      : (
                        <svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor">
                          <path d="M8 5v14l11-7z" />
                        </svg>
                      )}
                  </span>
                ) : <span aria-hidden="true" />}
                <span>
                  <span className="inc__chip" style={CHIP[statusTone(row.status)]}>
                    {statusText(t, language, row)}
                  </span>
                </span>
                {row.note ? (
                  <span className="inc__note" title={t('v2.incidents.noteIcon')} role="img"
                    aria-label={t('v2.incidents.noteIcon')}>
                    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor"
                      strokeWidth="1.8" strokeLinejoin="round"><path d="M4 4h16v12H8l-4 4z" /></svg>
                  </span>
                ) : <span aria-hidden="true" />}
              </button>
          ))}

          {!loading && !error && list !== null && rows.length === 0 && (
            // Nothing happened, said plainly - but with no camera at all,
            // "nothing needed attention" would be untrue: nothing is watching.
            noCameras ? <NoCamerasYet /> : (
            <div className="inc__empty"><Empty>
              {t(effective === 'today' ? 'v2.incidents.emptyToday' : 'v2.incidents.empty')}
            </Empty></div>
            )
          )}
          {rows.length > 0 && shown.length === 0 && (
            <div className="inc__empty">{t('v2.incidents.noMatch')}</div>
          )}
          {rows.length > 0 && (
            <div className="inc__foot">
              {t('v2.incidents.foot', {
                n: formatCount(shown.length, language),
                m: formatCount(rows.length, language),
                period: cover,
              })}
            </div>
          )}
        </div>
      </div>

      {selected && (
        <IncidentPanel
          incident={selected}
          isAdmin={isAdmin}
          onClose={() => { setSelectedId(null); setClipFor(null); }}
          onChanged={changed}
          onOpenPickup={(id) => navigate(`/pickup?pickup=${encodeURIComponent(id)}`)}
          openClip={clipFor === selected.id}
        />
      )}
    </>
  );
}
