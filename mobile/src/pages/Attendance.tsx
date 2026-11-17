import '@/styles/attendance.css';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { useAccount } from '@/app/AuthContext';
import { useCapability } from '@/app/CapabilityContext';
import { useLanguage, useT } from '@/app/LanguageContext';
import { usePageAction, usePageTitle } from '@/app/PageChrome';
import { useToday } from '@/app/SiteContext';
import { useToast } from '@/app/ToastContext';
import { useAsync } from '@/app/useAsync';
import { useCameraBoard } from '@/app/useCameraBoard';
import {
  BOX_COLOUR, EVERYONE, TILES, chosenDate, doorwayNote, filterRows, findPerson, registerView,
  tileCount, weekdayLabel, type Filter,
} from '@/app/attendanceView';
import { Icon } from '@/components/Icon';
import { DataNotice, Empty, Field, LoadError, Select } from '@/components/ui';
import { Avatar } from '@/components/v2/Avatar';
import { LiveStrip, stripCount } from '@/components/v2/LiveStrip';
import { StatTile, StatTiles } from '@/components/v2/StatTiles';
import {
  excusePerson, exportAttendance, getGroups, getRegister, getWeek,
} from '@/services/api';
import { formatLongDate, formatShortDate } from '@/services/format';
import type { Camera, Register, RegisterRow, WeekDay } from '@/types';

/*  Attendance on a phone (spec 030, slice 2): the console's page folded into
 *  one column. One day's register in one read; the five tiles count the same
 *  rows the list shows. A person opens FULL SCREEN through `?person=`, pushed
 *  on open so the header's Back closes it. Names appear by face only; the
 *  face overlay on the doorway tiles is for administrators (rules 1 and 3).
 *  The shared decisions live in `app/attendanceView.ts`. */

const NO_GROUPS: { name: string }[] = [];
const NO_CAMERAS: Camera[] = [];
const scroller = () => document.querySelector('.app__content');

function Pill({ row, large }: { row: Pick<RegisterRow, 'tone' | 'status'>; large?: boolean }) {
  const t = useT();
  return (
    <span className={`att-pill att-pill--${row.tone}${large ? ' att-pill--lg' : ''}`}>
      {t(`v2.attendance.status.${row.status}`)}
    </span>
  );
}

export function Attendance() {
  const t = useT();
  const { language } = useLanguage();
  const navigate = useNavigate();
  const toast = useToast();
  const capability = useCapability('attendance');
  const isAdmin = useAccount().role === 'admin';
  const today = useToday();
  const board = useCameraBoard();

  // People opens a person (`?person=`); Ask arrives with a question resolved
  // (`?mode=group&subject=`, `?mode=person&subject=`, `?date=`).
  const [params, setParams] = useSearchParams();
  const askedMode = params.get('mode');
  const asked = params.get('subject') ?? '';
  const [date, setDate] = useState(params.get('date') ?? '');
  const [group, setGroup] = useState(params.get('group') ?? (askedMode === 'group' ? asked : ''));
  const [query, setQuery] = useState(askedMode === 'person' ? asked : '');
  const [filter, setFilter] = useState<Filter>('all');
  const [exporting, setExporting] = useState(false);
  const [exportError, setExportError] = useState<string | null>(null);
  const [marking, setMarking] = useState(false);
  const selectedKey = params.get('person');

  const chosen = chosenDate(date, today);
  const isPast = chosen < today;
  const groupName = group || EVERYONE;

  const { data: groups } = useAsync(() => getGroups(language), [language], NO_GROUPS);
  const groupOptions = useMemo(() => {
    const names = (groups ?? NO_GROUPS).map((g) => g.name).filter((n) => n !== EVERYONE);
    if (group && group !== EVERYONE && !names.includes(group)) names.push(group);
    return names;
  }, [groups, group]);

  const {
    data: register, error: registerError, loading, reload,
  } = useAsync<Register | null>(
    () => getRegister(chosen, groupName, language),
    [chosen, groupName, language],
    null,
    isPast ? undefined : 20_000,
  );
  const current = register && register.date === chosen ? register : null;
  const recognitionOff = capability?.state === 'unavailable';

  const rows = current?.rows ?? [];
  const visible = useMemo(() => filterRows(rows, filter, query), [rows, filter, query]);
  const picked = useMemo(() => findPerson(rows, selectedKey), [rows, selectedKey]);
  const { nobodyEnrolled, showRegister } = registerView(current, recognitionOff, isPast);
  const selected = showRegister ? picked : null;

  // The week is tagged with the person and day it was fetched for, so another
  // person's week, or the empty answer from before anyone was open, is never
  // shown as this person's.
  const weekKey = selected ? `${selected.id}|${chosen}` : '';
  const week = useAsync<{ key: string; days: WeekDay[] } | null>(
    () => (selected
      ? getWeek(selected.id, chosen, language).then((days) => ({ key: weekKey, days }))
      : Promise.resolve(null)),
    [selected?.id, chosen, language, current?.excused],
    null,
  );
  const weekDays = week.data && week.data.key === weekKey ? week.data.days : null;

  // A person picked on another day or group may not be on this register.
  // Dropped with replace, so Back does not return to a person who is not there.
  useEffect(() => {
    if (selectedKey && current && !picked) {
      setParams((prev) => {
        const next = new URLSearchParams(prev);
        next.delete('person');
        return next;
      }, { replace: true });
    }
  }, [selectedKey, current, picked, setParams]);

  // Opening a person starts at the top; closing returns to where the list was.
  const listScroll = useRef(0);
  const wasOpen = useRef(false);
  const open = !!selected;
  useEffect(() => {
    if (open && !wasOpen.current) scroller()?.scrollTo(0, 0);
    if (!open && wasOpen.current) scroller()?.scrollTo(0, listScroll.current);
    wasOpen.current = open;
  }, [open]);

  function openPerson(row: RegisterRow) {
    listScroll.current = scroller()?.scrollTop ?? 0;
    // Pushed, not replaced: the header's Back closes the person.
    setParams((prev) => {
      const next = new URLSearchParams(prev);
      next.set('person', row.id || row.name);
      return next;
    });
  }

  const exportSheet = useCallback(async () => {
    setExporting(true);
    setExportError(null);
    try {
      await exportAttendance({ mode: 'group', group: groupName, date: chosen });
    } catch (error) {
      setExportError(error instanceof Error ? error.message : t('attendance.exportFailed'));
    } finally {
      setExporting(false);
    }
  }, [groupName, chosen, t]);

  async function markExcused(row: RegisterRow) {
    setMarking(true);
    try {
      await excusePerson(row.id, chosen);
      toast.show(t('attendance.excusedDone', { name: row.name, date: formatShortDate(chosen, language) }));
      reload();
    } catch (error) {
      toast.show(t('attendance.excuseFailed', {
        name: row.name,
        reason: error instanceof Error ? error.message : t('enrol.somethingWentWrong'),
      }), 'bad');
    } finally {
      setMarking(false);
    }
  }

  // Export lives in the back header, on the list only.
  const exportOff = exporting || !current || recognitionOff;
  usePageTitle(selected?.name);
  usePageAction(
    open ? null : (
      <button
        type="button"
        className="iconbtn"
        aria-label={t(exporting ? 'attendance.preparing' : 'attendance.exportSheet')}
        title={t('attendance.downloadCsv', { date: chosen })}
        disabled={exportOff}
        onClick={() => void exportSheet()}
      >
        <Icon name="export" size={22} />
      </button>
    ),
    [open, exportOff, exporting, chosen, t, exportSheet],
  );

  const doorways = current?.cameras ?? NO_CAMERAS;
  const doorIds = useMemo(() => doorways.map((c) => c.id), [doorways]);
  const strip = stripCount(board.entries.filter(
    (e) => e.features.includes('attendance') && doorIds.includes(e.id)));
  const stripTitle = board.status === 'ready'
    ? t('v2.scene.stripTitle', { up: strip.up, total: strip.total }) : undefined;

  /* ---------------- one person, full screen ---------------- */
  if (selected) {
    const reason = !isAdmin ? t('v2.attendance.excuseAdminOnly')
      : selected.status !== 'absent' ? t('v2.attendance.excuseOnlyAbsent') : null;
    return (
      <div className="att-det">
        <div className="att-det__head">
          <Avatar name={selected.name} size={52} />
          <div>
            <div className="att-det__name">{selected.name}</div>
            <div className="att-det__sub">{selected.group}</div>
          </div>
        </div>
        <Pill row={selected} large />
        {/* No arrival picture is kept: this says where and when, as text. */}
        <div className="att-det__snap">
          {selected.arrived
            ? t('v2.attendance.seenAt', { camera: selected.camera, time: selected.arrived })
            : t(isPast ? 'v2.attendance.notSeenThatDay' : 'v2.attendance.notSeenToday')}
        </div>
        <div className="att-det__facts">
          <div className="att-det__fact">
            <span>{t('attendance.firstSeen')}</span>
            <span>
              {selected.arrived
                ? (selected.camera
                  ? t('v2.attendance.seenAt', { camera: selected.camera, time: selected.arrived })
                  : selected.arrived)
                : '—'}
            </span>
          </div>
          <div className="att-det__fact">
            <span>{t('attendance.lastSeen')}</span>
            <span>{selected.lastSeen || '—'}</span>
          </div>
        </div>
        <div>
          <div className="att-det__h">{t('v2.attendance.last7')}</div>
          <LoadError error={week.error} onRetry={week.reload} what="load.attendanceWeek" />
          {!weekDays && !week.error && <div className="att-det__small">{t('attendance.weekLoading')}</div>}
          {weekDays && weekDays.length === 0 && (
            <div className="att-det__small">{t('attendance.weekEmpty')}</div>
          )}
          {weekDays && weekDays.length > 0 && (
            <div className="att-det__week">
              {[...weekDays].reverse().map((d) => (
                <div key={d.date} className="att-det__day">
                  <div
                    className="att-det__box"
                    role="img"
                    aria-label={`${formatShortDate(d.date, language)} · ${t(`v2.attendance.status.${d.status}`)}`}
                    style={{ background: BOX_COLOUR[d.status] }}
                  />
                  <span>{weekdayLabel(d.date, today, language, t)}</span>
                </div>
              ))}
            </div>
          )}
        </div>
        <div>
          <div className="att-det__acts">
            {/* Disabled on purpose; the line under says why. */}
            <button type="button" className="att-btn att-btn--fill" disabled>
              {t('v2.attendance.notify')}
            </button>
            <button
              type="button"
              className="att-btn"
              disabled={marking || reason !== null}
              onClick={() => void markExcused(selected)}
            >
              {t(marking ? 'attendance.markingExcused' : 'v2.attendance.markExcused')}
            </button>
          </div>
          <div className="att-det__small att-det__why">{t('attendance.notifyManagerWhy')}</div>
          {reason && <div className="att-det__small att-det__why">{reason}</div>}
        </div>
      </div>
    );
  }

  /* ---------------- the day ---------------- */
  return (
    <div className="att">
      <DataNotice capability={capability} />
      <LoadError error={registerError} onRetry={reload} what="load.attendanceRegister" />
      <div>
        <div className="plead">{t(isPast ? 'v2.attendance.leadPast' : 'v2.attendance.lead')}</div>
        <div className="att__btns">
          <button type="button" className="att-btn" onClick={() => navigate('/people/enrol')}>
            {t('attendance.enrolFace')}
          </button>
        </div>
      </div>
      {exportError && <div role="alert" className="att__err">{exportError}</div>}

      {doorways.length === 0 ? (
        (recognitionOff || current) && (
          <div className="att-notice">
            {recognitionOff ? t('attendance.recognitionNotRunning') : t('attendance.noDoorway')}
          </div>
        )
      ) : (
        <LiveStrip
          feature="attendance"
          ids={doorIds}
          title={stripTitle}
          note={doorwayNote(t, current, doorways)}
          emptyText={t('attendance.noDoorway')}
        />
      )}

      {showRegister && (
        <StatTiles>
          {TILES.map(({ filter: f, key, tone }) => (
            <StatTile
              key={f}
              label={t(`attendance.tile.${key}`)}
              value={tileCount(current, f)}
              tone={tone}
              active={filter === f}
              muted={f === 'excused'}
              onClick={() => setFilter(f)}
            />
          ))}
        </StatTiles>
      )}

      <div className="att-filters">
        <Field label={t('attendance.date')}>
          <input
            className="att-input"
            type="date"
            value={chosen}
            max={today}
            onChange={(e) => setDate(e.target.value)}
          />
        </Field>
        <Field label={t('attendance.group')}>
          <Select
            value={group}
            onChange={setGroup}
            options={['', ...groupOptions]}
            label={(o) => (o ? o : t('v2.attendance.allGroups'))}
          />
        </Field>
        <label className="att-search">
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
        <div role="status" className="att-past">
          {t('v2.attendance.pastDay', { date: formatLongDate(chosen, language) })}
        </div>
      )}

      {!current && loading && <div className="att-notice">{t('attendance.loadingRegister')}</div>}
      {current && recognitionOff && <div className="att-notice">{t('attendance.recognitionNotRunning')}</div>}
      {current && !recognitionOff && !current.recorded && (
        <div className="att-notice">
          {t('attendance.nothingRecorded', { date: formatLongDate(chosen, language) })}
        </div>
      )}
      {current && !recognitionOff && current.recorded && nobodyEnrolled && (
        <div className="att-notice">
          {t('attendance.nobodyEnrolled')}{' '}
          <button type="button" className="linkbtn" onClick={() => navigate('/people/enrol')}>
            {t('attendance.enrolFirst')}
          </button>
        </div>
      )}

      {showRegister && (
        <div className="att-list">
          {visible.map((r) => (
            <button key={r.id || r.name} type="button" className="att-row" onClick={() => openPerson(r)}>
              <Avatar name={r.name} size={36} />
              <span className="att-row__name">{r.name}</span>
              <span className="att-row__pill"><Pill row={r} /></span>
              <span className="att-row__sub">
                {[r.group, r.arrived, r.camera].filter(Boolean).join(' · ')}
              </span>
            </button>
          ))}
          {visible.length === 0 && <Empty>{t('attendance.noOneMatches')}</Empty>}
          <div className="att-foot">
            {t('v2.attendance.showing', { shown: visible.length, total: tileCount(current, filter) })}
          </div>
        </div>
      )}
    </div>
  );
}
