/** Settings > Alerts on a phone (spec 013, rebuilt for spec 030 slice 3).
 *
 *  Three cards, and every control saves through the engine the moment it
 *  changes. Nothing here is local state pretending to be saved: a change is
 *  sent, the page re-reads what the engine now holds, and a failed save says
 *  so where it happened. Success is a toast; a failure stays on the page as a
 *  notice with its reason.
 *
 *  The facts are the console's: the same reads, the same wording, the same
 *  "what was sent" rules (`app/sentView.ts`). Only the markup is the phone's.
 *  The engine never sends a secret, only which variable is missing. */

import { useState, type ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { useAccount } from '@/app/AuthContext';
import { useLanguage } from '@/app/LanguageContext';
import { CARD_ROWS, UNDO_MS, cardFootShown, outcomeTone } from '@/app/sentView';
import { useToast } from '@/app/ToastContext';
import { useAsync } from '@/app/useAsync';
import { settingId, type SettingKey } from '@/app/settingsIndex';
import type { MessageKey } from '@/i18n/keys';
import { Badge, Empty, Field, Select, Toggle } from '@/components/ui';
import {
  addRecipient,
  deleteDeliveries,
  getAlertSettings,
  getDeliveries,
  removeRecipient,
  restoreDeliveries,
  sendTestAlert,
  updateAlertRule,
  updateRecipient,
} from '@/services/api';
import { formatDayMonthYear, formatEventTime, formatTime } from '@/services/format';
import type {
  AlertChannel,
  AlertKind,
  AlertLanguage,
  AlertRule,
  AlertRuleUpdate,
  AlertSettings,
  DeliveryLog,
  DeliveryRow,
  Recipient,
  ReportStatus,
} from '@/services/wire';
import '@/styles/settings.css';

/** The channels, in the order the rows draw them: Phone (the app and a
 *  notification on a registered phone) and Email. */
const CHANNELS: readonly AlertChannel[] = ['push', 'email'];
/** Whether a channel is on for a rule. Phone reads the push switch alone: it is
 *  the one the courier and Account's "My notifications" obey, so what Settings
 *  shows is what is sent. */
function phoneOn(rule: AlertRule, channel: AlertChannel): boolean {
  return rule[channel];
}

const LANGS: readonly AlertLanguage[] = ['en', 'ar'];
/** The design's alert rows, in its order. A row with a `kind` is a rule the
 *  engine really runs; a row with an `arrives` note is not built yet, so it
 *  shows no switch that would look like it works. */
const ROW_PLAN: readonly {
  id: string;
  /** Its row in the settings table (app/settingsIndex.ts). */
  anchor: SettingKey;
  kind?: AlertKind;
  name: MessageKey;
  sub: MessageKey;
  arrives?: MessageKey;
  /** A line the rule must carry: it has not been checked on a real room. */
  untested?: MessageKey;
}[] = [
  { id: 'alone', anchor: 'alert-alone', kind: 'roomAlone', name: 'v2.settings.ruleAlone', sub: 'v2.settings.ruleAloneSub', untested: 'v2.rooms.untested' },
  { id: 'unconf', anchor: 'alert-unconfirmed', kind: 'roomUnconfirmed', name: 'v2.settings.ruleUnconf', sub: 'v2.settings.ruleUnconfSub' },
  { id: 'ratio', anchor: 'alert-ratio', kind: 'roomRatio', name: 'v2.settings.ruleRatio', sub: 'v2.settings.ruleRatioSub' },
  { id: 'danger', anchor: 'alert-danger', kind: 'intrusion', name: 'v2.settings.ruleDanger', sub: 'v2.settings.ruleDangerSub' },
  // The unknown-adult alarm waits for the owner's adult-or-child model: it is
  // a slot with no switch, and says so.
  { id: 'unknown', anchor: 'alert-unknown', name: 'v2.settings.ruleUnknown', sub: 'v2.settings.ruleUnknownSub', arrives: 'v2.settings.ruleUnknownOff' },
  { id: 'notauth', anchor: 'alert-notauth', kind: 'pickupNotAllowed', name: 'v2.settings.ruleNotauth', sub: 'v2.settings.ruleNotauthSub' },
  { id: 'pkunsure', anchor: 'alert-pkunsure', kind: 'pickupNotSure', name: 'v2.settings.rulePkunsure', sub: 'v2.settings.rulePkunsureSub' },
  { id: 'camera', anchor: 'alert-camera', kind: 'camera', name: 'v2.settings.ruleCamera', sub: 'v2.settings.ruleCameraSub' },
  // The engine's daily attendance message is the design's "Daily report".
  { id: 'report', anchor: 'alert-attendance', kind: 'attendance', name: 'settings.alerts.kind.attendance', sub: 'settings.alerts.kind.attendance.sub' },
  // "Report ready": the note with a link when the daily or weekly report is ready.
  { id: 'reportReady', anchor: 'alert-report-ready', kind: 'report', name: 'v2.report.alertName', sub: 'v2.report.alertSub' },
];

export function why(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}

/** A stated fact in amber, for what cannot be done and why. */
export function Notice({ children }: { children: ReactNode }) {
  return <div className="set-notice" role="status">{children}</div>;
}

function Chip({ on, label, disabled, onClick }: {
  on: boolean; label: string; disabled: boolean; onClick: () => void;
}) {
  return (
    <button
      type="button"
      className={`chip-btn ${on ? 'chip-btn--on' : 'chip-btn--off'}`}
      aria-pressed={on}
      disabled={disabled}
      onClick={onClick}
    >
      {label}
    </button>
  );
}

export function TrashIcon() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor"
      strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M4 7h16M10 11v6M14 11v6M6 7l1 12a2 2 0 0 0 2 2h6a2 2 0 0 0 2-2l1-12M9 7V4h6v3" />
    </svg>
  );
}

export function TickIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor"
      strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M5 12.5l4.5 4.5L19 7.5" />
    </svg>
  );
}

/** One line of the delivery log, the same facts in the same order on the
 *  Settings card and on the What was sent page: kind, channel, recipient;
 *  the reason; the courier's own words on a failure; the tries. */
export function SentRow({ row, variant, onDelete, select }: {
  row: DeliveryRow;
  /** `card`: full date. `page`: inside a day group, time only. */
  variant: 'card' | 'page';
  /** Administrators only: the trash button on a card row. */
  onDelete?: (row: DeliveryRow) => void;
  /** Administrators only, on the page: the row's checkbox. */
  select?: { on: boolean; onToggle: () => void };
}) {
  const { language, t } = useLanguage();
  const kind = t(`settings.alerts.kind.${row.kind}` as const);
  const channel = row.channel ? t(`settings.alerts.channel.${row.channel}` as const) : '—';
  const when = variant === 'card' ? formatEventTime(row.at, language) : formatTime(row.at, language);
  // A message a courier still holds cannot be deleted or chosen.
  const held = row.outcome === 'queued';

  return (
    <div className={`set-row set-row--${variant}${select?.on ? ' set-row--on' : ''}`}>
      {select && (held ? <span className="set-check-gap" /> : (
        <button
          type="button"
          role="checkbox"
          aria-checked={select.on}
          aria-label={t('v2.sent.selectRow')}
          className="set-check"
          onClick={select.onToggle}
        >
          <span className={`set-check__box${select.on ? ' set-check__box--on' : ''}`}>
            {select.on && <TickIcon />}
          </span>
        </button>
      ))}
      <div className="set-row__main">
        <span className="set-time">{when}</span>
        <div className="set-row__title">
          {kind} · {channel}
          {row.recipientName ? ` · ${row.recipientName}` : ''}
        </div>
        {row.reason && (
          <div className="set-reason">{t(`settings.alerts.reason.${row.reason}` as const)}</div>
        )}
        {row.providerReason && (
          <div className="set-reason">
            {t('settings.alerts.courierSaid', { words: row.providerReason })}
          </div>
        )}
        {row.attempts > 1 && (
          <div className="set-tries">{t('settings.alerts.attempts', { count: row.attempts })}</div>
        )}
      </div>
      <Badge tone={outcomeTone(row.outcome)}>{t(`settings.alerts.outcome.${row.outcome}` as const)}</Badge>
      {onDelete && (held ? <span className="set-check-gap" /> : (
        <button
          type="button"
          className="set-trash"
          aria-label={t('v2.sent.deleteRow')}
          title={t('v2.sent.deleteRow')}
          onClick={() => onDelete(row)}
        >
          <TrashIcon />
        </button>
      ))}
    </div>
  );
}

export function AlertSettingsCards({ afterRules, afterRecipients }: {
  /** Drawn straight after the Alerts card (delivery rules). */
  afterRules?: ReactNode;
  /** Drawn straight after the Recipients card (the WhatsApp card). */
  afterRecipients?: ReactNode;
}) {
  const { language, t } = useLanguage();
  // A hint for what to show. The engine refuses a non-administrator's write.
  const admin = useAccount().role === 'admin';
  const toast = useToast();

  const settings = useAsync<AlertSettings | null>(
    () => (admin ? getAlertSettings() : Promise.resolve(null)), [admin], null);
  const log = useAsync<DeliveryLog | null>(
    () => (admin ? getDeliveries(CARD_ROWS) : Promise.resolve(null)), [admin], null, 10_000);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [testNote, setTestNote] = useState<Record<string, string>>({});
  const [draft, setDraft] = useState({
    channel: 'email' as AlertChannel,
    destination: '',
    name: '',
    language: 'en' as AlertLanguage,
  });

  const s = settings.data;
  const channelName = (c: AlertChannel) => t(`settings.alerts.channel.${c}` as const);

  /** Send one change; whatever happens, re-read what the engine now holds. */
  async function save(action: () => Promise<unknown>) {
    setSaveError(null);
    try {
      await action();
      toast.show(t('settings.alerts.saved'));
    } catch (error) {
      setSaveError(t('settings.alerts.saveFailed', { error: why(error) }));
    }
    settings.reload();
    log.reload();
  }

  function flip(rule: AlertRule, change: AlertRuleUpdate) {
    void save(() => updateAlertRule(rule.kind, change));
  }

  /** Phone is one channel: it shows in the app AND rings as a notification.
   *  Where the kind has an in-app switch (the report has none) both are
   *  written in the one change, so they never disagree. */
  function flipChannel(rule: AlertRule, channel: AlertChannel) {
    const change: AlertRuleUpdate = {};
    const next = !phoneOn(rule, channel);
    change[channel] = next;
    if (channel === 'push' && rule.inApp !== null) change.inApp = next;
    flip(rule, change);
  }

  async function test(person: Recipient) {
    setSaveError(null);
    try {
      const row = await sendTestAlert(person.id);
      setTestNote((notes) => ({
        ...notes,
        [person.id]:
          row.outcome === 'skipped' && row.reason
            ? t('settings.alerts.testSkipped', {
                reason: t(`settings.alerts.reason.${row.reason}` as const),
              })
            : t('settings.alerts.testQueued'),
      }));
    } catch (error) {
      setSaveError(t('settings.alerts.saveFailed', { error: why(error) }));
    }
    log.reload();
  }

  /** Hide one row from the history (administrator). The engine audits it
   *  first; Undo brings it back while the toast is up, and only for the ids
   *  the engine says it hid. */
  async function hideRow(row: DeliveryRow) {
    setSaveError(null);
    try {
      const { deleted } = await deleteDeliveries([row.id]);
      if (deleted.length > 0) {
        toast.show(t('v2.sent.delOne'), 'good', {
          ms: UNDO_MS,
          action: {
            label: t('v2.sent.undo'),
            onAction: () => {
              void restoreDeliveries(deleted)
                .then(() => toast.show(t('v2.sent.restored')))
                .catch((error: unknown) =>
                  setSaveError(t('v2.sent.actionFailed', { error: why(error) })))
                .finally(log.reload);
            },
          },
        });
      }
    } catch (error) {
      setSaveError(t('v2.sent.actionFailed', { error: why(error) }));
    }
    log.reload();
  }

  function reportLine(report: ReportStatus): string {
    const day = report.state === 'before_term' ? report.termFrom : report.termTo;
    return t(`settings.alerts.report.${report.state}` as const, {
      time: report.time,
      date: day ? formatDayMonthYear(day, language) : '',
    });
  }

  const l = log.data;

  return (
    <>
      <section className="pcard set-card" id={settingId('section-alerts')}>
        <div className="set-title">{t('v2.settings.alertsTitle')}</div>
        <div className="set-lead">{t('v2.settings.alertsLead')}</div>
        {!admin && <div className="set-note">{t('v2.health.alertsReadOnly')}</div>}
        {settings.error && (
          <Notice>{t('settings.alerts.unavailable', { reason: settings.error })}</Notice>
        )}
        {s?.sending === 'off' && <Notice>{t('settings.alerts.sendingOff')}</Notice>}
        {s?.sending === 'failed' && (
          <Notice>{t('settings.alerts.sendingFailed', { error: s.sendingError ?? '' })}</Notice>
        )}
        {saveError && <Notice>{saveError}</Notice>}

        {/* Only the rules this nursery uses. The engine still holds the knife,
            gate and station rules; they are not listed. */}
        {ROW_PLAN.map((plan) => {
          const rule = plan.kind ? s?.rules.find((r) => r.kind === plan.kind) : undefined;
          if (plan.kind && !rule) return null;
          return (
            <div key={plan.id} id={settingId(plan.anchor)} className="set-rule">
              <div className="set-name" style={plan.arrives ? { opacity: 0.7 } : undefined}>{t(plan.name)}</div>
              <div className="set-sub">{t(plan.sub, { minutes: s?.cameraOfflineMinutes ?? '' })}</div>
              {plan.untested && <div className="set-sub">{t(plan.untested)}</div>}
              {plan.arrives && (
                <div className="set-chips"><Badge tone="neutral">{t(plan.arrives)}</Badge></div>
              )}
              {rule && (
                <div className="set-chips">
                  {CHANNELS.map((channel) => (
                    <Chip
                      key={channel}
                      on={phoneOn(rule, channel)}
                      label={channelName(channel)}
                      disabled={!admin}
                      onClick={() => flipChannel(rule, channel)}
                    />
                  ))}
                </div>
              )}

              {rule?.kind === 'attendance' && s && <div className="set-sub">{reportLine(s.report)}</div>}

              {rule && s?.unreached
                .filter((u) => u.kind === rule.kind)
                .map((u) => (
                  <Notice key={u.channel}>
                    {t('settings.alerts.nobodyOnChannel', {
                      channel: channelName(u.channel),
                      kind: t(plan.name),
                    })}
                  </Notice>
                ))}
            </div>
          );
        })}
      </section>

      {afterRules}

      <section className="pcard set-card" id={settingId('section-recipients')}>
        <div className="set-title">{t('v2.settings.recipientsTitle')}</div>
        <div className="set-lead">{t('v2.settings.recipientsLead')}</div>

        {s?.channels.map((status) =>
          status.configured ? (
            <div key={status.channel} className="set-sub">
              {t('settings.alerts.providerReady', { channel: channelName(status.channel) })}
            </div>
          ) : (
            <Notice key={status.channel}>
              {t('settings.alerts.providerMissing', {
                variables: status.missing.join(', '),
                channel: channelName(status.channel),
              })}
            </Notice>
          ),
        )}
        {s && !s.consoleUrlSet && <div className="set-sub">{t('settings.alerts.noConsoleUrl')}</div>}

        {s && s.recipients.length === 0 && <Empty>{t('settings.alerts.none')}</Empty>}
        {s?.recipients.map((person) => (
          <div key={person.id} className="set-rcpt">
            <div className="set-rcpt__text">
              <div className="set-name">{person.name}</div>
              <div className="set-sub">
                {channelName(person.channel)} ·{' '}
                {/* A phone's destination is its registration id: noise to a
                    reader. The name already says whose phone it is. */}
                {person.channel === 'push'
                  ? t('settings.alerts.phoneRecipient')
                  : <bdi>{person.destination}</bdi>} ·{' '}
                {t(`settings.language.${person.language}` as const)}
              </div>
              {person.language === 'ar' && !s.arabicReviewed && (
                <div className="set-sub set-sub--warn">{t('settings.alerts.arabicUnreviewed')}</div>
              )}
              {testNote[person.id] && <div className="set-sub">{testNote[person.id]}</div>}
            </div>
            {admin ? (
              <div className="set-rcpt__acts">
                <button type="button" className="linkbtn" onClick={() => void test(person)}>
                  {t('settings.alerts.sendTest')}
                </button>
                <button
                  type="button"
                  className="linkbtn"
                  onClick={() => void save(() => removeRecipient(person.id))}
                >
                  {t('settings.alerts.remove')}
                </button>
                <Toggle
                  on={person.enabled}
                  label={person.name}
                  onToggle={() => void save(() => updateRecipient(person.id, { enabled: !person.enabled }))}
                />
              </div>
            ) : (
              <div className="set-rcpt__acts">
                <Badge tone={person.enabled ? 'good' : 'neutral'}>
                  {t(person.enabled ? 'settings.alerts.receiving' : 'settings.alerts.switchedOff')}
                </Badge>
              </div>
            )}
          </div>
        ))}

        {!admin && <div className="set-note">{t('v2.health.alertsReadOnly')}</div>}

        {admin && s && (
          <form
            className="set-form"
            onSubmit={(event) => {
              event.preventDefault();
              void save(async () => {
                await addRecipient(draft);
                setDraft((d) => ({ ...d, destination: '', name: '' }));
              });
            }}
          >
            <Field label={t('settings.alerts.field.destination')}>
              {/* An address reads left to right in every language. */}
              <input
                className="input set-input"
                dir="ltr"
                type="email"
                inputMode="email"
                autoCapitalize="off"
                value={draft.destination}
                placeholder={t('v2.health.emailPlaceholder')}
                onChange={(e) => setDraft((d) => ({ ...d, destination: e.target.value }))}
              />
            </Field>
            <Field label={t('settings.alerts.field.name')}>
              <input
                className="input set-input"
                value={draft.name}
                onChange={(e) => setDraft((d) => ({ ...d, name: e.target.value }))}
              />
            </Field>
            <Field label={t('settings.alerts.field.language')}>
              <Select
                value={draft.language}
                options={LANGS}
                label={(code) => t(`settings.language.${code as AlertLanguage}` as const)}
                onChange={(code) => setDraft((d) => ({ ...d, language: code as AlertLanguage }))}
              />
            </Field>
            <button
              type="submit"
              className="chip-btn chip-btn--on set-add"
              disabled={!draft.destination.trim() || !draft.name.trim()}
            >
              {t('settings.alerts.add')}
            </button>
          </form>
        )}
      </section>

      {afterRecipients}

      <section className="pcard set-card">
        <div className="set-head">
          <div className="set-head__text">
            <div className="set-title">{t('settings.alerts.logTitle')}</div>
            <div className="set-lead">{t('settings.alerts.logLead')}</div>
          </div>
          <button type="button" className="linkbtn" onClick={log.reload}>
            {t('settings.alerts.refresh')}
          </button>
        </div>

        {log.error && <Notice>{t('settings.alerts.logUnavailable', { reason: log.error })}</Notice>}
        {l && !l.available && (
          <Notice>{t('settings.alerts.logUnavailable', { reason: l.reason ?? '' })}</Notice>
        )}
        {l?.available && l.rows.length === 0 && <Empty>{t('settings.alerts.logEmpty')}</Empty>}
        {l?.available &&
          l.rows.map((row) => (
            <SentRow
              key={row.id}
              row={row}
              variant="card"
              onDelete={admin ? (r) => void hideRow(r) : undefined}
            />
          ))}
        {l?.available && (l.total ?? 0) > 0 && (
          <div className="set-foot">
            {cardFootShown(l.total ?? 0, l.rows.length) ? (
              <span>{t('v2.sent.cardFoot', { n: l.rows.length, m: l.total ?? 0 })}</span>
            ) : (
              <span />
            )}
            <Link className="linkbtn" to="/settings/sent">{t('v2.sent.openFull')}</Link>
          </div>
        )}
      </section>
    </>
  );
}
