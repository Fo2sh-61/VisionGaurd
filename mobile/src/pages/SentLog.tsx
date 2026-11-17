/** Settings > What was sent, on a phone (spec 030 slice 3; console: spec 029).
 *
 *  The whole delivery history: day groups at the site's calendar, outcome and
 *  recipient filters with the engine's own counts, "Show 20 more" from the
 *  engine's total, and - for an administrator only - select, delete and clear
 *  with Undo. The server refuses a non-administrator's delete whatever this
 *  page draws.
 *
 *  Nothing is counted here: "N left" is the engine's total minus the rows
 *  shown, and every pill count is the engine's. Deleting hides rows (the
 *  engine audits it first); Undo brings back exactly the ones it hid. The
 *  courier's words stay on a failed row. The back header names the page. */

import { useCallback, useEffect, useMemo, useState } from 'react';
import { useAccount } from '@/app/AuthContext';
import { useLanguage } from '@/app/LanguageContext';
import {
  OUTCOMES, PAGE, UNDO_MS, dayLabel, dedupeById, groupByDay, leftOf, recipientName,
  recipientOptions as optionsFor, selectable as selectableIds, sentLead, visibleOutcomes,
} from '@/app/sentView';
import { useToast } from '@/app/ToastContext';
import { useAsync } from '@/app/useAsync';
import { SentRow, TickIcon, why } from '@/components/AlertSettings';
import { Empty, Field, LoadError, Select } from '@/components/ui';
import {
  clearDeliveries,
  deleteDeliveries,
  getDeliveries,
  restoreDeliveries,
} from '@/services/api';
import type { DeliveryLog, DeliveryOutcome, DeliveryRow } from '@/services/wire';
import '@/styles/settings.css';

export function SentLog() {
  const { language, t } = useLanguage();
  // A hint for what to draw. The engine refuses a non-administrator's delete.
  const admin = useAccount().role === 'admin';
  const toast = useToast();

  const [outcome, setOutcome] = useState<DeliveryOutcome | ''>('');
  const [recipient, setRecipient] = useState('');
  const [version, setVersion] = useState(0);
  const [extra, setExtra] = useState<DeliveryRow[]>([]);
  const [loadingMore, setLoadingMore] = useState(false);
  const [selected, setSelected] = useState<ReadonlySet<string>>(new Set());
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  const head = useAsync<DeliveryLog | null>(
    () => getDeliveries(PAGE, { outcome, recipient }),
    [outcome, recipient, version],
    null,
  );
  const log = head.data;

  const rows = useMemo(() => dedupeById([...(log?.rows ?? []), ...extra]), [log, extra]);
  const total = log?.total ?? 0;
  const left = leftOf(total, rows.length);

  // A different view starts again from the newest page, with nothing chosen.
  useEffect(() => {
    setExtra([]);
    setSelected(new Set());
    setConfirming(false);
  }, [outcome, recipient]);

  const refresh = useCallback(() => {
    setExtra([]);
    setVersion((v) => v + 1);
  }, []);

  async function showMore() {
    setLoadingMore(true);
    setProblem(null);
    try {
      const next = await getDeliveries(PAGE, { outcome, recipient, offset: rows.length });
      setExtra((had) => [...had, ...next.rows]);
    } catch (error) {
      setProblem(t('v2.sent.actionFailed', { error: why(error) }));
    } finally {
      setLoadingMore(false);
    }
  }

  async function undo(ids: string[]) {
    setProblem(null);
    try {
      await restoreDeliveries(ids);
      toast.show(t('v2.sent.restored'));
    } catch (error) {
      setProblem(t('v2.sent.actionFailed', { error: why(error) }));
    }
    refresh();
  }

  /** After a delete: what the engine says it hid, with an Undo for exactly that. */
  function deleted(ids: string[]) {
    if (ids.length === 0) {
      setProblem(t('v2.sent.delNone'));
    } else {
      toast.show(
        ids.length === 1 ? t('v2.sent.delOne') : t('v2.sent.delMany', { n: ids.length }),
        'good',
        { ms: UNDO_MS, action: { label: t('v2.sent.undo'), onAction: () => void undo(ids) } },
      );
    }
    setSelected(new Set());
    setConfirming(false);
    refresh();
  }

  async function removeSelected() {
    setBusy(true);
    setProblem(null);
    try {
      deleted((await deleteDeliveries([...selected])).deleted);
    } catch (error) {
      setProblem(t('v2.sent.actionFailed', { error: why(error) }));
    } finally {
      setBusy(false);
    }
  }

  async function clearAll() {
    setBusy(true);
    setProblem(null);
    try {
      deleted((await clearDeliveries()).deleted);
    } catch (error) {
      setProblem(t('v2.sent.actionFailed', { error: why(error) }));
    } finally {
      setBusy(false);
    }
  }

  // ---- the view ----

  const counts = log?.outcomes ?? {};
  const everything = OUTCOMES.reduce((sum, o) => sum + (counts[o] ?? 0), 0);
  const anyFilter = outcome !== '' || recipient !== '';

  const people = log?.recipients ?? [];
  const nameOf = (id: string) => recipientName(people, id, t('v2.sent.noRecipient'));
  const recipientChoices = useMemo(() => optionsFor(people, recipient), [people, recipient]);

  const groups = useMemo(
    () => groupByDay(rows, (row) => dayLabel(row.at, language, {
      today: t('v2.sent.today'), yesterday: t('v2.sent.yesterday'),
    })),
    // `t` changes with the language only.
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [rows, language],
  );

  const selectable = selectableIds(rows);
  const allShown = selectable.length > 0 && selectable.every((id) => selected.has(id));
  const toggle = (id: string) =>
    setSelected((had) => {
      const next = new Set(had);
      if (!next.delete(id)) next.add(id);
      return next;
    });

  const leadRule = sentLead(recipient, everything);
  const lead = leadRule.n === undefined ? t(leadRule.key) : t(leadRule.key, { n: leadRule.n });

  const unreadable = log && !log.available;
  const empty = log?.available && total === 0;

  return (
    <div className="set-page">
      <p className="plead">{lead}</p>

      <LoadError error={head.error} onRetry={head.reload} />
      {problem && <div className="set-err" role="alert">{problem}</div>}

      <section className="pcard set-card">
        <div className="set-pills" role="group" aria-label={t('v2.sent.outcome')}>
          <button type="button" className={`set-pill${outcome === '' ? ' set-pill--on' : ''}`}
            aria-pressed={outcome === ''} onClick={() => setOutcome('')}>
            {t('v2.sent.all')} <span>{everything}</span>
          </button>
          {visibleOutcomes(counts, outcome).map((o) => (
            <button key={o} type="button" className={`set-pill${outcome === o ? ' set-pill--on' : ''}`}
              aria-pressed={outcome === o} onClick={() => setOutcome(o)}>
              {t(`settings.alerts.outcome.${o}` as const)} <span>{counts[o] ?? 0}</span>
            </button>
          ))}
        </div>

        <Field label={t('v2.sent.recipient')}>
          <Select
            value={recipient}
            onChange={setRecipient}
            options={recipientChoices}
            label={(id) => (id === '' ? t('v2.sent.allRecipients') : nameOf(id))}
          />
        </Field>

        {admin && selected.size > 0 && (
          <div className="set-bar">
            <b>{selected.size === 1 ? t('v2.sent.selOne') : t('v2.sent.selMany', { n: selected.size })}</b>
            <button type="button" className="linkbtn linkbtn--quiet" onClick={() => setSelected(new Set())}>
              {t('v2.sent.clearSel')}
            </button>
            <button type="button" className="set-danger" disabled={busy} onClick={() => void removeSelected()}>
              {t('v2.sent.delete')}
            </button>
          </div>
        )}
        {admin && selected.size === 0 && !empty && !anyFilter && selectable.length > 0 && (
          <div className="set-bar">
            <button type="button" className="linkbtn linkbtn--danger" onClick={() => setConfirming(true)}>
              {t('v2.sent.clearAll')}
            </button>
          </div>
        )}

        {admin && confirming && (
          <div className="set-confirm" role="alertdialog" aria-label={t('v2.sent.clearAll')}>
            <span>
              {t('v2.sent.clearQ', { n: everything - (counts.queued ?? 0) })} {t('v2.sent.clearKeeps')}
            </span>
            <div className="set-confirm__acts">
              <button type="button" className="linkbtn linkbtn--quiet" onClick={() => setConfirming(false)}>
                {t('v2.sent.cancel')}
              </button>
              <button type="button" className="set-danger set-danger--solid" disabled={busy}
                onClick={() => void clearAll()}>
                {t('v2.sent.clearYes')}
              </button>
            </div>
          </div>
        )}

        {unreadable && (
          <Empty>{t('settings.alerts.logUnavailable', { reason: log.reason ?? '' })}</Empty>
        )}
        {head.loading && !log && <Empty>…</Empty>}
        {log?.available && empty && (
          <Empty>{anyFilter ? t('v2.sent.noMatch') : t('v2.sent.empty')}</Empty>
        )}

        {admin && log?.available && selectable.length > 0 && (
          <button type="button" role="checkbox" aria-checked={allShown}
            className="set-selectall"
            onClick={() => setSelected(allShown ? new Set() : new Set(selectable))}>
            <span className={`set-check__box${allShown ? ' set-check__box--on' : ''}`}>
              {allShown && <TickIcon />}
            </span>
            <span>{t('v2.sent.selectShown')}</span>
          </button>
        )}

        {groups.map((g) => (
          <section key={g.key}>
            <div className="set-day">
              <b>{g.label}</b>
              <span>
                {g.rows.length === 1 ? t('v2.sent.dayOne') : t('v2.sent.dayMany', { n: g.rows.length })}
              </span>
            </div>
            {g.rows.map((row) => (
              <SentRow
                key={row.id}
                row={row}
                variant="page"
                select={admin ? { on: selected.has(row.id), onToggle: () => toggle(row.id) } : undefined}
              />
            ))}
          </section>
        ))}

        {left > 0 && (
          <div className="set-more">
            <button type="button" className="linkbtn" disabled={loadingMore} onClick={() => void showMore()}>
              {loadingMore ? t('v2.sent.loadingMore')
                : t('v2.sent.more', { n: Math.min(PAGE, left), m: left })}
            </button>
          </div>
        )}
      </section>

      <div className="set-foot">
        {log?.keepDays ? <span>{t('v2.sent.keep', { days: log.keepDays })}</span> : <span />}
        <button type="button" className="linkbtn" onClick={refresh}>{t('v2.sent.refresh')}</button>
      </div>
    </div>
  );
}
