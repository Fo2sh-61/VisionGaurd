/** One line of the delivery log (spec 029), drawn the same way on the Settings
 *  card and on the What was sent page, so the two can never disagree.
 *
 *  Every fact is the engine's: the kind, channel, recipient, outcome, reason
 *  and attempts. The courier's own words stay on a failed message
 *  (P14-FR-864), through the existing `settings.alerts.courierSaid` wording.
 *  Days are the SCHOOL's, read from the offset the engine sent on each instant;
 *  the browser's own clock and time zone are never asked. */

import { useLanguage } from '@/app/LanguageContext';
import { Badge } from '@/components/ui';
import type { Language } from '@/i18n';
import { formatEventTime, formatTime } from '@/services/format';
import type { Tone } from '@/types';
import type { DeliveryRow, Instant } from '@/services/wire';

const OUTCOME_TONE: Record<DeliveryRow['outcome'], Tone> = {
  sent: 'good',
  failed: 'bad',
  skipped: 'warn',
  queued: 'neutral',
};

export const outcomeTone = (outcome: DeliveryRow['outcome']): Tone => OUTCOME_TONE[outcome];

/** The wall clock at the school for an instant, as a UTC-read Date. */
function siteLocal(instant: Instant): Date {
  return new Date(new Date(instant.utc).getTime() + instant.tzOffsetMinutes * 60_000);
}

const pad = (n: number) => String(n).padStart(2, '0');
const keyOf = (d: Date) => `${d.getUTCFullYear()}-${pad(d.getUTCMonth() + 1)}-${pad(d.getUTCDate())}`;

/** "2026-11-10": the school's calendar day of this instant. */
export const siteDayKey = (instant: Instant): string => keyOf(siteLocal(instant));

/** The school's today and yesterday, from the offset on this instant. */
function siteToday(instant: Instant): { today: string; yesterday: string } {
  const now = Date.now() + instant.tzOffsetMinutes * 60_000;
  return { today: keyOf(new Date(now)), yesterday: keyOf(new Date(now - 86_400_000)) };
}

const dayFormats = new Map<string, Intl.DateTimeFormat>();

/** The heading of a day group: Today, Yesterday, or "Tuesday, 10 Nov". */
export function dayLabel(
  instant: Instant,
  language: Language,
  words: { today: string; yesterday: string },
): string {
  const key = siteDayKey(instant);
  const { today, yesterday } = siteToday(instant);
  if (key === today) return words.today;
  if (key === yesterday) return words.yesterday;
  let f = dayFormats.get(language);
  if (!f) {
    f = new Intl.DateTimeFormat(language === 'ar' ? 'ar-EG-u-nu-latn' : 'en-GB', {
      weekday: 'long', day: 'numeric', month: 'short', timeZone: 'UTC',
    });
    dayFormats.set(language, f);
  }
  return f.format(siteLocal(instant));
}

export function DeliveryRowView({
  row,
  variant,
  onDelete,
  select,
}: {
  row: DeliveryRow;
  /** `card`: the Settings card, full date. `page`: inside a day group, time only. */
  variant: 'card' | 'page';
  /** Administrators only: a trash button on a card row. */
  onDelete?: (row: DeliveryRow) => void;
  /** Administrators only, on the page: the row's checkbox. */
  select?: { on: boolean; onToggle: () => void } | 'blank';
}) {
  const { language, t } = useLanguage();
  const kind = t(`settings.alerts.kind.${row.kind}` as const);
  const channel = row.channel ? t(`settings.alerts.channel.${row.channel}` as const) : '—';
  const when = variant === 'card' ? formatEventTime(row.at, language) : formatTime(row.at, language);

  const body = (
    <div className="sent-row__body">
      <div className="sent-row__title">
        {kind} · {channel}
        {row.recipientName ? ` · ${row.recipientName}` : ''}
      </div>
      {row.reason && (
        <div className="sent-row__sub">{t(`settings.alerts.reason.${row.reason}` as const)}</div>
      )}
      {row.providerReason && (
        <div className="sent-row__sub">
          {t('settings.alerts.courierSaid', { words: row.providerReason })}
        </div>
      )}
      {row.attempts > 1 && (
        <div className="sent-row__tries">{t('settings.alerts.attempts', { count: row.attempts })}</div>
      )}
    </div>
  );
  const badge = (
    <Badge tone={OUTCOME_TONE[row.outcome]}>{t(`settings.alerts.outcome.${row.outcome}` as const)}</Badge>
  );

  if (variant === 'card') {
    return (
      <div className="sent-row sent-row--card">
        <span className="sent-row__time">{when}</span>
        {body}
        {badge}
        {onDelete && row.outcome !== 'queued' ? (
          <button
            type="button"
            className="sent-trash"
            aria-label={t('v2.sent.deleteRow')}
            title={t('v2.sent.deleteRow')}
            onClick={() => onDelete(row)}
          >
            <TrashIcon />
          </button>
        ) : (
          onDelete && <span />
        )}
      </div>
    );
  }

  return (
    <div
      className={`sent-row sent-row--page${select && select !== 'blank' && select.on ? ' sent-row--on' : ''}`}
    >
      {select === 'blank' ? (
        <span />
      ) : (
        select && (
          // A message a courier still holds cannot be deleted, so it has no box.
          row.outcome === 'queued' ? (
            <span />
          ) : (
            <button
              type="button"
              role="checkbox"
              aria-checked={select.on}
              aria-label={t('v2.sent.selectRow')}
              className={`sent-check${select.on ? ' sent-check--on' : ''}`}
              onClick={select.onToggle}
            >
              {select.on && <TickIcon />}
            </button>
          )
        )
      )}
      <span className="sent-row__time">{when}</span>
      {body}
      {badge}
    </div>
  );
}

export function TrashIcon() {
  return (
    <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor"
      strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M4 7h16M10 11v6M14 11v6M6 7l1 12a2 2 0 0 0 2 2h6a2 2 0 0 0 2-2l1-12M9 7V4h6v3" />
    </svg>
  );
}

function TickIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor"
      strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M5 12.5l4.5 4.5L19 7.5" />
    </svg>
  );
}
