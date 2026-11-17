/** The one list on the Car plates page, on a phone: today's visits or the
 *  register, one search box over both, and the day / gate / export controls
 *  for visits (the console's `web/src/components/plates/PlateList.tsx`, same
 *  props; the chips and categories come from the shared kit).
 *
 *  A visit is one row per car per visit. The rows fold to two lines: the plate
 *  on the start side, the owner over the kind chip, the times on the end.
 *  The rows arrive already joined and filtered by search; the chips filter
 *  here so their counts stay live. */

import { useState } from 'react';
import { useLanguage, useT } from '@/app/LanguageContext';
import { useToast } from '@/app/ToastContext';
import { Plate } from '@/components/Plate';
import { Empty, Field, Select } from '@/components/ui';
import { FilterChips } from '@/components/v2/FilterChips';
import { Segmented } from '@/components/v2/Segmented';
import { exportVehiclePasses } from '@/services/api';
import { formatCount, formatShortDate, formatTime, plateLatin } from '@/services/format';
import type * as W from '@/services/wire';
import {
  CATEGORY_CHIP, CATEGORY_CHIPS, CATEGORY_LABEL, KIND_CHIP, KIND_LABEL, VISIT_CHIPS,
  type Category, type Chip, type RegisterRow, type View, type VisitRow,
} from './kit';

export function PlateList({
  view, onView, q, onQ, day, today, onDay, gate, onGate, gates,
  chip, onChip, category, onCategory, visits, visitsTotal, register, registerTotal,
  onPick, isAdmin, loading, error,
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

  const chipTest = (VISIT_CHIPS.find((c) => c.key === chip) ?? VISIT_CHIPS[0]).test;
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

  const gateOptions = ['', ...gates.map((g) => String(g.gate))];
  const gateLabel = (o: string) => (o === '' ? t('v2.plates.allGates')
    : gates.find((g) => String(g.gate) === o)?.name ?? o);

  return (
    <section className="plp-list">
      <Segmented
        tabs
        value={view}
        onChange={onView}
        options={[
          { value: 'visits' as View, label: t(day === today ? 'v2.plates.todayVisits' : 'v2.plates.dayVisits'), badge: n(visitsTotal) },
          { value: 'register' as View, label: t('v2.plates.tabRegister'), badge: n(registerTotal) },
        ]}
      />

      <label className="plp-search">
        <svg aria-hidden="true" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="var(--tx3)" strokeWidth="2"><circle cx="11" cy="11" r="7" /><path d="m20 20-3.5-3.5" /></svg>
        <input
          value={q}
          onChange={(e) => onQ(e.target.value)}
          placeholder={t('v2.plates.plSearch')}
          aria-label={t('v2.plates.plSearch')}
          enterKeyHint="search"
        />
        {q && (
          <button type="button" aria-label={t('v2.plates.clearSearch')} onClick={() => onQ('')}>×</button>
        )}
      </label>

      {isVisits && (
        <div className="plp-ctls">
          <Field label={t('v2.plates.mDay')}>
            <input
              type="date"
              className="input plp-date"
              dir="ltr"
              value={day}
              max={today}
              onChange={(e) => onDay(e.target.value || today)}
            />
          </Field>
          <Field label={t('v2.plates.colGate')}>
            <Select value={gate} onChange={onGate} options={gateOptions} label={gateLabel} />
          </Field>
          {isAdmin && (
            <button type="button" className="btn btn--soft plp-export" disabled={exporting} onClick={() => void exportDay()}>
              {t(exporting ? 'v2.plates.preparing' : 'v2.plates.exportDay')}
            </button>
          )}
        </div>
      )}

      {isVisits ? (
        <FilterChips
          label={t('v2.plates.colStatus')}
          value={chip}
          onChange={onChip}
          options={VISIT_CHIPS.map((c) => ({
            value: c.key, label: t(c.label), count: n(visits.filter(c.test).length),
          }))}
        />
      ) : (
        <FilterChips
          label={t('v2.plates.category')}
          value={category}
          onChange={onCategory}
          options={CATEGORY_CHIPS.map((c) => ({
            value: c.key, label: t(c.label),
            count: n(register.filter((r) => c.key === 'all' || r.vehicle.category === c.key).length),
          }))}
        />
      )}

      <div className="plp-foot">
        {isVisits
          ? t('v2.plates.showingVisits', { n: n(shownVisits.length), m: n(visitsTotal) })
          : t('v2.plates.regFoot', { n: n(shownRegister.length), m: n(registerTotal) })}
      </div>

      {pastDay && (
        <div className="plp-note">{t('v2.plates.dayPastV', { date: formatShortDate(day, language) })}</div>
      )}
      {!isAdmin && !isVisits && (
        <div className="plp-note plp-note--muted">{t('v2.plates.regReadOnly')}</div>
      )}

      {isVisits ? (
        <div className="plp-rows">
          {shownVisits.map((v) => (
            <button type="button" key={v.key} className="plp-row" onClick={() => onPick(v.plate)}>
              <span className="plp-row__plate">
                <Plate display={v.display} compact />
                <small dir="ltr">{plateLatin(v.display)}</small>
              </span>
              <span className="plp-row__main">
                <b>{v.owner ?? t('v2.plates.noOwner')}</b>
                {v.car && <small>{v.car}</small>}
                <span className={`plp-chip plp-chip--${KIND_CHIP[v.kind]}`}>{t(KIND_LABEL[v.kind])}</span>
              </span>
              <span className="plp-row__times">
                <span>
                  <small>{t('v2.plates.inLbl')}</small>
                  <b>{formatTime(v.inAt, language)}</b>
                  <small>{v.inGate}</small>
                </span>
                <span>
                  <small>{t('v2.plates.outLbl')}</small>
                  {v.inside ? (
                    <span className="plp-inside">● {t('v2.plates.insideShort')}</span>
                  ) : (
                    <b>
                      {formatTime(v.outAt, language)}
                      {v.minutes !== null && (
                        <small> · {t('v2.plates.minutes', { n: n(v.minutes) })}</small>
                      )}
                    </b>
                  )}
                  {v.inferred && <small className="plp-est">{t('v2.plates.exitEst')}</small>}
                </span>
              </span>
            </button>
          ))}
        </div>
      ) : (
        <div className="plp-rows">
          {shownRegister.map(({ vehicle: v, sub, today: seen }) => (
            <button type="button" key={v.id} className="plp-row" onClick={() => onPick(v.plate)}>
              <span className="plp-row__plate">
                <Plate display={v.plateDisplay} compact />
                <small dir="ltr">{plateLatin(v.plateDisplay)}</small>
              </span>
              <span className="plp-row__main">
                <b>{v.owner ?? t('v2.plates.noOwnerR')}</b>
                {(sub || v.unit) && <small>{[v.unit, sub].filter(Boolean).join(' · ')}</small>}
                <span className={`plp-chip plp-chip--${CATEGORY_CHIP[v.category] ?? 'mute'}`}>
                  {CATEGORY_LABEL[v.category] ? t(CATEGORY_LABEL[v.category]) : v.category}
                </span>
              </span>
              <span className="plp-row__times">
                <span className={v.expired ? 'plp-expired' : undefined}>
                  <small>{t('v2.plates.validUntil')}</small>
                  <b>
                    {v.validUntil
                      ? t(v.expired ? 'v2.plates.expiredOn' : 'v2.plates.validTo', {
                        date: formatShortDate(v.validUntil, language),
                      })
                      : t('v2.plates.noExpiry')}
                  </b>
                </span>
                <span>
                  <small>{t('v2.plates.colToday')}</small>
                  {seen?.inside ? (
                    <span className="plp-inside">● {t('v2.plates.insideShort')}</span>
                  ) : (
                    <b>
                      {seen === null ? '—'
                        : `${t('v2.plates.leftShort')} ${formatTime(seen.leftAt, language)}`}
                    </b>
                  )}
                </span>
              </span>
            </button>
          ))}
        </div>
      )}

      {empty && <Empty>{emptyText}</Empty>}
    </section>
  );
}
