/** Settings › What was sent: the whole delivery history (spec 029, P14-FR-860..864).
 *
 *  Day groups at the school's calendar, outcome and recipient filters with the
 *  engine's own counts, "Show 20 more · N left" from the engine's total, and -
 *  for an administrator only - select, delete and clear with Undo. The server
 *  refuses a non-administrator's delete whatever this page draws.
 *
 *  Nothing here is counted in the browser: "N left" is the engine's `total`
 *  minus the rows shown, and every pill count is the engine's.
 *  Deleting hides rows (the engine audits it first); Undo brings them back
 *  while the toast is up. The courier's words stay on a failed row. */

import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { useAccount } from '@/app/AuthContext';
import { useLanguage } from '@/app/LanguageContext';
import { useToast } from '@/app/ToastContext';
import { useAsync } from '@/app/useAsync';
import { Card, Empty, LoadError, Select } from '@/components/ui';
import { DeliveryRowView, dayLabel, siteDayKey } from '@/components/DeliveryRowView';
import { PageHead } from '@/components/v2/PageHead';
import {
  clearDeliveries,
  deleteDeliveries,
  getDeliveries,
  restoreDeliveries,
} from '@/services/api';
import type { DeliveryLog, DeliveryOutcome, DeliveryRow } from '@/services/wire';

const PAGE = 20;
const UNDO_MS = 8000;
const OUTCOMES: readonly DeliveryOutcome[] = ['sent', 'failed', 'skipped', 'queued'];

const why = (error: unknown): string => (error instanceof Error ? error.message : String(error));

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

  // The newest page plus whatever "Show more" appended. Deduplicated by id: a
  // delete moves older rows up into the newest page, and a row must not show twice.
  const rows = useMemo(() => {
    const seen = new Set<string>();
    return [...(log?.rows ?? []), ...extra].filter((r) => !seen.has(r.id) && !!seen.add(r.id));
  }, [log, extra]);

  const total = log?.total ?? 0;
  const left = Math.max(0, total - rows.length);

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

  // Who can be chosen: the engine's list, plus whoever is chosen now.
  const people = log?.recipients ?? [];
  const nameOf = (id: string) =>
    id === '-' ? t('v2.sent.noRecipient')
      : people.find((p) => p.id === id)?.name ?? id;
  const recipientOptions = useMemo(() => {
    const ids = people.map((p) => p.id ?? '-');
    if (recipient && !ids.includes(recipient)) ids.push(recipient);
    return ['', ...ids];
  }, [people, recipient]);

  const groups = useMemo(() => {
    const out: { key: string; label: string; rows: DeliveryRow[] }[] = [];
    for (const row of rows) {
      const key = siteDayKey(row.at);
      const last = out[out.length - 1];
      if (last && last.key === key) last.rows.push(row);
      else out.push({
        key,
        label: dayLabel(row.at, language, {
          today: t('v2.sent.today'), yesterday: t('v2.sent.yesterday'),
        }),
        rows: [row],
      });
    }
    return out;
    // `t` changes with the language only.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [rows, language]);

  const selectable = rows.filter((r) => r.outcome !== 'queued').map((r) => r.id);
  const allShown = selectable.length > 0 && selectable.every((id) => selected.has(id));
  const toggle = (id: string) =>
    setSelected((had) => {
      const next = new Set(had);
      if (!next.delete(id)) next.add(id);
      return next;
    });

  const lead = recipient
    ? t('v2.sent.leadPlain')
    : everything === 1 ? t('v2.sent.leadOne')
    : everything > 1 ? t('v2.sent.lead', { n: everything })
    : t('v2.sent.leadPlain');

  const outcomeLabel = (o: DeliveryOutcome) => t(`settings.alerts.outcome.${o}` as const);
  const unreadable = log && !log.available;
  const empty = log?.available && total === 0;

  return (
    <div className="v2-sent">
      <Link to="/settings" className="sent-back">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor"
          strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"
          style={{ transform: language === 'ar' ? 'scaleX(-1)' : undefined }}>
          <path d="M19 12H5M11 6l-6 6 6 6" />
        </svg>
        {t('v2.sent.back')}
      </Link>
      <PageHead title={t('v2.sent.title')} lead={lead} />

      <LoadError error={head.error} onRetry={head.reload} />
      {problem && <div className="sent-notice" role="alert">{problem}</div>}

      <Card tight>
        <div className="sent-bar">
          <div className="sent-seg" role="group" aria-label={t('v2.sent.outcome')}>
            <SegButton on={outcome === ''} onClick={() => setOutcome('')}
              label={t('v2.sent.all')} count={everything} />
            {OUTCOMES.map((o) => {
              const n = counts[o] ?? 0;
              if (n === 0 && outcome !== o) return null;
              return (
                <SegButton key={o} on={outcome === o} onClick={() => setOutcome(o)}
                  label={outcomeLabel(o)} count={n} />
              );
            })}
          </div>
          <span aria-label={t('v2.sent.recipient')}>
            <Select
              value={recipient}
              onChange={setRecipient}
              options={recipientOptions}
              label={(id) => (id === '' ? t('v2.sent.allRecipients') : nameOf(id))}
            />
          </span>
          <span className="sent-spacer" />
          {admin && selected.size > 0 && (
            <>
              <b className="sent-count">
                {selected.size === 1 ? t('v2.sent.selOne') : t('v2.sent.selMany', { n: selected.size })}
              </b>
              <button type="button" className="linkbtn linkbtn--muted"
                onClick={() => setSelected(new Set())}>
                {t('v2.sent.clearSel')}
              </button>
              <button type="button" className="sent-danger" disabled={busy}
                onClick={() => void removeSelected()}>
                {t('v2.sent.delete')}
              </button>
            </>
          )}
          {admin && selected.size === 0 && !empty && !anyFilter && selectable.length > 0 && (
            <button type="button" className="sent-clear" onClick={() => setConfirming(true)}>
              {t('v2.sent.clearAll')}
            </button>
          )}
        </div>

        {admin && confirming && (
          <div className="sent-confirm" role="alertdialog" aria-label={t('v2.sent.clearAll')}>
            <span>
              {t('v2.sent.clearQ', { n: everything - (counts.queued ?? 0) })} {t('v2.sent.clearKeeps')}
            </span>
            <span className="sent-spacer" />
            <button type="button" className="linkbtn linkbtn--muted" onClick={() => setConfirming(false)}>
              {t('v2.sent.cancel')}
            </button>
            <button type="button" className="sent-danger sent-danger--solid" disabled={busy}
              onClick={() => void clearAll()}>
              {t('v2.sent.clearYes')}
            </button>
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
          <div className="sent-selectall">
            <button type="button" role="checkbox" aria-checked={allShown}
              className={`sent-check${allShown ? ' sent-check--on' : ''}`}
              aria-label={t('v2.sent.selectShown')}
              onClick={() => setSelected(allShown ? new Set() : new Set(selectable))}>
              {allShown && (
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor"
                  strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                  <path d="M5 12.5l4.5 4.5L19 7.5" />
                </svg>
              )}
            </button>
            <span>{t('v2.sent.selectShown')}</span>
          </div>
        )}

        {groups.map((g) => (
          <section key={g.key}>
            <div className="sent-day">
              <b>{g.label}</b>
              <span>
                {g.rows.length === 1 ? t('v2.sent.dayOne') : t('v2.sent.dayMany', { n: g.rows.length })}
              </span>
            </div>
            {g.rows.map((row) => (
              <DeliveryRowView
                key={row.id}
                row={row}
                variant="page"
                select={admin ? { on: selected.has(row.id), onToggle: () => toggle(row.id) } : undefined}
              />
            ))}
          </section>
        ))}

        {left > 0 && (
          <div className="sent-more">
            <button type="button" className="linkbtn" disabled={loadingMore}
              onClick={() => void showMore()}>
              {loadingMore ? t('v2.sent.loadingMore')
                : t('v2.sent.more', { n: Math.min(PAGE, left), m: left })}
            </button>
          </div>
        )}
      </Card>

      <div className="sent-foot">
        {log?.keepDays ? <span>{t('v2.sent.keep', { days: log.keepDays })}</span> : <span />}
        <button type="button" className="linkbtn" onClick={refresh}>{t('v2.sent.refresh')}</button>
      </div>
    </div>
  );
}

function SegButton({ on, onClick, label, count }: {
  on: boolean; onClick: () => void; label: string; count: number;
}) {
  return (
    <button type="button" className={`sent-seg__btn${on ? ' sent-seg__btn--on' : ''}`}
      aria-pressed={on} onClick={onClick}>
      {label} <span>{count}</span>
    </button>
  );
}
