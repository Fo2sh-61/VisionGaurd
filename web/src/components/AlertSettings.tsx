/** Settings > Alerts: who is told about what, and what was sent (spec 013).
 *
 *  Three cards, and every control saves through the engine the moment it
 *  changes. Nothing here is local state pretending to be saved - the Alerts
 *  section used to be exactly that, with "edits save on their own" printed
 *  above switches that saved nothing. A change is sent, the page re-reads what
 *  the engine now holds, and a failed save says so where it happened.
 *
 *  Every sentence comes from the i18n catalogue and every fact from the
 *  engine. The engine never sends a value of a secret, only which variable is
 *  missing, so nothing on this page can leak a key.
 *
 *  Its own file so the Settings page changes by a few lines: the School
 *  profile card on the same page is being rebuilt by other work, and a small
 *  diff is what lets both land. The phone holds a byte copy, like the other
 *  feature components here. */

import { useState, type ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { useAccount } from '@/app/AuthContext';
import { useLanguage } from '@/app/LanguageContext';
import { settingId, type SettingKey } from '@/app/settingsIndex';
import { useToast } from '@/app/ToastContext';
import { useAsync } from '@/app/useAsync';
import { Badge, Card, Empty, Field, Select, Toggle } from '@/components/ui';
import type { MessageKey } from '@/i18n/keys';
import { DeliveryRowView } from '@/components/DeliveryRowView';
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
import { formatDayMonthYear } from '@/services/format';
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

/** The channels, in the order the rows draw them: Phone (the app and a
 *  notification on a registered phone) and Email. WhatsApp and SMS were removed on
 *  11 Sep 2026. A list so the rows below stay generic. */
const CHANNELS: readonly AlertChannel[] = ['push', 'email'];
/** Whether a channel is on for a rule. Phone reads the push switch alone: it is
 *  the one the courier and Account's "My notifications" obey, so what Settings
 *  shows is what is sent. */
function phoneOn(rule: AlertRule, channel: AlertChannel): boolean {
  return rule[channel];
}

const LANGS: readonly AlertLanguage[] = ['en', 'ar'];

/** The card shows the latest few; the whole history is its own page (spec 029). */
const CARD_ROWS = 5;
const UNDO_MS = 8000;

const small = { fontSize: 12.5, color: 'var(--tx2)' } as const;

const title = { fontWeight: 700, fontSize: 15 } as const;
const lead = { fontSize: 13, color: 'var(--tx2)', margin: '2px 0 4px' } as const;

/** The design's grey note for a reader who cannot change anything. */
const readOnly = {
  fontSize: 12.5,
  padding: '8px 12px',
  borderRadius: 8,
  background: 'var(--bg)',
  color: 'var(--tx2)',
  marginTop: 6,
} as const;

function why(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}

/** A stated fact in the design's amber, for what cannot be done and why. */
function Notice({ children }: { children: ReactNode }) {
  return (
    <div
      role="status"
      style={{
        padding: '9px 12px',
        borderRadius: 10,
        margin: '8px 0',
        background: 'var(--am-bg)',
        color: 'var(--am)',
        fontSize: 13,
        lineHeight: 1.45,
      }}
    >
      {children}
    </div>
  );
}

function Chip({
  on,
  label,
  disabled,
  onClick,
}: {
  on: boolean;
  label: string;
  disabled: boolean;
  onClick: () => void;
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

/** The design's nine alert rows, in its order. A row with a `kind` is a rule
 *  the engine really runs; a row with an `arrives` note is not built yet, so
 *  it shows no switch that would look like it works (rule 4). */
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
  // "Report ready": the note with a link when the daily or weekly report is ready
  // (slice 5). Off until a Manager ticks e-mail; no name and no figure in it.
  { id: 'reportReady', anchor: 'alert-report-ready', kind: 'report', name: 'v2.report.alertName', sub: 'v2.report.alertSub' },
];

export function AlertSettingsCards({
  afterRules,
  afterRecipients,
}: {
  /** Drawn straight after the Alerts card (delivery rules). */
  afterRules?: ReactNode;
  /** Drawn straight after the Recipients card (the WhatsApp card). */
  afterRecipients?: ReactNode;
}) {
  const { language, t } = useLanguage();
  // A hint for what to show. The engine refuses a non-administrator's write
  // whatever this page draws.
  const admin = useAccount().role === 'admin';
  const toast = useToast();

  const settings = useAsync<AlertSettings | null>(getAlertSettings, [], null);
  const log = useAsync<DeliveryLog | null>(() => getDeliveries(CARD_ROWS), [], null, 10_000);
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
      // Success is a toast; a failure stays here as a notice with its reason.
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

  /** Hide one row from the history (administrator). The engine audits it first;
   *  Undo brings it back while the toast is up. */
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
      <div id={settingId('section-alerts')}><Card>
        <div style={title}>{t('v2.settings.alertsTitle')}</div>
        <div style={lead}>{t('v2.settings.alertsLead')}</div>
        {!admin && <div style={readOnly}>{t('v2.health.alertsReadOnly')}</div>}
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
            <div key={plan.id} id={settingId(plan.anchor)} style={{ padding: '13px 0', borderBottom: '1px solid var(--line)' }}>
              <div
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                  gap: 14,
                  flexWrap: 'wrap',
                }}
              >
                <div style={{ flex: 1, minWidth: 220, opacity: plan.arrives ? 0.7 : 1 }}>
                  <div style={{ fontWeight: 600, fontSize: 14 }}>{t(plan.name)}</div>
                  <div style={small}>
                    {t(plan.sub, { minutes: s?.cameraOfflineMinutes ?? '' })}
                  </div>
                  {plan.untested && <div style={small}>{t(plan.untested)}</div>}
                </div>
                {plan.arrives && <Badge tone="neutral">{t(plan.arrives)}</Badge>}
                {rule && (
                  <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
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
              </div>

              {rule?.kind === 'attendance' && s && (
                <div style={{ ...small, marginTop: 6 }}>{reportLine(s.report)}</div>
              )}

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
      </Card></div>

      {afterRules}

      <div id={settingId('section-recipients')}><Card>
        <div style={title}>{t('v2.settings.recipientsTitle')}</div>
        <div style={lead}>{t('v2.settings.recipientsLead')}</div>

        {s?.channels.map((status) =>
          status.configured ? (
            <div key={status.channel} style={small}>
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
        {s && !s.consoleUrlSet && <div style={{ ...small, marginTop: 6 }}>{t('settings.alerts.noConsoleUrl')}</div>}

        {s && s.recipients.length === 0 && <Empty>{t('settings.alerts.none')}</Empty>}
        {s?.recipients.map((person) => (
          <div
            key={person.id}
            style={{
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              gap: 14,
              padding: '13px 0',
              borderBottom: '1px solid var(--line)',
              flexWrap: 'wrap',
            }}
          >
            <div style={{ flex: 1, minWidth: 200 }}>
              <div style={{ fontWeight: 600, fontSize: 14 }}>{person.name}</div>
              <div style={small}>
                {channelName(person.channel)} ·{' '}
                {/* A phone's destination is its registration id: noise to a
                    reader. The name already says whose phone it is. */}
                {person.channel === 'push'
                  ? t('settings.alerts.phoneRecipient')
                  : <bdi>{person.destination}</bdi>} ·{' '}
                {t(`settings.language.${person.language}` as const)}
              </div>
              {person.language === 'ar' && !s.arabicReviewed && (
                <div style={{ ...small, color: 'var(--am)' }}>{t('settings.alerts.arabicUnreviewed')}</div>
              )}
              {testNote[person.id] && <div style={small}>{testNote[person.id]}</div>}
            </div>
            {admin && (
              <div style={{ display: 'flex', gap: 12, alignItems: 'center' }}>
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
            )}
            {/* Read-only for IT: the state, in words, with no switch to press. */}
            {!admin && (
              <Badge tone={person.enabled ? 'good' : 'neutral'}>
                {t(person.enabled ? 'settings.alerts.receiving' : 'settings.alerts.switchedOff')}
              </Badge>
            )}
          </div>
        ))}

        {!admin && (
          <div style={{ ...readOnly, marginTop: 12 }}>{t('v2.health.alertsReadOnly')}</div>
        )}

        {admin && s && (
          <form
            onSubmit={(event) => {
              event.preventDefault();
              void save(async () => {
                await addRecipient(draft);
                setDraft((d) => ({ ...d, destination: '', name: '' }));
              });
            }}
            style={{
              display: 'grid',
              gridTemplateColumns: 'repeat(auto-fit, minmax(150px, 1fr))',
              gap: 10,
              marginTop: 14,
              alignItems: 'end',
            }}
          >
            <Field label={t('settings.alerts.field.destination')}>
              {/* An address reads left to right in every language. */}
              <input
                className="input"
                dir="ltr"
                type="email"
                value={draft.destination}
                placeholder={t('v2.health.emailPlaceholder')}
                onChange={(e) => setDraft((d) => ({ ...d, destination: e.target.value }))}
              />
            </Field>
            <Field label={t('settings.alerts.field.name')}>
              <input
                className="input"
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
              className="chip-btn chip-btn--on"
              disabled={!draft.destination.trim() || !draft.name.trim()}
            >
              {t('settings.alerts.add')}
            </button>
          </form>
        )}
      </Card></div>

      {afterRecipients}

      <Card>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', gap: 12 }}>
          <div>
            <div style={title}>{t('settings.alerts.logTitle')}</div>
            <div style={lead}>{t('settings.alerts.logLead')}</div>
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
            <DeliveryRowView
              key={row.id}
              row={row}
              variant="card"
              onDelete={admin ? (r) => void hideRow(r) : undefined}
            />
          ))}
        {l?.available && (l.total ?? 0) > 0 && (
          <div className="sent-cardfoot">
            {(l.total ?? 0) > l.rows.length ? (
              <span>{t('v2.sent.cardFoot', { n: l.rows.length, m: l.total ?? 0 })}</span>
            ) : (
              <span />
            )}
            <Link to="/settings/sent">{t('v2.sent.openFull')}</Link>
          </div>
        )}
      </Card>
    </>
  );
}
