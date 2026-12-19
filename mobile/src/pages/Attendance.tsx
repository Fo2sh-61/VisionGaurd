import '@/styles/nursery/staffatt.css';
import { useEffect, useMemo, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { useAccount } from '@/app/AuthContext';
import { useCapability } from '@/app/CapabilityContext';
import { useLanguage, useT } from '@/app/LanguageContext';
import { useToday } from '@/app/SiteContext';
import { useToast } from '@/app/ToastContext';
import { useAsync } from '@/app/useAsync';
import {
  BOX_COLOUR, EVERYONE, TILES, chosenDate, doorwayNote, filterRows, findPerson,
  weekdayLabel, type Filter,
} from '@/app/attendanceView';
import { Icon } from '@/components/Icon';
import { Timesheet, timesheetCsv, type Period } from '@/components/Timesheet';
import { DataNotice, Empty, LoadError } from '@/components/ui';
import { Avatar } from '@/components/v2/Avatar';
import { DetailPanel } from '@/components/v2/DetailPanel';
import { FilterSheet } from '@/components/v2/FilterSheet';
import { LiveStrip } from '@/components/v2/LiveStrip';
import { PageHead } from '@/components/v2/PageHead';
import { Segmented } from '@/components/v2/Segmented';
import { StatTile, StatTiles } from '@/components/v2/StatTiles';
import {
  excusePerson, exportAttendance, getRegister, getTimesheet, getWeek,
} from '@/services/api';
import { formatLongDate, formatShortDate } from '@/services/format';
import type { Camera, Register, RegisterRow, Timesheet as TimesheetData, WeekDay } from '@/types';

/** Staff attendance as the cameras recorded it, on a phone (spec 039; the
 *  console's nursery page, same data and same words).
 *
 *  Staff only: the register is asked for `type=Staff` and every count on the
 *  page is made from the rows kept, never from the engine's totals. Today and
 *  past days show the register; Last week and Last month show the timesheet,
 *  whose hours are first to last seen, never hours worked.
 *
 *  One page, one day. The day's register comes from the engine in one read and
 *  everything on screen is a view of it: the five tiles are counts of the same
 *  rows the list shows, so they cannot disagree. A past day is shown as it was
 *  recorded, and a day nothing was recorded on says so instead of printing
 *  everybody absent. Period, day, team and search are in the bottom sheet; a
 *  person opens as a screen of their own.
 *
 *  Names appear here by face only (green recognised, amber not recognised).
 *  Clothing and tracking numbers never do (rule 1, rule 3). */

/** The calendar days of the period a timesheet covers: the week before this
 *  one (Sunday to Saturday) or the month before this one. */
function periodRange(period: Exclude<Period, 'today'>, today: string): { from: string; to: string } {
  const day = (iso: string, plus: number) => {
    const d = new Date(`${iso}T00:00:00Z`);
    d.setUTCDate(d.getUTCDate() + plus);
    return d.toISOString().slice(0, 10);
  };
  if (period === 'week') {
    const dow = new Date(`${today}T00:00:00Z`).getUTCDay(); // 0 = Sunday
    const thisSunday = day(today, -dow);
    return { from: day(thisSunday, -7), to: day(thisSunday, -1) };
  }
  const first = `${today.slice(0, 8)}01`;
  const lastOfPrevious = day(first, -1);
  return { from: `${lastOfPrevious.slice(0, 8)}01`, to: lastOfPrevious };
}

/** A calendar day moved by whole days (the day stepper). */
function shiftDay(iso: string, plus: number): string {
  const d = new Date(`${iso}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() + plus);
  return d.toISOString().slice(0, 10);
}

/** Counts made from the rows on screen, so the tiles and the list agree. */
function countRows(rows: RegisterRow[], filter: Filter): number {
  return filter === 'all' ? rows.length : rows.filter((r) => r.status === filter).length;
}

const TILE_KEY = {
  everyone: 'v2.attendance.staff.tile.everyone',
  onTime: 'v2.attendance.staff.tile.onTime',
  late: 'v2.attendance.staff.tile.late',
  notArrived: 'v2.attendance.staff.tile.notIn',
  excused: 'v2.attendance.staff.tile.excused',
} as const;

export function Attendance() {
  const t = useT();
  const { language } = useLanguage();
  const navigate = useNavigate();
  const toast = useToast();
  const capability = useCapability('attendance');
  const isAdmin = useAccount().role === 'admin';
  const today = useToday();

  // People opens a person here (`?person=<name>&date=`); `?group=` is the team.
  const [params] = useSearchParams();
  const askedMode = params.get('mode');
  const asked = params.get('subject') ?? '';
  const [period, setPeriod] = useState<Period>('today');
  const [date, setDate] = useState(params.get('date') ?? '');
  const [team, setTeam] = useState(
    params.get('group') ?? (askedMode === 'group' && asked !== EVERYONE ? asked : ''));
  const [query, setQuery] = useState(askedMode === 'person' ? asked : '');
  const [filter, setFilter] = useState<Filter>('all');
  const [selectedKey, setSelectedKey] = useState<string | null>(params.get('person'));
  // A person asked for while this page is already showing: follow the address.
  const askedPerson = params.get('person');
  useEffect(() => { if (askedPerson) setSelectedKey(askedPerson); }, [askedPerson]);
  const [exporting, setExporting] = useState(false);
  const [exportError, setExportError] = useState<string | null>(null);
  const [marking, setMarking] = useState(false);
  const [excusing, setExcusing] = useState(false);
  const [reason, setReason] = useState('');

  // The stepper cannot offer a future day; a typed one is pulled back to today.
  const chosen = chosenDate(date, today);
  const isPast = chosen < today;
  const isToday = period === 'today';

  // Today refreshes by itself, because arrivals keep coming in. A past day is
  // fixed, so it is read once. Staff only; the team is chosen on this page.
  const {
    data: register, error: registerError, loading, reload,
  } = useAsync<Register | null>(
    () => (isToday ? getRegister(chosen, EVERYONE, language, 'Staff') : Promise.resolve(null)),
    [chosen, language, isToday],
    null,
    isToday && !isPast ? 20_000 : undefined,
  );

  const range = periodRange(period === 'month' ? 'month' : 'week', today);
  const sheetState = useAsync<TimesheetData | null>(
    () => (isToday ? Promise.resolve(null) : getTimesheet(range.from, range.to, language, { type: 'Staff' })),
    [isToday, range.from, range.to, language],
    null,
  );

  // Never show another day's figures under this day's heading.
  const current = register && register.date === chosen ? register : null;
  const recognitionOff = capability?.state === 'unavailable';

  // Staff rows only, whatever the engine sent; the counts come from these.
  const staffRows = useMemo(
    () => (current?.rows ?? []).filter((r) => !r.type || r.type === 'Staff'),
    [current]);
  const teams = useMemo(() => {
    const names = [...new Set(staffRows.map((r) => r.group).filter(Boolean))].sort();
    if (team && !names.includes(team)) names.push(team);
    return names;
  }, [staffRows, team]);
  const rows = useMemo(
    () => (team ? staffRows.filter((r) => r.group === team) : staffRows),
    [staffRows, team]);
  const visible = useMemo(() => filterRows(rows, filter, query), [rows, filter, query]);
  const arrivals = staffRows.filter((r) => r.arrived).length;

  // A person is named by id (People) or by name (`?person=<name>`).
  const selected: RegisterRow | null = useMemo(() => findPerson(rows, selectedKey), [rows, selectedKey]);

  const week = useAsync<WeekDay[]>(
    () => (selected ? getWeek(selected.id, chosen, language) : Promise.resolve([])),
    [selected?.id, chosen, language, current?.excused],
    [],
  );

  // A person picked on another day or team may not be on this register.
  useEffect(() => {
    if (selectedKey && current && !selected) setSelectedKey(null);
  }, [selectedKey, current, selected]);

  useEffect(() => { setExcusing(false); setReason(''); }, [selected?.id, chosen]);

  function close() {
    setSelectedKey(null);
  }

  async function download() {
    setExporting(true);
    setExportError(null);
    try {
      if (isToday) {
        await exportAttendance({
          mode: 'group', group: team || EVERYONE, date: chosen, type: 'Staff',
        });
        toast.show(t('v2.attendance.staff.downloaded'));
      } else if (sheetState.data) {
        const data = {
          ...sheetState.data,
          people: sheetState.data.people.filter((p) => !team || p.group === team),
        };
        const url = URL.createObjectURL(new Blob([timesheetCsv(data)], { type: 'text/csv;charset=utf-8' }));
        const a = document.createElement('a');
        a.href = url;
        a.download = `timesheet-${range.from}-${range.to}.csv`;
        a.click();
        URL.revokeObjectURL(url);
        toast.show(t('v2.attendance.staff.timesheetDownloaded'));
      }
    } catch (error) {
      setExportError(error instanceof Error ? error.message : t('attendance.exportFailed'));
    } finally {
      setExporting(false);
    }
  }

  async function markExcused(row: RegisterRow, why?: string) {
    setMarking(true);
    try {
      await excusePerson(row.id, chosen, why);
      toast.show(t('v2.attendance.staff.markedExcused', { name: row.name }));
      setExcusing(false);
      setReason('');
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
  // Made from the staff rows, so a nursery with no staff on file says so.
  const nobodyEnrolled = !!current && current.recorded && staffRows.length === 0 && !isPast;
  const showRegister = !!current && !recognitionOff && current.recorded && !nobodyEnrolled;

  const stripNote = [
    t('v2.attendance.staff.arrivals', { count: arrivals }),
    t('v2.attendance.staff.arrivalNote'),
    doorwayNote(t, current, doorways),
  ].join(' ');

  const needsLook = !isPast && showRegister
    ? rows.filter((r) => r.status === 'absent' || r.status === 'late')
    : [];

  const sheetTeams = isToday ? teams : [...new Set([
    ...(sheetState.data?.people.map((p) => p.group).filter(Boolean) ?? []), ...(team ? [team] : []),
  ])].sort();
  const filtersOn = (period !== 'today' ? 1 : 0) + (isPast ? 1 : 0) + (team ? 1 : 0) + (query.trim() ? 1 : 0);
  const canNext = !!today && chosen < today;

  const open = (r: RegisterRow) => setSelectedKey(r.id || r.name);

  return (
    <div className="v2-att">
      <DataNotice capability={capability} />
      <LoadError error={registerError} onRetry={reload} what="load.attendanceRegister" />
      <LoadError error={sheetState.error} onRetry={sheetState.reload} what="load.attendanceRegister" />
      <PageHead
        title={t('nav.attendance.label')}
        lead={t(isToday && !isPast ? 'v2.attendance.staff.lead' : 'v2.attendance.staff.leadPast')}
        actions={(
          <button
            type="button"
            className="v2-att__btn v2-att__btn--fill"
            disabled={exporting || recognitionOff || (isToday ? !current : !sheetState.data)}
            onClick={() => void download()}
            title={isToday ? t('attendance.downloadCsv', { date: chosen }) : undefined}
          >
            {t(exporting ? 'attendance.preparing' : 'v2.attendance.staff.download')}
          </button>
        )}
      />
      {exportError && <div role="alert" className="v2-att__err">{exportError}</div>}

      <FilterSheet
        active={filtersOn}
        summary={isToday && showRegister
          ? t('v2.attendance.staff.showing', { shown: visible.length, total: staffRows.length })
          : undefined}
      >
        <Segmented<Period>
          label={t('v2.attendance.staff.period')}
          value={period}
          onChange={(p) => { setPeriod(p); setSelectedKey(null); }}
          options={[
            { value: 'today', label: t('v2.attendance.staff.today') },
            { value: 'week', label: t('v2.attendance.staff.lastWeek') },
            { value: 'month', label: t('v2.attendance.staff.lastMonth') },
          ]}
        />
        {isToday && (
          <div className="v2-att__field">
            {t('attendance.date')}
            <div className="v2-att__stepper">
              <button
                type="button"
                className="v2-att__step"
                aria-label={t('v2.report.prevDay')}
                disabled={!today}
                onClick={() => { setDate(shiftDay(chosen, -1)); setSelectedKey(null); }}
              >
                <Icon name="back" size={18} strokeWidth={2} mirror />
              </button>
              <span className="v2-att__day-label">{formatLongDate(chosen, language)}</span>
              <button
                type="button"
                className="v2-att__step"
                aria-label={t('v2.report.nextDay')}
                disabled={!canNext}
                onClick={() => {
                  const next = shiftDay(chosen, 1);
                  setDate(next >= today ? '' : next);
                  setSelectedKey(null);
                }}
              >
                <Icon name="chevron" size={18} strokeWidth={2} mirror />
              </button>
            </div>
            {isPast && (
              <button type="button" className="linkbtn v2-att__link" onClick={() => setDate('')}>
                {t('v2.attendance.staff.backToToday')}
              </button>
            )}
          </div>
        )}
        <label className="v2-att__field">
          {t('v2.attendance.staff.team')}
          <select
            className="v2-att__input v2-att__input--select"
            value={team}
            aria-label={t('v2.attendance.staff.team')}
            onChange={(e) => { setTeam(e.target.value); setSelectedKey(null); }}
          >
            <option value="">{t('v2.attendance.staff.allTeams')}</option>
            {sheetTeams.map((g) => <option key={g} value={g}>{g}</option>)}
          </select>
        </label>
        <label className="v2-att__search">
          <Icon name="search" size={16} strokeWidth={2} />
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder={t('v2.attendance.staff.search')}
            aria-label={t('v2.attendance.staff.search')}
          />
        </label>
      </FilterSheet>

      {!isToday && (
        <Timesheet
          sheet={sheetState.data}
          period={period === 'month' ? 'month' : 'week'}
          team={team}
          query={query}
          loading={sheetState.loading}
        />
      )}

      {isToday && (
        <>
          {/* The doorway strip. Only the cameras attendance is read from. */}
          {doorways.length === 0 ? (
            <div className="v2-att__notice">
              {recognitionOff || !current ? t('attendance.recognitionNotRunning') : t('attendance.noDoorway')}
            </div>
          ) : (
            <LiveStrip feature="attendance" ids={doorways.map((c) => c.id)} note={stripNote} />
          )}

          {showRegister && (
            <StatTiles columns={5}>
              {TILES.map(({ filter: f, key, tone }) => (
                <StatTile
                  key={f}
                  label={t(TILE_KEY[key])}
                  value={countRows(rows, f)}
                  tone={tone}
                  active={filter === f}
                  muted={f === 'excused'}
                  onClick={() => setFilter(f)}
                />
              ))}
            </StatTiles>
          )}

          {!isPast && showRegister && (
            <div className="v2-att__look">
              <div className="v2-att__lookh">{t('v2.attendance.staff.needsLook')}</div>
              {needsLook.length === 0 && (
                <div className="v2-att__ok">{t('v2.attendance.staff.allAccounted')}</div>
              )}
              {needsLook.map((r) => (
                <div key={r.id || r.name} className="v2-att__lookrow">
                  <button type="button" onClick={() => open(r)}>
                    <Avatar name={r.name} size={32} />
                    <span>
                      <div className="v2-att__lookname">{r.name}</div>
                      <div className={`v2-att__lookline v2-att__lookline--${r.status === 'absent' ? 'bad' : 'warn'}`}>
                        {r.status === 'absent'
                          ? t('v2.attendance.staff.notInLine')
                          : t('v2.attendance.staff.lateLine', {
                            time: r.arrived, minutes: r.minutesLate ?? 0,
                          })}
                      </div>
                    </span>
                  </button>
                  {r.status === 'absent' ? (
                    <button
                      type="button"
                      className="v2-att__btn v2-att__btn--fill"
                      disabled={marking || !isAdmin}
                      title={!isAdmin ? t('v2.attendance.staff.excuseManagerOnly') : undefined}
                      onClick={() => void markExcused(r)}
                    >
                      {t('v2.attendance.markExcused')}
                    </button>
                  ) : (
                    <button type="button" className="v2-att__btn" onClick={() => open(r)}>
                      {t('v2.attendance.staff.open')}
                    </button>
                  )}
                </div>
              ))}
            </div>
          )}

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
              {visible.map((r) => (
                <button
                  key={r.id || r.name}
                  type="button"
                  className="v2-att__row"
                  onClick={() => open(r)}
                >
                  <span className="v2-att__who">
                    <Avatar name={r.name} size={36} />
                    <span>
                      <div className="v2-att__name">{r.name}</div>
                      <div className="v2-att__small">{r.group}</div>
                    </span>
                  </span>
                  <span className="v2-att__end">
                    <span className={`v2-att__pill v2-att__pill--${r.tone}`}>
                      {t(`v2.attendance.staff.status.${r.status}`)}
                    </span>
                  </span>
                  <span className="v2-att__meta">
                    <span className="v2-att__time">
                      <span className="v2-att__lab">{t('v2.attendance.staff.col.cameIn')}</span> {r.arrived || '—'}
                    </span>
                    <span className="v2-att__time">
                      <span className="v2-att__lab">{t('v2.attendance.staff.col.whereNow')}</span> {r.lastSeen || '—'}
                    </span>
                  </span>
                </button>
              ))}
              {visible.length === 0 && <Empty>{t('v2.attendance.staff.noMatch')}</Empty>}
              <div className="v2-att__foot">
                <button type="button" className="linkbtn" onClick={() => navigate('/people/enrol')}>
                  {t('v2.attendance.staff.add')}
                </button>
                <div>{t('v2.attendance.staff.whereNote')}</div>
                <div>{t('v2.attendance.staff.noPhoto')}</div>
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
                {t(`v2.attendance.staff.status.${selected.status}`)}
              </span>
              {/* No arrival picture is kept, so this says where and when, in
                  the picture frame's place, and nothing is drawn that was not
                  seen. */}
              <div className="v2-att__snap">
                {selected.arrived
                  ? t('v2.attendance.seenAt', { camera: selected.camera, time: selected.arrived })
                  : t(isPast ? 'v2.attendance.notSeenThatDay' : 'v2.attendance.notSeenToday')}
              </div>
              <div className="v2-att__facts">
                <div className="v2-att__fact">
                  <span>{t('v2.attendance.staff.firstSeen')}</span>
                  <span>
                    {selected.arrived
                      ? (selected.camera
                        ? t('v2.attendance.seenAt', { camera: selected.camera, time: selected.arrived })
                        : selected.arrived)
                      : '—'}
                  </span>
                </div>
                <div className="v2-att__fact">
                  <span>{t('v2.attendance.staff.lastSeen')}</span>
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
                      const label = weekdayLabel(d.date, today, language, t);
                      return (
                        <div key={d.date} className="v2-att__day">
                          <div
                            className="v2-att__box"
                            title={`${formatShortDate(d.date, language)} · ${t(`v2.attendance.staff.status.${d.status}`)}`}
                            style={{ background: BOX_COLOUR[d.status] }}
                          />
                          <span>{label}</span>
                        </div>
                      );
                    })}
                  </div>
                )}
                <div className="v2-att__small" style={{ marginTop: 6 }}>
                  {t('v2.attendance.staff.historyUnavailable')}
                </div>
              </div>

              {excusing ? (
                <div className="v2-att__reason">
                  <label className="v2-att__field">
                    {t('v2.attendance.staff.reason')}
                    <textarea
                      rows={2}
                      maxLength={200}
                      value={reason}
                      placeholder={t('v2.attendance.staff.reasonHint')}
                      onChange={(e) => setReason(e.target.value)}
                    />
                  </label>
                  <div className="v2-att__actions">
                    <button
                      type="button"
                      className="v2-att__wide v2-att__wide--fill"
                      disabled={marking}
                      onClick={() => void markExcused(selected, reason)}
                    >
                      {t(marking ? 'attendance.markingExcused' : 'v2.attendance.markExcused')}
                    </button>
                    <button type="button" className="v2-att__wide" onClick={() => setExcusing(false)}>
                      {t('v2.attendance.staff.cancel')}
                    </button>
                  </div>
                </div>
              ) : (
                <div className="v2-att__actions">
                  {(selected.status === 'absent' || selected.status === 'late') && (
                    <button
                      type="button"
                      className="v2-att__wide v2-att__wide--fill"
                      disabled={marking || !isAdmin || selected.status !== 'absent'}
                      title={!isAdmin
                        ? t('v2.attendance.staff.excuseManagerOnly')
                        : selected.status !== 'absent' ? t('v2.attendance.staff.excuseOnlyAbsent') : undefined}
                      onClick={() => setExcusing(true)}
                    >
                      {t('v2.attendance.markExcused')}
                    </button>
                  )}
                  <button
                    type="button"
                    className="v2-att__wide"
                    onClick={() => navigate('/people')}
                  >
                    {t('v2.attendance.staff.openProfile')}
                  </button>
                </div>
              )}
              {!excusing && selected.status === 'late' && (
                <div className="v2-att__small">{t('v2.attendance.staff.excuseOnlyAbsent')}</div>
              )}
            </DetailPanel>
          )}
        </>
      )}
    </div>
  );
}
