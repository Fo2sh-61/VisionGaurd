/** The staff timesheet, on a phone (spec 039): the console's component with
 *  the same props and the same words. One card per person: the name and the
 *  seen hours on top, one coloured square per nursery day under it, and the
 *  late and absent counts last. The hours are first to last time the face was
 *  seen each day. They are not hours worked and nothing here calls them
 *  anything else.
 *
 *  Days nothing was recorded on are drawn as an empty square, never as absent
 *  (rule 4). The squares are drawn left to right in every language, because a
 *  calendar reads that way. A tapped square says what happened that day in the
 *  banner above the list. */

import { useMemo, useState } from 'react';
import { useLanguage, useT } from '@/app/LanguageContext';
import { Empty } from '@/components/ui';
import { formatShortDate } from '@/services/format';
import type { Timesheet as TimesheetData, TimesheetDay, TimesheetStatus } from '@/types';
import '@/styles/nursery/staffatt.css';

export type Period = 'today' | 'week' | 'month';

const COLOUR: Record<TimesheetStatus, string> = {
  onTime: 'var(--ac)',
  late: 'var(--am)',
  excused: 'var(--tx3)',
  absent: 'var(--rd)',
  notRecorded: 'transparent',
};

const STATUS_KEY = {
  onTime: 'v2.attendance.staff.status.on_time',
  late: 'v2.attendance.staff.status.late',
  excused: 'v2.attendance.staff.status.excused',
  absent: 'v2.attendance.staff.status.absent',
  notRecorded: 'v2.attendance.staff.ts.legendNone',
} as const;

/** The hours, one decimal at most, as a plain number. */
function hoursText(hours: number): string {
  return String(Math.round(hours * 10) / 10);
}

/** Rows of the CSV download. The hours column says what it measures. */
export function timesheetCsv(sheet: TimesheetData): string {
  const cell = (v: string | number) => `"${String(v).replace(/"/g, '""')}"`;
  const lines = [['person', 'team', 'date', 'status', 'first_seen', 'last_seen', 'hours_first_to_last_seen']];
  for (const p of sheet.people) {
    for (const d of p.days) {
      lines.push([p.name, p.group, d.date, d.status, d.firstSeen, d.lastSeen, '']);
    }
    lines.push([p.name, p.group, 'total', '', '', '', hoursText(p.seenHours)]);
  }
  return `﻿${lines.map((l) => l.map(cell).join(',')).join('\r\n')}\r\n`;
}

export function Timesheet({ sheet, period, team, query, loading }: {
  sheet: TimesheetData | null;
  period: Exclude<Period, 'today'>;
  team: string;
  query: string;
  loading: boolean;
}) {
  const t = useT();
  const { language } = useLanguage();
  const [picked, setPicked] = useState<{ id: string; date: string } | null>(null);

  const people = useMemo(() => {
    if (!sheet) return [];
    const q = query.trim().toLowerCase();
    return sheet.people.filter((p) =>
      (!team || p.group === team) && (!q || p.name.toLowerCase().includes(q)));
  }, [sheet, team, query]);

  if (!sheet) {
    return loading ? <div className="v2-att__notice">{t('v2.attendance.staff.ts.loading')}</div> : null;
  }

  const days = sheet.workingDays;
  const dayLabel = (iso: string) => (period === 'month'
    ? String(Number(iso.slice(8)))
    : new Date(`${iso}T12:00:00Z`).toLocaleDateString(
      language === 'ar' ? 'ar-EG' : 'en-GB', { weekday: 'short', timeZone: 'UTC' }));

  const heading = period === 'week'
    ? t('v2.attendance.staff.ts.week', {
      from: days[0] ? formatShortDate(days[0], language) : '',
      to: days.length ? formatShortDate(days[days.length - 1], language) : '',
      days: days.length,
    })
    : t('v2.attendance.staff.ts.month', {
      month: new Date(`${sheet.from}T12:00:00Z`).toLocaleDateString(
        language === 'ar' ? 'ar-EG' : 'en-GB', { month: 'long', year: 'numeric', timeZone: 'UTC' }),
      days: days.length,
    });

  const person = picked ? people.find((p) => p.personId === picked.id) : undefined;
  const day: TimesheetDay | undefined = person?.days.find((d) => d.date === picked?.date);
  const cols = { gridTemplateColumns: `repeat(${Math.max(days.length, 1)}, minmax(0, 1fr))` };

  return (
    <div className="v2-ts">
      <div className="v2-ts__head">
        <div className="v2-ts__title">{heading}</div>
        <div className="v2-ts__legend">
          {(['onTime', 'late', 'excused', 'absent'] as const).map((k) => (
            <span key={k} className="v2-ts__key">
              <i style={{ background: COLOUR[k] }} />
              {t(STATUS_KEY[k])}
            </span>
          ))}
        </div>
      </div>

      {person && day && (
        <div className="v2-ts__banner" role="status">
          <span>
            {day.firstSeen
              ? t('v2.attendance.staff.ts.banner', {
                name: person.name,
                day: formatShortDate(day.date, language),
                first: day.firstSeen,
                last: day.lastSeen || '—',
              })
              : t('v2.attendance.staff.ts.bannerNone', {
                name: person.name,
                day: formatShortDate(day.date, language),
                status: t(STATUS_KEY[day.status]),
              })}
          </span>
          <button
            type="button"
            className="linkbtn"
            aria-label={t('v2.attendance.staff.ts.close')}
            onClick={() => setPicked(null)}
          >
            ×
          </button>
        </div>
      )}

      <div className="v2-att__table">
        {people.length > 0 && (
          <div className="v2-ts__axis" dir="ltr" style={cols} aria-hidden="true">
            {days.map((d) => <span key={d}>{dayLabel(d)}</span>)}
          </div>
        )}
        {people.map((p) => {
          const byDate = new Map(p.days.map((d) => [d.date, d]));
          return (
            <div key={p.personId} className="v2-ts__row">
              <div className="v2-ts__top">
                <span className="v2-att__name">{p.name}</span>
                <span className="v2-att__time">
                  <span className="v2-att__lab">{t('v2.attendance.staff.ts.hours')}</span>{' '}
                  {t('v2.attendance.staff.ts.hoursValue', { hours: hoursText(p.seenHours) })}
                </span>
              </div>
              <span className="v2-ts__days" dir="ltr" style={cols}>
                {days.map((d) => {
                  const cell = byDate.get(d);
                  const status: TimesheetStatus = cell?.status ?? 'notRecorded';
                  return (
                    <button
                      key={d}
                      type="button"
                      className="v2-ts__cell"
                      aria-pressed={picked?.id === p.personId && picked.date === d}
                      aria-label={t('v2.attendance.staff.ts.cell', {
                        day: formatShortDate(d, language), status: t(STATUS_KEY[status]),
                      })}
                      style={{ background: COLOUR[status] }}
                      onClick={() => setPicked({ id: p.personId, date: d })}
                    />
                  );
                })}
              </span>
              <div className="v2-ts__counts">
                <span style={{ color: p.late > 0 ? 'var(--am)' : 'var(--tx3)' }}>
                  <span className="v2-att__lab">{t('v2.attendance.staff.ts.late')}</span> {p.late}
                </span>
                <span style={{ color: p.absent > 0 ? 'var(--rd)' : 'var(--tx3)' }}>
                  <span className="v2-att__lab">{t('v2.attendance.staff.ts.absent')}</span> {p.absent}
                </span>
              </div>
            </div>
          );
        })}
        {people.length === 0 && <Empty>{t('v2.attendance.staff.ts.empty')}</Empty>}
        <div className="v2-att__foot">{t('v2.attendance.staff.ts.foot')}</div>
      </div>
    </div>
  );
}
