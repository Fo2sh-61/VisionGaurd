/** Attendance as the cameras recorded it.
 *
 *  One page, one day. The day's register comes from the engine in one read and
 *  everything on screen is a view of it: the five tiles are counts of the same
 *  rows the table lists, so they cannot disagree. A past day is shown as it was
 *  recorded, and a day nothing was recorded on says so instead of printing
 *  everybody absent.
 *
 *  Names appear here by face only (green recognised, amber not recognised).
 *  Clothing and tracking numbers never do (rule 1, rule 3). */

import { useEffect, useMemo, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { useAccount } from '@/app/AuthContext';
import { useCapability } from '@/app/CapabilityContext';
import { useLanguage, useT } from '@/app/LanguageContext';
import { useToday } from '@/app/SiteContext';
import { useToast } from '@/app/ToastContext';
import { useAsync } from '@/app/useAsync';
import { DataNotice, Empty, LoadError } from '@/components/ui';
import { Avatar } from '@/components/v2/Avatar';
import { DetailPanel } from '@/components/v2/DetailPanel';
import { LiveStrip } from '@/components/v2/LiveStrip';
import { PageHead } from '@/components/v2/PageHead';
import { StatTile, StatTiles } from '@/components/v2/StatTiles';
import {
  excusePerson, exportAttendance, getGroups, getRegister, getWeek,
} from '@/services/api';
import { formatLongDate, formatShortDate } from '@/services/format';
import type { Camera, Register, RegisterRow, RegisterStatus, Tone, WeekDay } from '@/types';

type Filter = 'all' | RegisterStatus;

const TILES: {
  filter: Filter;
  key: 'everyone' | 'onTime' | 'late' | 'notArrived' | 'excused';
  tone: Tone;
}[] = [
  { filter: 'all', key: 'everyone', tone: 'neutral' },
  { filter: 'on_time', key: 'onTime', tone: 'good' },
  { filter: 'late', key: 'late', tone: 'warn' },
  { filter: 'absent', key: 'notArrived', tone: 'bad' },
  { filter: 'excused', key: 'excused', tone: 'neutral' },
];

const BOX_COLOUR: Record<RegisterStatus, string> = {
  on_time: 'var(--ac)',
  late: 'var(--am)',
  absent: 'var(--rd)',
  excused: 'var(--tx3)',
  unknown: 'var(--line)',
};

const EVERYONE = 'Everyone';
const NO_GROUPS: { name: string }[] = [];

/** The design opens the first row by itself on a wide screen and keeps the
 *  panel closed on a narrow one. */
function useWide(): boolean {
  const query = '(min-width: 1200px)';
  const [wide, setWide] = useState(() => {
    try { return window.matchMedia(query).matches; } catch { return false; }
  });
  useEffect(() => {
    let list: MediaQueryList;
    try { list = window.matchMedia(query); } catch { return undefined; }
    const on = () => setWide(list.matches);
    list.addEventListener('change', on);
    return () => list.removeEventListener('change', on);
  }, []);
  return wide;
}

export function Attendance() {
  const t = useT();
  const { language } = useLanguage();
  const navigate = useNavigate();
  const toast = useToast();
  const capability = useCapability('attendance');
  const isAdmin = useAccount().role === 'admin';
  const today = useToday();
  const wide = useWide();

  // People opens a person here (`?person=<name>&date=`), and Ask arrives with a
  // question already resolved (`?mode=group&subject=Grade 8`, or `?mode=person
  // &subject=Sara Ahmed`). Reading them is what makes the link do something.
  const [params] = useSearchParams();
  const askedMode = params.get('mode');
  const asked = params.get('subject') ?? '';
  const [date, setDate] = useState(params.get('date') ?? '');
  const [group, setGroup] = useState(
    params.get('group') ?? (askedMode === 'group' ? asked : ''));
  const [query, setQuery] = useState(askedMode === 'person' ? asked : '');
  const [filter, setFilter] = useState<Filter>('all');
  const [selectedKey, setSelectedKey] = useState<string | null>(params.get('person'));
  // The first row opens by itself on a wide screen until somebody closes it.
  const [autoOpen, setAutoOpen] = useState(true);
  const [exporting, setExporting] = useState(false);
  const [exportError, setExportError] = useState<string | null>(null);
  const [marking, setMarking] = useState(false);

  // The picker cannot offer a future day; a typed one is pulled back to today.
  const chosen = date && date <= today ? date : today;
  const isPast = chosen < today;
  const groupName = group || EVERYONE;

  const {
    data: groups,
  } = useAsync(() => getGroups(language), [language], [] as { name: string }[]);
  const groupOptions = useMemo(() => {
    const names = (groups ?? NO_GROUPS).map((g) => g.name).filter((n) => n !== EVERYONE);
    if (group && group !== EVERYONE && !names.includes(group)) names.push(group);
    return names;
  }, [groups, group]);

  // Today refreshes by itself, because arrivals keep coming in. A past day is
  // fixed, so it is read once.
  const {
    data: register, error: registerError, loading, reload,
  } = useAsync<Register | null>(
    () => getRegister(chosen, groupName, language),
    [chosen, groupName, language],
    null,
    isPast ? undefined : 20_000,
  );

  // Never show another day's figures under this day's heading.
  const current = register && register.date === chosen ? register : null;
  const recognitionOff = capability?.state === 'unavailable';

  const rows = current?.rows ?? [];
  const visible = useMemo(() => {
    const q = query.trim().toLowerCase();
    return rows.filter((r) =>
      (filter === 'all' || r.status === filter)
      && (!q || r.name.toLowerCase().includes(q) || r.group.toLowerCase().includes(q)));
  }, [rows, filter, query]);

  // A person is named by id (People) or by name (`?person=<name>`).
  const picked: RegisterRow | null = useMemo(() => {
    const key = selectedKey?.trim().toLowerCase();
    return key
      ? rows.find((r) => (r.id && r.id === selectedKey) || r.name.toLowerCase() === key) ?? null
      : null;
  }, [rows, selectedKey]);
  const selected: RegisterRow | null = picked
    ?? (!selectedKey && autoOpen && wide && current && !recognitionOff ? visible[0] ?? null : null);

  const week = useAsync<WeekDay[]>(
    () => (selected ? getWeek(selected.id, chosen, language) : Promise.resolve([])),
    [selected?.id, chosen, language, current?.excused],
    [],
  );

  // A person picked on another day or group may not be on this register.
  useEffect(() => {
    if (selectedKey && current && !picked) setSelectedKey(null);
  }, [selectedKey, current, picked]);

  function close() {
    setSelectedKey(null);
    setAutoOpen(false);
  }

  async function exportSheet() {
    setExporting(true);
    setExportError(null);
    try {
      await exportAttendance({ mode: 'group', group: groupName, date: chosen });
    } catch (error) {
      setExportError(error instanceof Error ? error.message : t('attendance.exportFailed'));
    } finally {
      setExporting(false);
    }
  }

  async function markExcused(row: RegisterRow) {
    setMarking(true);
    try {
      await excusePerson(row.id, chosen);
      toast.show(t('attendance.excusedDone', {
        name: row.name, date: formatShortDate(chosen, language),
      }));
      reload();
    } catch (error) {
      // The engine's plain reason: already arrived, nothing recorded, and so on.
      toast.show(t('attendance.excuseFailed', {
        name: row.name,
        reason: error instanceof Error ? error.message : t('enrol.somethingWentWrong'),
      }), 'bad');
    } finally {
      setMarking(false);
    }
  }

  const doorways: Camera[] = current?.cameras ?? [];
  const tileCount = (filterKey: Filter): number => {
    if (!current) return 0;
    switch (filterKey) {
      case 'all': return current.expected;
      case 'on_time': return current.onTime;
      case 'late': return current.late;
      case 'absent': return current.absent;
      case 'excused': return current.excused;
      default: return 0;
    }
  };

  const nobodyEnrolled = !!current && current.recorded && current.expected === 0 && !isPast;
  const showRegister = !!current && !recognitionOff && current.recorded && !nobodyEnrolled;

  const stripNote = [
    current && current.recognitionElsewhere > 0
      ? t('attendance.doorwayNoteElsewhere', { count: current.recognitionElsewhere })
      : t('v2.attendance.doorwayNote'),
    doorways.some((c) => c.offline) ? t('attendance.offlineNote') : '',
  ].filter(Boolean).join(' ');

  return (
    <div className="v2-att">
      <DataNotice capability={capability} />
      <LoadError error={registerError} onRetry={reload} what="load.attendanceRegister" />
      <PageHead
        title={t('nav.attendance.label')}
        lead={t(isPast ? 'v2.attendance.leadPast' : 'v2.attendance.lead')}
        actions={(
          <>
            <button type="button" className="v2-att__btn" onClick={() => navigate('/people/enrol')}>
              {t('attendance.enrolFace')}
            </button>
            <button
              type="button"
              className="v2-att__btn v2-att__btn--fill"
              disabled={exporting || !current || recognitionOff}
              onClick={() => void exportSheet()}
              title={t('attendance.downloadCsv', { date: chosen })}
            >
              {t(exporting ? 'attendance.preparing' : 'attendance.exportCsv')}
            </button>
          </>
        )}
      />
      {exportError && <div role="alert" className="v2-att__err">{exportError}</div>}

      {/* The doorway strip. Only the cameras attendance is read from, offline
          ones kept in place and marked, never dropped. */}
      {doorways.length === 0 ? (
        <div className="v2-att__notice">
          {recognitionOff || !current ? t('attendance.recognitionNotRunning') : t('attendance.noDoorway')}
        </div>
      ) : (
        <LiveStrip cameras={doorways} filter="attendance" note={stripNote} />
      )}

      {showRegister && (
        <StatTiles columns={5}>
          {TILES.map(({ filter: f, key, tone }) => (
            <StatTile
              key={f}
              label={t(`attendance.tile.${key}`)}
              value={tileCount(f)}
              tone={tone}
              active={filter === f}
              muted={f === 'excused'}
              onClick={() => setFilter(f)}
            />
          ))}
        </StatTiles>
      )}

      <div className="v2-att__filters">
        <label className="v2-att__field">
          {t('attendance.date')}
          <input
            className="v2-att__input"
            type="date"
            value={chosen}
            max={today}
            onChange={(e) => { setDate(e.target.value); setSelectedKey(null); }}
          />
        </label>
        <label className="v2-att__field">
          {t('attendance.group')}
          <select
            className="v2-att__input v2-att__input--select"
            value={group}
            onChange={(e) => { setGroup(e.target.value); setSelectedKey(null); }}
          >
            <option value="">{t('v2.attendance.allGroups')}</option>
            {groupOptions.map((g) => <option key={g} value={g}>{g}</option>)}
          </select>
        </label>
        <label className="v2-att__search">
          <svg aria-hidden="true" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="var(--tx3)" strokeWidth="2">
            <circle cx="11" cy="11" r="7" />
            <path d="m20 20-3.5-3.5" />
          </svg>
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder={t('v2.attendance.search')}
            aria-label={t('v2.attendance.search')}
          />
        </label>
      </div>

      {isPast && (
        <div role="status" className="v2-att__past">
          {t('v2.attendance.pastDay', { date: formatLongDate(chosen, language) })}
        </div>
      )}

      {!current && loading && <div className="v2-att__notice">{t('attendance.loadingRegister')}</div>}

      {current && recognitionOff && (
        <div className="v2-att__notice">{t('attendance.recognitionNotRunning')}</div>
      )}

      {current && !recognitionOff && !current.recorded && (
        <div className="v2-att__notice">
          {t('attendance.nothingRecorded', { date: formatLongDate(chosen, language) })}
        </div>
      )}

      {current && !recognitionOff && current.recorded && nobodyEnrolled && (
        <div className="v2-att__notice">
          {t('attendance.nobodyEnrolled')}{' '}
          <button type="button" className="linkbtn" onClick={() => navigate('/people/enrol')}>
            {t('attendance.enrolFirst')}
          </button>
        </div>
      )}

      {showRegister && (
        <div className="v2-att__table">
          <div className="v2-att__row v2-att__row--head">
            <span>{t('attendance.col.name')}</span>
            <span>{t('attendance.col.group')}</span>
            <span>{t('attendance.col.arrived')}</span>
            <span>{t('attendance.col.camera')}</span>
            <span>{t('attendance.col.status')}</span>
          </div>
          {visible.map((r) => (
            <button
              key={r.id || r.name}
              type="button"
              className="v2-att__row"
              aria-pressed={selected?.id === r.id}
              onClick={() => { setSelectedKey(r.id || r.name); setAutoOpen(true); }}
            >
              <span className="v2-att__who">
                <Avatar name={r.name} size={28} />
                <span className="v2-att__name">{r.name}</span>
              </span>
              <span className="v2-att__grp">{r.group}</span>
              <span className="v2-att__time">{r.arrived}</span>
              <span className="v2-att__cam">{r.camera}</span>
              <span>
                <span className={`v2-att__pill v2-att__pill--${r.tone}`}>
                  {t(`v2.attendance.status.${r.status}`)}
                </span>
              </span>
            </button>
          ))}
          {visible.length === 0 && <Empty className="v2-att__empty">{t('attendance.noOneMatches')}</Empty>}
          <div className="v2-att__foot">
            {t('v2.attendance.showing', { shown: visible.length, total: tileCount(filter) })}
          </div>
        </div>
      )}

      {showRegister && selected && (
        <DetailPanel
          label={selected.name}
          onClose={close}
          head={(
            <div className="v2-att__who v2-att__who--head">
              <Avatar name={selected.name} size={52} />
              <div>
                <div className="v2-att__headname">{selected.name}</div>
                <div className="v2-att__headsub">{selected.group}</div>
              </div>
            </div>
          )}
        >
          <span className={`v2-att__pill v2-att__pill--lg v2-att__pill--${selected.tone}`}>
            {t(`v2.attendance.status.${selected.status}`)}
          </span>
          {/* No arrival picture is kept, so this says where and when, in the
              picture frame's place, and nothing is drawn that was not seen. */}
          <div className="v2-att__snap">
            {selected.arrived
              ? t('v2.attendance.seenAt', { camera: selected.camera, time: selected.arrived })
              : t(isPast ? 'v2.attendance.notSeenThatDay' : 'v2.attendance.notSeenToday')}
          </div>
          <div className="v2-att__facts">
            <div className="v2-att__fact">
              <span>{t('attendance.firstSeen')}</span>
              <span>
                {selected.arrived
                  ? (selected.camera
                    ? t('v2.attendance.seenAt', { camera: selected.camera, time: selected.arrived })
                    : selected.arrived)
                  : '—'}
              </span>
            </div>
            <div className="v2-att__fact">
              <span>{t('attendance.lastSeen')}</span>
              <span>{selected.lastSeen || '—'}</span>
            </div>
          </div>

          <div>
            <div className="v2-att__h">{t('v2.attendance.last7')}</div>
            <LoadError error={week.error} onRetry={week.reload} what="load.attendanceWeek" />
            {week.loading && <div className="v2-att__small">{t('attendance.weekLoading')}</div>}
            {!week.loading && !week.error && week.data.length === 0 && (
              <div className="v2-att__small">{t('attendance.weekEmpty')}</div>
            )}
            {week.data.length > 0 && (
              <div className="v2-att__hist">
                {[...week.data].reverse().map((d) => {
                  const isToday = d.date === today;
                  const label = isToday
                    ? t('v2.attendance.today')
                    : new Date(`${d.date}T12:00:00`).toLocaleDateString(
                      language === 'ar' ? 'ar-EG' : 'en-GB', { weekday: 'short' });
                  return (
                    <div key={d.date} className="v2-att__day">
                      <div
                        className="v2-att__box"
                        title={`${formatShortDate(d.date, language)} · ${t(`v2.attendance.status.${d.status}`)}`}
                        style={{ background: BOX_COLOUR[d.status] }}
                      />
                      <span>{label}</span>
                    </div>
                  );
                })}
              </div>
            )}
          </div>

          <div>
            <div className="v2-att__actions">
              {/* Disabled on purpose, and the line under says why: nothing can
                  send a message to a manager yet. Never clickable. */}
              <button type="button" className="v2-att__wide v2-att__wide--fill" disabled>
                {t('v2.attendance.notify')}
              </button>
              <button
                type="button"
                className="v2-att__wide"
                disabled={marking || !isAdmin || selected.status !== 'absent'}
                title={!isAdmin
                  ? t('v2.attendance.excuseAdminOnly')
                  : selected.status !== 'absent' ? t('v2.attendance.excuseOnlyAbsent') : undefined}
                onClick={() => void markExcused(selected)}
              >
                {t(marking ? 'attendance.markingExcused' : 'v2.attendance.markExcused')}
              </button>
            </div>
            <div className="v2-att__small" style={{ marginTop: 8 }}>
              {t('attendance.notifyManagerWhy')}
            </div>
          </div>
        </DetailPanel>
      )}
    </div>
  );
}
