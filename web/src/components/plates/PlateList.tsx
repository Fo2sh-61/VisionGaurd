/** The one list on the Car plates page: today's visits or the register, one
 *  search box over both, and the day / gate / export controls for visits.
 *
 *  A visit is one row per car per visit — the entry and its exit paired — so
 *  this replaces the reads table and the two Movements lists of v1. The rows
 *  arrive already joined and filtered by search; the chips filter here so
 *  their counts stay live. */

import { useState } from 'react';
import { useLanguage, useT } from '@/app/LanguageContext';
import { useToast } from '@/app/ToastContext';
import { Plate } from '@/components/Plate';
import { Empty } from '@/components/ui';
import { exportVehiclePasses } from '@/services/api';
import { formatCount, formatShortDate, formatTime, plateLatin } from '@/services/format';
import type * as W from '@/services/wire';
import { CATEGORY_CHIP, CATEGORY_LABEL, KIND_CHIP, KIND_LABEL, type Kind } from './kit';
import type { Chip } from './Summary';

export interface VisitRow {
  key: string;
  plate: string;
  display: string;
  owner: string | null;
  car: string;
  kind: Kind;
  inAt: W.Instant;
  inGate: string;
  outAt: W.Instant | null;
  minutes: number | null;
  /** An exit nobody saw: estimated. */
  inferred: boolean;
  inside: boolean;
}

export interface RegisterRow {
  vehicle: W.RegisteredVehicle;
  sub: string;
  /** Inside now, left at a time, or not seen today. */
  today: { inside: boolean; leftAt: W.Instant | null } | null;
}

export type View = 'visits' | 'register';
export type Category = 'all' | 'staff' | 'visitor' | 'vip' | 'blacklist';

const CHIPS: { key: Chip; label: Parameters<ReturnType<typeof useT>>[0]; test: (v: VisitRow) => boolean }[] = [
  { key: 'all', label: 'v2.plates.cAll', test: () => true },
  { key: 'inside', label: 'v2.plates.insideShort', test: (v) => v.inside },
  { key: 'left', label: 'v2.plates.leftShort', test: (v) => !v.inside },
  { key: 'unknown', label: 'v2.plates.tNotReg', test: (v) => v.kind === 'unknown' },
  { key: 'blacklist', label: 'v2.plates.tBlack', test: (v) => v.kind === 'blacklist' },
];

const CATEGORIES: { key: Category; label: Parameters<ReturnType<typeof useT>>[0] }[] = [
  { key: 'all', label: 'v2.plates.cAll' },
  { key: 'staff', label: 'v2.plates.cStaff' },
  { key: 'visitor', label: 'v2.plates.cVisitor' },
  { key: 'vip', label: 'v2.plates.cVip' },
  { key: 'blacklist', label: 'v2.plates.cBlack' },
];

export function PlateList({
  view, onView, q, onQ, day, today, onDay, gate, onGate, gates,
  chip, onChip, category, onCategory, visits, visitsTotal, register, registerTotal,
  selected, onPick, isAdmin, loading, error,
}: {
  view: View;
  onView: (v: View) => void;
  q: string;
  onQ: (q: string) => void;
  day: string;
  today: string;
  onDay: (day: string) => void;
  gate: string;
  onGate: (gate: string) => void;
  gates: W.GateTotals[];
  chip: Chip;
  onChip: (chip: Chip) => void;
  category: Category;
  onCategory: (c: Category) => void;
  /** Visits matching the search and gate, before the chip. */
  visits: VisitRow[];
  /** Every visit of the day, for "n of m" and the tab count. */
  visitsTotal: number;
  /** Register entries matching the search, before the category chip. */
  register: RegisterRow[];
  registerTotal: number;
  selected: string | null;
  onPick: (plate: string) => void;
  isAdmin: boolean;
  loading: boolean;
  error: string | null;
}) {
  const t = useT();
  const { language } = useLanguage();
  const toast = useToast();
  const [exporting, setExporting] = useState(false);
  const n = (v: number) => formatCount(v, language);
  const isVisits = view === 'visits';
  const pastDay = isVisits && day !== today;

  const chipTest = (CHIPS.find((c) => c.key === chip) ?? CHIPS[0]).test;
  const shownVisits = visits.filter(chipTest);
  const shownRegister = register.filter((r) => category === 'all' || r.vehicle.category === category);

  async function exportDay() {
    setExporting(true);
    try {
      await exportVehiclePasses({ day, gate: gate ? Number(gate) : undefined, q: q || undefined });
    } catch (err) {
      toast.show(err instanceof Error && err.message ? err.message : t('v2.plates.exportFailed'));
    } finally {
      setExporting(false);
    }
  }

  const empty = !loading && !error && (isVisits ? shownVisits.length === 0 : shownRegister.length === 0);
  const emptyText = isVisits
    ? (q || chip !== 'all' || gate) && visitsTotal > 0
      ? t('v2.plates.visitsNoneMatch')
      : pastDay ? t('v2.plates.visitsNoneDay') : t('v2.plates.noVisitsToday')
    : registerTotal > 0 ? t('v2.plates.regNoMatch') : t('v2.plates.regEmpty');

  return (
    <div className="pl1__list">
      <div className="pl1__listbar">
        <div className="pl1__seg" role="tablist">
          {([
            ['visits', t(day === today ? 'v2.plates.todayVisits' : 'v2.plates.dayVisits'), visitsTotal],
            ['register', t('v2.plates.tabRegister'), registerTotal],
          ] as const).map(([key, label, count]) => (
            <button
              type="button"
              role="tab"
              key={key}
              aria-selected={view === key}
              className={view === key ? 'is-on' : ''}
              onClick={() => onView(key)}
            >
              {label} <span>{n(count)}</span>
            </button>
          ))}
        </div>
        <label className="pl1__search">
          <svg aria-hidden="true" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="var(--tx3)" strokeWidth="2"><circle cx="11" cy="11" r="7" /><path d="m20 20-3.5-3.5" /></svg>
          <input
            value={q}
            onChange={(e) => onQ(e.target.value)}
            placeholder={t('v2.plates.plSearch')}
            aria-label={t('v2.plates.plSearch')}
          />
          {q && (
            <button type="button" aria-label={t('v2.plates.clearSearch')} onClick={() => onQ('')}>×</button>
          )}
        </label>
        {isVisits && (
          <>
            <input
              type="date"
              className="pl1__ctl"
              value={day}
              max={today}
              aria-label={t('v2.plates.mDay')}
              onChange={(e) => onDay(e.target.value || today)}
            />
            <select
              className="pl1__ctl"
              value={gate}
              aria-label={t('v2.plates.colGate')}
              onChange={(e) => onGate(e.target.value)}
            >
              <option value="">{t('v2.plates.allGates')}</option>
              {gates.map((g) => <option key={g.gate} value={String(g.gate)}>{g.name}</option>)}
            </select>
            {isAdmin && (
              <button type="button" className="pl1__ctl pl1__ctlbtn" disabled={exporting} onClick={() => void exportDay()}>
                {t(exporting ? 'v2.plates.preparing' : 'v2.plates.exportDay')}
              </button>
            )}
          </>
        )}
      </div>

      <div className="pl1__chips">
        {isVisits
          ? CHIPS.map((c) => (
            <button
              type="button"
              key={c.key}
              aria-pressed={chip === c.key}
              className={chip === c.key ? 'is-on' : ''}
              onClick={() => onChip(c.key)}
            >
              {t(c.label)}<span>{n(visits.filter(c.test).length)}</span>
            </button>
          ))
          : CATEGORIES.map((c) => (
            <button
              type="button"
              key={c.key}
              aria-pressed={category === c.key}
              className={category === c.key ? 'is-on' : ''}
              onClick={() => onCategory(c.key)}
            >
              {t(c.label)}
              <span>{n(register.filter((r) => c.key === 'all' || r.vehicle.category === c.key).length)}</span>
            </button>
          ))}
        <span style={{ flex: 1 }} />
        <span className="pl1__foot">
          {isVisits
            ? t('v2.plates.showingVisits', { n: n(shownVisits.length), m: n(visitsTotal) })
            : t('v2.plates.regFoot', { n: n(shownRegister.length), m: n(registerTotal) })}
        </span>
      </div>

      {pastDay && (
        <div className="pl1__daynote">{t('v2.plates.dayPastV', { date: formatShortDate(day, language) })}</div>
      )}
      {!isAdmin && !isVisits && (
        <div className="pl1__daynote pl1__daynote--muted">{t('v2.plates.regReadOnly')}</div>
      )}

      {isVisits ? (
        <>
          <div className="pl1__cols pl1__cols--visits">
            <span>{t('v2.plates.colPlate')}</span>
            <span>{t('v2.plates.colOwner')}</span>
            <span>{t('v2.plates.colStatus')}</span>
            <span>{t('v2.plates.inLbl')}</span>
            <span>{t('v2.plates.outLbl')}</span>
          </div>
          {shownVisits.map((v) => (
            <button
              type="button"
              key={v.key}
              className={`pl1__row pl1__cols--visits${selected === v.plate ? ' is-on' : ''}`}
              onClick={() => onPick(v.plate)}
            >
              <span className="pl1__platecell">
                <Plate display={v.display} compact />
                <small dir="ltr">{plateLatin(v.display)}</small>
              </span>
              <span className="pl1__two">
                <b>{v.owner ?? t('v2.plates.noOwner')}</b>
                <small>{v.car}</small>
              </span>
              <span>
                <span className={`v2-pl__chip v2-pl__chip--${KIND_CHIP[v.kind]}`}>{t(KIND_LABEL[v.kind])}</span>
              </span>
              <span className="pl1__two">
                <b className="pl1__num">{formatTime(v.inAt, language)}</b>
                <small>{v.inGate}</small>
              </span>
              <span className="pl1__two pl1__out">
                {v.inside ? (
                  <span className="pl1__insidepill">● {t('v2.plates.insideShort')}</span>
                ) : (
                  <b className="pl1__num">
                    {formatTime(v.outAt, language)}
                    {v.minutes !== null && (
                      <small> · {t('v2.plates.minutes', { n: n(v.minutes) })}</small>
                    )}
                  </b>
                )}
                {v.inferred && <small className="pl1__est">{t('v2.plates.exitEst')}</small>}
              </span>
            </button>
          ))}
        </>
      ) : (
        <>
          <div className="pl1__cols pl1__cols--reg">
            <span>{t('v2.plates.colPlate')}</span>
            <span>{t('v2.plates.owner')}</span>
            <span>{t('v2.plates.unit')}</span>
            <span>{t('v2.plates.category')}</span>
            <span>{t('v2.plates.validUntil')}</span>
            <span>{t('v2.plates.colToday')}</span>
          </div>
          {shownRegister.map(({ vehicle: v, sub, today: seen }) => {
            const chipClass = CATEGORY_CHIP[v.category] ?? 'mute';
            return (
              <button
                type="button"
                key={v.id}
                className={`pl1__row pl1__cols--reg${selected === v.plate ? ' is-on' : ''}`}
                onClick={() => onPick(v.plate)}
              >
                <span className="pl1__platecell">
                  <Plate display={v.plateDisplay} compact />
                  <small dir="ltr">{plateLatin(v.plateDisplay)}</small>
                </span>
                <span className="pl1__two">
                  <b>{v.owner ?? t('v2.plates.noOwnerR')}</b>
                  <small>{sub}</small>
                </span>
                <span className="pl1__muted">{v.unit ?? '—'}</span>
                <span>
                  <span className={`v2-pl__chip v2-pl__chip--${chipClass}`}>
                    {CATEGORY_LABEL[v.category] ? t(CATEGORY_LABEL[v.category]) : v.category}
                  </span>
                </span>
                <span className={v.expired ? 'pl1__expired' : 'pl1__muted'}>
                  {v.validUntil
                    ? t(v.expired ? 'v2.plates.expiredOn' : 'v2.plates.validTo', {
                      date: formatShortDate(v.validUntil, language),
                    })
                    : t('v2.plates.noExpiry')}
                </span>
                <span className={seen?.inside ? 'pl1__todayin' : 'pl1__todaynone'}>
                  {seen === null ? '—'
                    : seen.inside ? `● ${t('v2.plates.insideShort')}`
                      : `${t('v2.plates.leftShort')} ${formatTime(seen.leftAt, language)}`}
                </span>
              </button>
            );
          })}
        </>
      )}

      {empty && <Empty className="pl1__empty">{emptyText}</Empty>}
    </div>
  );
}
