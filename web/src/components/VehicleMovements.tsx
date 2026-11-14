/** The Movements tab: what happened on a day, and who is here now.
 *
 *  Split out of `VehicleGate.tsx` for the same reason the register was — one
 *  page holding three tabs' worth of filter state is how a search box on one
 *  tab ends up narrowing a list on another.
 *
 *  Four things here are load-bearing rather than cosmetic:
 *
 *  - **"Inside now" needs an exit camera, and says so when there is none.**
 *    With entries only, every car that ever drove in is still "inside" for
 *    ever. That is not a number this engine can produce, so where
 *    `pairingAvailable` is false the tab prints the sentence instead of the
 *    figure. P6-FR-012. The same goes for "out": a gate with no exit camera
 *    sends no figure, and the row shows a dash, never a measured-looking 0.
 *  - **An exit nobody saw is labelled, never presented as observed.** A visit
 *    closed because the car was seen entering *again* is marked estimated.
 *    The car did leave; the engine did not watch it go, and the difference
 *    matters to anybody using this to answer "is that car still here?". A
 *    visit somebody ended by hand says so too.
 *  - **"Inside now" ignores the day picker.** Now is only ever now. Asking who
 *    was inside last Tuesday is asking about a moment that has passed, which
 *    the pass log cannot answer and this must not pretend to.
 *  - **The day scopes the lists; the search scopes them further.** The chart
 *    stays on the whole picked day, because a chart that silently redrew
 *    itself around a search would be a different question wearing the same
 *    title. The scope line says which is which.
 */

import { useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { useLanguage, useT } from '@/app/LanguageContext';
import { useToast } from '@/app/ToastContext';
import { useAsync } from '@/app/useAsync';
import { Plate } from '@/components/Plate';
import { LoadError } from '@/components/ui';
import {
  exportVehiclePasses, getVehicleGates, getVehicleTraffic, getVehicleVisits,
  getVehiclesInside, markVehicleGone,
} from '@/services/api';
import {
  foldDigits, formatCount, formatDuration, formatShortDate, formatTime,
} from '@/services/format';
import type * as W from '@/services/wire';

/** Cars pass in seconds; these lists are read by somebody standing at a
 *  screen asking "is it here yet?". */
const MOVEMENT_REFRESH_MS = 5_000;

const NO_GATES: W.GateTotals[] = [];
const NO_VISITS: W.VehicleVisit[] = [];
const NO_HOURS: W.TrafficHour[] = [];

/** "8" · "12" · "15" — the hour labels under the traffic bars. */
function hourLabel(hour: number): string {
  return String(hour);
}

/** The height of one half of a bar, in pixels, out of the 62 the design draws. */
function barHeight(n: number, tallest: number): string {
  return `${Math.round((n / tallest) * 62)}px`;
}

/** In above the line, out below it.
 *
 *  Bars are drawn only for hours that have something in them. A flat bar at
 *  3am would be a drawing of data that does not exist. Where no gate has an
 *  exit camera there is no "out" to draw, and the lower half is left off. */
function TrafficBars({ hours, exits }: { hours: W.TrafficHour[]; exits: boolean }) {
  const t = useT();
  const tallest = Math.max(1, ...hours.map((h) => Math.max(h.entered, exits ? h.left : 0)));

  return (
    <>
      <div dir="ltr" className="v2-pl__bars">
        {hours.map((h) => (
          <div
            key={h.hour}
            className="v2-pl__bar"
            title={exits
              ? t('v2.plates.tipHour', {
                hour: hourLabel(h.hour), in: h.entered, out: h.left,
              })
              : `${hourLabel(h.hour)} · ${h.entered} ${t('v2.plates.mIn')}`}
          >
            <div className="v2-pl__bar-up">
              <span>{h.entered || ''}</span>
              <div className="v2-pl__bar-in" style={{ height: barHeight(h.entered, tallest) }} />
            </div>
            <div className="v2-pl__bar-axis" />
            {exits && (
              <div className="v2-pl__bar-down">
                <div className="v2-pl__bar-out" style={{ height: barHeight(h.left, tallest) }} />
                <span>{h.left || ''}</span>
              </div>
            )}
            <span className="v2-pl__bar-label">{hourLabel(h.hour)}</span>
          </div>
        ))}
      </div>
      <div className="v2-pl__legend">
        <span><i style={{ background: 'var(--ac)' }} />{t('v2.plates.inLbl')}</span>
        {exits && (
          <span><i style={{ background: 'var(--am)' }} />{t('v2.plates.outLbl')}</span>
        )}
      </div>
    </>
  );
}

/** One car in one of the two lists. `onGone` is only on "inside now": with no
 *  exit camera nobody is ever seen leaving, so saying a car has gone is a
 *  manual job. Gone closes the visit as "ended by hand" and deletes nothing:
 *  the passes and photos stay. Open to a guard as well as an administrator
 *  (the server allows it). */
function VisitRow({ visit, gateName, onGone }: {
  visit: W.VehicleVisit;
  gateName: (gate: number) => string;
  onGone?: () => void;
}) {
  const { language } = useLanguage();
  const t = useT();
  const toast = useToast();
  const [busy, setBusy] = useState(false);

  async function gone() {
    if (!visit.entryPassId) return;
    setBusy(true);
    try {
      // `changed: false` means somebody already closed it: not an error.
      await markVehicleGone(visit.entryPassId);
      toast.show(t('v2.plates.goneDone'));
      onGone?.();
    } catch (err) {
      toast.show(err instanceof Error && err.message
        ? err.message : t('v2.plates.goneFailed'));
    } finally {
      setBusy(false);
    }
  }

  const owner = visit.owner ?? t('v2.plates.noOwner');

  if (onGone) {
    return (
      <div className="v2-pl__mrow v2-pl__mrow--inside">
        <Plate display={visit.plateDisplay} compact latin />
        <span className="v2-pl__name">{owner}</span>
        <span className="v2-pl__small">
          {t('v2.plates.insideLine', {
            time: formatTime(visit.entered, language), gate: gateName(visit.entryGate),
          })}
        </span>
        {visit.entryPassId ? (
          <button
            type="button"
            className="v2-pl__gone"
            disabled={busy}
            title={t('v2.plates.goneT')}
            onClick={() => { void gone(); }}
          >
            {t(busy ? 'v2.plates.goneBusy' : 'v2.plates.gone')}
          </button>
        ) : <span />}
      </div>
    );
  }

  return (
    <div className="v2-pl__mrow v2-pl__mrow--visits">
      <Plate display={visit.plateDisplay} compact latin />
      <span className="v2-pl__name">{owner}</span>
      <span className="v2-pl__small">
        {formatTime(visit.entered, language)} {language === 'ar' ? '←' : '→'} {formatTime(visit.leftAt, language)}
        {visit.minutes !== null && (
          <span style={{ color: 'var(--tx3)' }}>
            {' · '}{formatDuration(visit.minutes * 60, language)}
          </span>
        )}
      </span>
      <span className="v2-pl__tags">
        {/* An exit nobody watched. Said out loud rather than folded into the
            same label as an observed one. */}
        {visit.inferred && !visit.endedBy && (
          <span className="v2-pl__chip v2-pl__chip--am">{t('v2.plates.exitEst')}</span>
        )}
        {/* A third, separate closing: a person said so. Never the same
            label as an estimate, which is the engine's own guess. */}
        {visit.endedBy && (
          <span className="v2-pl__chip v2-pl__chip--mute">
            {t('v2.plates.endedByHand', { name: visit.endedBy })}
          </span>
        )}
      </span>
    </div>
  );
}

export function VehicleMovementsTab({ isAdmin, summary }: {
  isAdmin: boolean;
  summary: W.GateSummary | null;
}) {
  const { language } = useLanguage();
  const t = useT();
  // Empty means today. Kept empty rather than filled with today's date so the
  // engine decides what "today" is — the site's midnight, not the browser's.
  // Ask lands here with the question resolved — `?plate=...&gate=1&date=...`.
  // A link nothing reads is decoration, which is what these were before.
  const [params] = useSearchParams();
  const [day, setDay] = useState(params.get('date') ?? '');
  const [query, setQuery] = useState(params.get('plate') ?? '');
  const [gate, setGate] = useState(params.get('gate') ?? '');
  const [exporting, setExporting] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  const { data: gates } = useAsync(
    () => getVehicleGates(day), [day], NO_GATES, MOVEMENT_REFRESH_MS);
  const { data: hours } = useAsync(
    () => getVehicleTraffic(day), [day], NO_HOURS, MOVEMENT_REFRESH_MS);
  const {
    data: inside, error: insideError, reload: reloadInside,
  } = useAsync(
    () => getVehiclesInside(), [], NO_VISITS, MOVEMENT_REFRESH_MS);
  const { data: visits } = useAsync(
    () => getVehicleVisits(day), [day], NO_VISITS, MOVEMENT_REFRESH_MS);

  // Where no gate has both an entry and an exit camera, nothing can be paired
  // and the answer to "who is inside" is a sentence, not a number.
  const paired = summary?.pairingAvailable ?? false;
  const notReading = summary?.reason ?? null;
  const exitsSeen = gates.some((g) => g.pairingAvailable);

  const gateName = (number: number) =>
    gates.find((g) => g.gate === number)?.name ?? String(number);

  const needle = query.trim().toLowerCase();
  const matches = (visit: W.VehicleVisit) =>
    (!gate || String(visit.entryGate) === gate)
    && (!needle
      // Both sides folded, so `1234` finds a plate drawn `١٢٣٤` and back.
      || foldDigits(visit.plateDisplay).includes(foldDigits(query.trim()))
      || foldDigits(visit.plate).includes(foldDigits(query.trim()))
      || (visit.owner ?? '').toLowerCase().includes(needle));

  const insideShown = inside.filter(matches);
  const visitsShown = visits.filter(matches);
  const filtering = Boolean(needle || gate);

  const gatesShown = gates.filter((g) => !gate || String(g.gate) === gate);
  // **One unpairable gate makes a total unknowable, not smaller.** Summing
  // the gates that can be paired and printing that as "all gates" would be a
  // partial sum wearing the name of a total — the reader has no way to tell
  // it is missing a gate, and it is wrong in the reassuring direction.
  const everyGatePairs = gatesShown.length > 0 && gatesShown.every((g) => g.inside !== null);
  const totals = {
    entered: gatesShown.reduce((n, g) => n + g.entered, 0),
    left: gatesShown.every((g) => g.left !== null)
      ? gatesShown.reduce((n, g) => n + (g.left ?? 0), 0) : null,
    inside: everyGatePairs
      ? gatesShown.reduce((n, g) => n + (g.inside ?? 0), 0) : null,
  };

  const figure = (n: number | null) => (n === null ? '—' : formatCount(n, language));

  async function download() {
    setExporting(true);
    setProblem(null);
    try {
      await exportVehiclePasses({
        day, gate: gate ? Number(gate) : undefined,
        q: query.trim() || undefined,
      });
    } catch (err) {
      setProblem(err instanceof Error ? err.message : t('v2.plates.exportFailed'));
    } finally {
      setExporting(false);
    }
  }

  return (
    <>
      <div className="v2-pl__card v2-pl__card--tight">
        <div className="v2-pl__filters">
          <label className="v2-pl__field">
            {t('v2.plates.mDay')}
            <input
              type="date"
              className="v2-pl__input"
              value={day}
              onChange={(e) => setDay(e.target.value)}
            />
          </label>

          <label className="v2-pl__field v2-pl__field--grow">
            {t('v2.plates.mSearch')}
            <input
              className="v2-pl__input"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder={t('v2.plates.mSearchPh')}
            />
          </label>

          <label className="v2-pl__field">
            {t('v2.plates.colGate')}
            <select
              className="v2-pl__input v2-pl__select"
              value={gate}
              onChange={(e) => setGate(e.target.value)}
            >
              <option value="">{t('v2.plates.allGates')}</option>
              {gates.map((row) => (
                <option key={row.gate} value={String(row.gate)}>{row.name}</option>
              ))}
            </select>
          </label>

          {/* Admin only, and audited before the file is built. A guard reads
              the gate log; taking a copy of it away is a different act. */}
          {isAdmin && (
            <button
              type="button"
              className="v2-pl__btn v2-pl__btn--fill"
              onClick={() => { void download(); }}
              disabled={exporting}
            >
              {t(exporting ? 'v2.plates.preparing' : 'v2.plates.exportDay')}
            </button>
          )}
        </div>

        {problem && <div className="v2-pl__problem" style={{ marginTop: 10 }}>{problem}</div>}

        {/* Which numbers the filters moved and which they did not. Without
            this line a filtered visit list beside an unfiltered chart reads
            as an arithmetic error. */}
        <div className="v2-pl__dayline">
          {day
            ? t('v2.plates.dayPast', { date: formatShortDate(day, language) })
            : t('v2.plates.dayToday')}
          {filtering && ` ${t('v2.plates.filtered', {
            inside: formatCount(insideShown.length, language),
            visits: formatCount(visitsShown.length, language),
          })}`}
        </div>
      </div>

      <div className="v2-pl__twocol">
        <div className="v2-pl__card">
          <div className="v2-pl__h">{t('v2.plates.traffic')}</div>
          <div className="v2-pl__sub">{t('v2.plates.trafficNote')}</div>
          {hours.length === 0 ? (
            <div className="v2-pl__empty">{notReading ?? t('v2.plates.trafficNone')}</div>
          ) : (
            <>
              <TrafficBars hours={hours} exits={exitsSeen} />
              {!exitsSeen && (
                <div className="v2-pl__muted" style={{ marginTop: 8 }}>
                  {t('v2.plates.trafficNoExit')}
                </div>
              )}
            </>
          )}
        </div>

        <div className="v2-pl__card">
          <div className="v2-pl__h">{t('v2.plates.gateByGate')}</div>
          <div className="v2-pl__sub" style={{ marginBottom: 8 }}>
            {t('v2.plates.gateByGateNote')}
          </div>

          {gates.length === 0 && (
            <div className="v2-pl__empty">{notReading ?? t('v2.plates.gatesNone')}</div>
          )}

          {gatesShown.map((row) => (
            <div key={row.gate} className="v2-pl__gate">
              <span>{row.name}</span>
              <span><b>{figure(row.entered)}</b> <small>{t('v2.plates.mIn')}</small></span>
              {/* Absent, not zero. With no exit camera nobody is seen leaving
                  and there is nothing to pair against. */}
              <span><b>{figure(row.left)}</b> <small>{t('v2.plates.mOut')}</small></span>
              <span className="v2-pl__gate-inside">
                <b>{figure(row.inside)}</b> {t('v2.plates.mInside')}
              </span>
              {!row.pairingAvailable && (
                <span className="v2-pl__gate-note">{t('v2.plates.gateNoExit')}</span>
              )}
            </div>
          ))}

          {gatesShown.length > 1 && (
            <div className="v2-pl__gate v2-pl__gate--total">
              <span>{t('v2.plates.allGates')}</span>
              <span><b>{figure(totals.entered)}</b> <small>{t('v2.plates.mIn')}</small></span>
              <span><b>{figure(totals.left)}</b> <small>{t('v2.plates.mOut')}</small></span>
              <span className="v2-pl__gate-inside">
                <b>{figure(totals.inside)}</b> {t('v2.plates.mInside')}
              </span>
            </div>
          )}
        </div>
      </div>

      <div className="v2-pl__card">
        <div className="v2-pl__h">
          {t('v2.plates.tInside')}
          {' '}<small>· {formatCount(insideShown.length, language)}</small>
        </div>
        <div className="v2-pl__sub v2-pl__sub--tight">{t('v2.plates.insideNote')}</div>

        <LoadError error={insideError} onRetry={reloadInside} />

        {/* With no exit camera nobody is ever *seen* leaving, so this list is
            every car that came in — an over-count, and said so in words above
            the rows rather than withheld.

            It used to be withheld entirely, which was the wrong call. On a
            single-camera gate — what every deployment starts as — that left a
            page with nine recorded cars and nothing on it. An over-count
            labelled as one is honest; an empty page is not more honest for
            being emptier. The *number* on the Live tile is still absent,
            because a tile has nowhere to carry the caveat. */}
        {summary !== null && !paired && insideShown.length > 0 && (
          <div className="v2-pl__notice" style={{ margin: '6px 0' }}>
            {t('v2.plates.insideNoExitCam')}
          </div>
        )}

        {insideShown.map((visit) => (
          <VisitRow
            key={`${visit.plate}-${visit.entered.utc}`}
            visit={visit}
            gateName={gateName}
            onGone={reloadInside}
          />
        ))}

        {insideShown.length === 0 && !insideError && (
          <div className="v2-pl__empty">
            {filtering
              ? t('v2.plates.insideNoneMatch')
              : notReading ?? (summary === null ? '' : t(paired
                ? 'v2.plates.insideNoneNow' : 'v2.plates.insideNoneCameIn'))}
          </div>
        )}

        {filtering && inside.length > 0 && (
          <div className="v2-pl__muted" style={{ marginTop: 10 }}>
            {t('v2.plates.insideShown', {
              n: formatCount(insideShown.length, language),
              m: formatCount(inside.length, language),
            })}
          </div>
        )}
      </div>

      <div className="v2-pl__card">
        <div className="v2-pl__h">{t('v2.plates.visitsT')}</div>
        <div className="v2-pl__sub v2-pl__sub--tight">{t('v2.plates.visitsNote')}</div>

        {visitsShown.map((visit) => (
          <VisitRow
            key={`${visit.plate}-${visit.entered.utc}`}
            visit={visit}
            gateName={gateName}
          />
        ))}

        {visitsShown.length === 0 && (
          <div className="v2-pl__empty">
            {filtering
              ? t('v2.plates.visitsNoneMatch')
              : notReading ?? t('v2.plates.visitsNoneDay')}
          </div>
        )}
      </div>
    </>
  );
}
