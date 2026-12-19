import { useEffect, useRef, useState, type ReactNode } from 'react';
import { Navigate, useLocation, useNavigate, useSearchParams } from 'react-router-dom';
import { useAccount } from '@/app/AuthContext';
import { SETTINGS_TABS, WEEK, dayName as dayNameOf, settingId, zoneText, type SectionKey, type SettingsTabKey } from '@/app/settingsIndex';
import { useLanguage } from '@/app/LanguageContext';
import { useToast } from '@/app/ToastContext';
import { useFocusLanding } from '@/app/useFocusLanding';
import { AlertSettingsCards } from '@/components/AlertSettings';
import { ParentsSettings } from '@/components/ParentsSettings';
import { Card, LoadError, Toggle } from '@/components/ui';
import { PageHead } from '@/components/v2/PageHead';
import { getSchoolProfile, updateSiteSettings } from '@/services/api';
import { formatDayMonthYear } from '@/services/format';
import type { SchoolProfile, SiteSettingsUpdate } from '@/services/wire';

type ProfileKey = 'name' | 'hours' | 'calendar' | 'cutoff' | 'arrival' | 'pickup' | 'ratio';

/** Each profile row's key in the settings table (app/settingsIndex.ts). */
const ROW_ID = {
  name: 'nursery-name', hours: 'hours', calendar: 'term',
  cutoff: 'late-cutoff', arrival: 'arrival-window', pickup: 'pickup-window', ratio: 'default-ratio',
} as const;

/** One whole-width card with the design's title and lead. */
function Section({ title, lead, children, id, anchor }: {
  title: string; lead?: string; children: ReactNode; id?: string; anchor?: SectionKey;
}) {
  return (
    <div id={id}><div id={anchor && settingId(anchor)}><Card>
      <div style={{ fontWeight: 700, fontSize: 15 }}>{title}</div>
      {lead && <div style={{ fontSize: 13, color: 'var(--tx2)', margin: '2px 0 6px' }}>{lead}</div>}
      {children}
    </Card></div></div>
  );
}

export function Settings() {
  const { language, t } = useLanguage();
  const toast = useToast();
  // A hint only: the page is the Manager's (the route says so), and the
  // engine refuses a non-manager's write whatever this page shows.
  const admin = useAccount().role === 'admin';
  const [params, setParams] = useSearchParams();
  const navigate = useNavigate();
  const { hash, key: visit } = useLocation();
  const rawTab = params.get('tab');
  // Old links (`?tab=cameras&source=...`, `?tab=ai`): those cards now live on System health.
  const movedToHealth = rawTab === 'cameras' || rawTab === 'ai';
  const tab: SettingsTabKey = (SETTINGS_TABS as readonly string[]).includes(rawTab ?? '')
    ? (rawTab as SettingsTabKey)
    : hash === '#reports' ? 'reports' : 'general';
  // `?only=<card>` draws that one card with no tabs.
  const only = params.get('only');
  const [profile, setProfile] = useState<SchoolProfile | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const focus = params.get('focus');
  const ready = !admin || profile !== null || loadError !== null;
  useFocusLanding(focus, ready, visit);
  const [editKey, setEditKey] = useState<ProfileKey | null>(null);
  // What the open row is being changed to. Sent when the person presses Done.
  const draft = useRef<SiteSettingsUpdate>({});
  const edit = (patch: SiteSettingsUpdate) => {
    draft.current = { ...draft.current, ...patch };
  };
  const [saveError, setSaveError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const [tick, setTick] = useState(0);

  useEffect(() => {
    // The profile is a manager's page; a Teacher has nothing to load.
    if (!admin) return;
    setLoadError(null);
    void getSchoolProfile()
      .then(setProfile)
      .catch((error: unknown) =>
        setLoadError(
          t('settings.loadFailed', {
            error: error instanceof Error ? error.message : t('settings.engineSilent'),
          }),
        ),
      );
    // `t` changes with the language only; the profile does not.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tick, admin]);

  /** Send a change; the engine answers with the profile as saved, or says why
   *  not. Nothing is shown as saved until it has answered. */
  async function save(change: SiteSettingsUpdate): Promise<boolean> {
    setSaving(true);
    setSaveError(null);
    try {
      setProfile(await updateSiteSettings(change));
      toast.show(t('settings.saved'));
      return true;
    } catch (error) {
      setSaveError(
        t('settings.saveFailed', {
          reason: error instanceof Error ? error.message : t('common.engineRefused'),
        }),
      );
      return false;
    } finally {
      setSaving(false);
    }
  }

  function open(key: ProfileKey) {
    setSaveError(null);
    draft.current = {};
    setEditKey(key);
  }

  function cancel() {
    setEditKey(null);
    draft.current = {};
    setSaveError(null);
  }

  /** Send whatever has been typed. Called when focus leaves the row, so an
   *  edit saves on its own, and again by Done. A refused save puts the typed
   *  values back, so nothing the person wrote is lost. */
  async function commit(): Promise<boolean> {
    const change = draft.current;
    if (Object.keys(change).length === 0) return true;
    draft.current = {};
    const ok = await save(change);
    if (!ok) draft.current = { ...change, ...draft.current };
    return ok;
  }

  async function done() {
    if (await commit()) setEditKey(null);
  }

  const n = (v: number) => v.toLocaleString(language === 'ar' ? 'ar-EG' : 'en-GB');
  const dayName = (py: number) => dayNameOf(py, language);
  const tzLabel = (zone: string) => zoneText(zone, t);
  const toggleDay = (py: number) => {
    if (!profile || !admin || saving) return;
    const on = profile.workingDays.includes(py);
    if (on && profile.workingDays.length === 1) return;   // a week of no days cannot be saved
    void save({ workingDays: on ? profile.workingDays.filter((d) => d !== py) : [...profile.workingDays, py] });
  };

  const rows: { key: ProfileKey; label: string; display: string }[] = profile
    ? [
        { key: 'name', label: t('v2.settings.fieldName'), display: profile.name || t('settings.calendarNotSet') },
        {
          key: 'hours',
          label: t('v2.settings.fieldHours'),
          display: t('v2.settings.hoursRange', { from: profile.hoursFrom, to: profile.hoursTo }),
        },
        {
          key: 'calendar',
          label: t('v2.settings.fieldCalendar'),
          // Through the message catalogue rather than joined here, so the two
          // dates are isolated from the Arabic around them.
          display: profile.termFrom && profile.termTo
            ? t('v2.settings.termRange', {
                from: formatDayMonthYear(profile.termFrom, language),
                to: formatDayMonthYear(profile.termTo, language),
              })
            : t('settings.calendarNotSet'),
        },
        { key: 'cutoff', label: t('v2.settings.fieldCutoff'), display: profile.lateCutoff },
        // The door windows (spec 038 slice 3). Drawn only when the engine sent
        // them: a row for a value nobody can read would be a dead control.
        ...(profile.arrivalWindow ? [{
          key: 'arrival' as const,
          label: t('v2.pickup.settingsArrival'),
          display: t('v2.settings.hoursRange', { from: profile.arrivalWindow.from, to: profile.arrivalWindow.to }),
        }] : []),
        ...(profile.pickupWindow ? [{
          key: 'pickup' as const,
          label: t('v2.pickup.settingsPickup'),
          display: t('v2.settings.hoursRange', { from: profile.pickupWindow.from, to: profile.pickupWindow.to }),
        }] : []),
        // The engine sends it from this release on; an older one sends none.
        ...(profile.defaultTargetRatio !== undefined ? [{
          key: 'ratio' as const,
          label: t('v2.settings.fieldRatio'),
          display: `1 : ${n(profile.defaultTargetRatio)}`,
        }] : []),
      ]
    : [];

  const timeInput = (
    value: string,
    field: 'hoursFrom' | 'hoursTo' | 'lateCutoff',
    autoFocus = false,
  ) => (
    <input
      className="edit-input"
      type="time"
      autoFocus={autoFocus}
      defaultValue={value}
      onChange={(e) => e.target.value && edit({ [field]: e.target.value })}
    />
  );

  // A door window is sent with both ends together: the engine checks them as
  // one window, so changing one end sends the other as it stands.
  const windowInput = (
    kind: 'arrivalWindow' | 'pickupWindow',
    end: 'from' | 'to',
    autoFocus = false,
  ) => {
    const now = () => draft.current[kind] ?? profile?.[kind] ?? { from: '', to: '' };
    return (
      <input
        className="edit-input"
        type="time"
        autoFocus={autoFocus}
        defaultValue={now()[end]}
        onChange={(e) => e.target.value && edit({ [kind]: { ...now(), [end]: e.target.value } })}
      />
    );
  };

  const dateInput = (
    value: string,
    field: 'termFrom' | 'termTo',
    autoFocus = false,
  ) => (
    <input
      className="edit-input"
      type="date"
      autoFocus={autoFocus}
      defaultValue={value}
      onChange={(e) => e.target.value && edit({ [field]: e.target.value })}
    />
  );

  // Quiet hours and how often a repeat may be sent: real engine settings, kept
  // next to the Alerts card they belong to.
  const deliveryCard = profile && (
    <div id={settingId('section-delivery')}><Card>
      <div className="st-card__t" style={{ marginBottom: 6 }}>{t('v2.health.delTitle')}</div>
      <div className="st-row" id={settingId('quiet-hours')}>
        <div className="st-row__text">
          <div className="st-row__l">{t('v2.health.quietL')}</div>
          <div className="st-row__s">{t('v2.health.quietS')}</div>
        </div>
        <Toggle
          on={profile.quietOn}
          onToggle={() => { if (!saving) void save({ quietOn: !profile.quietOn }); }}
          label={t('v2.health.quietL')}
        />
      </div>
      {profile.quietOn && (
        <div className="st-quiet">
          <input
            className="st-time"
            type="time"
            defaultValue={profile.quietFrom}
            key={`from-${profile.quietFrom}`}
            aria-label={t('v2.health.quietL')}
            onBlur={(e) => { if (e.target.value && e.target.value !== profile.quietFrom) void save({ quietFrom: e.target.value }); }}
          />
          <span style={{ color: 'var(--tx3)', fontSize: 13 }}>{t('settings.to')}</span>
          <input
            className="st-time"
            type="time"
            defaultValue={profile.quietTo}
            key={`to-${profile.quietTo}`}
            aria-label={t('settings.to')}
            onBlur={(e) => { if (e.target.value && e.target.value !== profile.quietTo) void save({ quietTo: e.target.value }); }}
          />
        </div>
      )}
      <div className="st-row" id={settingId('repeat-alert')}>
        <div className="st-row__text">
          <div className="st-row__l">{t('v2.health.repL')}</div>
          <div className="st-row__s">{t('v2.health.repS')}</div>
        </div>
        <select
          className="st-select"
          value={profile.repeatMinutes}
          disabled={saving}
          onChange={(e) => void save({ repeatMinutes: Number(e.target.value) })}
          aria-label={t('v2.health.repL')}
        >
          {profile.repeatChoices.map((m) => (
            <option key={m} value={m}>{t('v2.health.repOpt', { n: n(m) })}</option>
          ))}
        </select>
      </div>
    </Card></div>
  );

  // Parent messages by WhatsApp. Nothing sends them, so the card says that and
  // shows no connect button, switch, preview or test (rule 4).
  const whatsappCard = (
    <Section title={t('v2.settings.waTitle')} lead={t('v2.settings.waLead')}>
      <div
        role="status"
        style={{
          display: 'flex', gap: 8, alignItems: 'center', padding: '9px 12px', borderRadius: 10,
          background: 'var(--am-bg)', color: 'var(--am)', fontSize: 13, fontWeight: 600,
        }}
      >
        <span aria-hidden style={{ width: 8, height: 8, borderRadius: 4, background: 'var(--am)' }} />
        {t('v2.settings.waStatus')}
      </div>
      <div style={{ fontSize: 13, color: 'var(--tx2)', marginTop: 8 }}>{t('v2.settings.waWhy')}</div>
      <div style={{ fontSize: 12.5, color: 'var(--tx2)', background: 'var(--bg)', borderRadius: 8, padding: '8px 12px', marginTop: 8 }}>
        {t('v2.settings.waNote')}
      </div>
      {/* The three WhatsApp numbers: none exist until it is connected (rule 4). */}
      <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap', marginTop: 12 }}>
        {[t('v2.settings.statFamilies'), t('v2.settings.statMessages'), t('v2.settings.statDelivered')].map((label) => (
          <div key={label} style={{ flex: 1, minWidth: 110, background: 'var(--bg)', borderRadius: 10, padding: '10px 12px' }} title={t('v2.settings.statNone')}>
            <div style={{ fontSize: 20, fontWeight: 700 }}>—</div>
            <div style={{ fontSize: 12.5, color: 'var(--tx2)' }}>{label}</div>
          </div>
        ))}
      </div>
    </Section>
  );

  // ---- the cards, one by one ----

  const profileCard = (
    <Section anchor="section-profile" title={t('v2.settings.profileTitle')} lead={t('v2.settings.profileSub')}>
        {rows.map((row) => (
          <div key={row.key} className="edit-row" id={settingId(ROW_ID[row.key])}>
            <span style={{ color: 'var(--tx2)' }}>{row.label}</span>

            {editKey === row.key && profile ? (
              <div
                style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}
                onBlur={(e) => {
                  if (!e.currentTarget.contains(e.relatedTarget as Node | null)) void commit();
                }}
                onKeyDown={(e) => {
                  if (e.key === 'Enter') void done();
                  if (e.key === 'Escape') cancel();
                }}
              >
                {row.key === 'name' && (
                  <input
                    className="edit-input"
                    autoFocus
                    defaultValue={profile.name}
                    onChange={(e) => edit({ name: e.target.value })}
                  />
                )}
                {row.key === 'hours' && (
                  <>
                    {timeInput(profile.hoursFrom, 'hoursFrom', true)}
                    <span style={{ color: 'var(--tx3)', fontSize: 13 }}>{t('settings.to')}</span>
                    {timeInput(profile.hoursTo, 'hoursTo')}
                  </>
                )}
                {row.key === 'calendar' && (
                  <>
                    {dateInput(profile.termFrom, 'termFrom', true)}
                    <span style={{ color: 'var(--tx3)', fontSize: 13 }}>{t('settings.to')}</span>
                    {dateInput(profile.termTo, 'termTo')}
                  </>
                )}
                {row.key === 'ratio' && (
                  <>
                    <span style={{ color: 'var(--tx3)', fontSize: 13 }}>1 :</span>
                    <input
                      className="edit-input"
                      type="number"
                      min={1}
                      max={20}
                      autoFocus
                      style={{ width: 80 }}
                      defaultValue={profile.defaultTargetRatio}
                      onChange={(e) => e.target.value && edit({ defaultTargetRatio: Number(e.target.value) })}
                    />
                  </>
                )}
                {row.key === 'cutoff' && timeInput(profile.lateCutoff, 'lateCutoff', true)}
                {row.key === 'arrival' && (
                  <>
                    {windowInput('arrivalWindow', 'from', true)}
                    <span style={{ color: 'var(--tx3)', fontSize: 13 }}>{t('settings.to')}</span>
                    {windowInput('arrivalWindow', 'to')}
                  </>
                )}
                {row.key === 'pickup' && (
                  <>
                    {windowInput('pickupWindow', 'from', true)}
                    <span style={{ color: 'var(--tx3)', fontSize: 13 }}>{t('settings.to')}</span>
                    {windowInput('pickupWindow', 'to')}
                  </>
                )}
              </div>
            ) : (
              <span style={{ fontWeight: 600, cursor: 'pointer' }} onClick={() => open(row.key)}>
                {row.display}
              </span>
            )}

            <button
              type="button"
              className="linkbtn"
              style={{ textAlign: 'end' }}
              disabled={saving}
              onClick={() => (editKey === row.key ? void done() : open(row.key))}
            >
              {t(editKey === row.key ? 'settings.done' : 'settings.edit')}
            </button>
          </div>
        ))}
      {profile && (
        <div className="st-row" id={settingId('time-zone')}>
          <div className="st-row__text">
            <div className="st-row__l">{t('v2.health.tzL')}</div>
            <div className="st-row__s">{t('v2.health.tzS')}</div>
          </div>
          <select
            className="st-select"
            value={profile.timezone}
            disabled={saving}
            onChange={(e) => void save({ timezone: e.target.value })}
            aria-label={t('v2.health.tzL')}
          >
            {profile.timezoneChoices.map((z) => (
              <option key={z} value={z}>{tzLabel(z)}</option>
            ))}
          </select>
        </div>
      )}
    </Section>
  );

  // Seven chips, always on show. The last working day cannot be switched off.
  const weekCard = profile && (
    <Section anchor="section-week" title={t('v2.settings.weekTitle')} lead={t('v2.settings.weekS')}>
      <div className="st-days" id={settingId('working-days')} role="group" aria-label={t('v2.settings.weekTitle')}>
        {WEEK.map((py) => (
          <button
            key={py}
            type="button"
            className="st-day"
            aria-pressed={profile.workingDays.includes(py)}
            disabled={saving}
            onClick={() => toggleDay(py)}
          >
            {dayName(py)}
          </button>
        ))}
      </div>
    </Section>
  );

  const recordingsCard = profile && (
    <div id={settingId('section-recording')}><Card>
      <div className="st-card__t" style={{ marginBottom: 6 }}>{t('v2.settings.recTitle')}</div>
      <div className="st-row st-row--first" id={settingId('clip-retention')}>
        <div className="st-row__text">
          <div className="st-row__l">{t('v2.settings.keepL')}</div>
          <div className="st-row__s">{t('v2.health.clipS')}</div>
        </div>
        <select
          className="st-select"
          value={profile.clipRetentionDays}
          disabled={saving}
          onChange={(e) => void save({ clipRetentionDays: Number(e.target.value) })}
          aria-label={t('v2.settings.keepL')}
        >
          {profile.clipRetentionChoices.map((d) => (
            <option key={d} value={d}>{t('v2.health.daysN', { n: n(d) })}</option>
          ))}
        </select>
      </div>
      {profile.unknownPictureDays !== undefined && (profile.unknownPictureChoices ?? []).length > 0 && (
        <div className="st-row" id={settingId('unknown-pictures')}>
          <div className="st-row__text">
            <div className="st-row__l">{t('v2.pickup.settingsPicDays')}</div>
            <div className="st-row__s">{t('v2.pickup.settingsPicDaysSub')}</div>
          </div>
          <select
            className="st-select"
            value={profile.unknownPictureDays}
            disabled={saving}
            onChange={(e) => void save({ unknownPictureDays: Number(e.target.value) })}
            aria-label={t('v2.pickup.settingsPicDays')}
          >
            {(profile.unknownPictureChoices ?? []).map((d) => (
              <option key={d} value={d}>{t('v2.health.daysN', { n: n(d) })}</option>
            ))}
          </select>
        </div>
      )}
    </Card></div>
  );

  const reportsCard = (
      <Section id="reports" anchor="section-reports" title={t('v2.settings.reportsTitle')} lead={t('v2.settings.reportsLead')}>
        {profile && profile.dailyReportTime !== undefined && profile.weeklyReportTime !== undefined ? (
          <>
            {([
              ['daily', 'v2.report.set.dailyL', 'v2.report.set.dailyS', profile.dailyReportTime, 'dailyReportTime', 'daily-report-time'],
              ['weekly', 'v2.report.set.weeklyL', 'v2.report.set.weeklyS', profile.weeklyReportTime, 'weeklyReportTime', 'weekly-report-time'],
            ] as const).map(([id, label, sub, time, field, anchor]) => (
              <div className="st-row" key={id} id={settingId(anchor)}>
                <div className="st-row__text">
                  <div className="st-row__l">{t(label)}</div>
                  <div className="st-row__s">{t(sub)}</div>
                </div>
                <input
                  className="st-time"
                  type="time"
                  defaultValue={time}
                  key={`${id}-${time}`}
                  aria-label={`${t(label)}: ${t('v2.report.set.timeLabel')}`}
                  disabled={saving}
                  onBlur={(e) => {
                    if (e.target.value && e.target.value !== time) void save({ [field]: e.target.value });
                  }}
                />
              </div>
            ))}
            <div className="st-row" id={settingId('report-email')}>
              <div className="st-row__text">
                <div className="st-row__l">{t('v2.report.set.emailL')}</div>
                <div className="st-row__s">{t('v2.report.set.emailS')}</div>
              </div>
              <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                <button type="button" className="linkbtn" onClick={() => navigate('/report/daily')}>
                  {t('v2.report.set.preview')}
                </button>
                <button type="button" className="linkbtn" onClick={() => navigate('/report/weekly')}>
                  {t('v2.report.set.previewWeek')}
                </button>
              </div>
            </div>
          </>
        ) : (
          <div role="status" style={{ fontSize: 13, color: 'var(--tx2)', background: 'var(--bg)', borderRadius: 8, padding: '9px 12px' }}>
            {t('v2.report.set.noProfile')}
          </div>
        )}
      </Section>
  );

  const privacyCard = (
      <Section title={t('v2.settings.privacyTitle')}>
        <div role="status" style={{ fontSize: 13, color: 'var(--tx2)', background: 'var(--bg)', borderRadius: 8, padding: '9px 12px' }}>
          {t('v2.settings.privacyNotice')}
        </div>
      </Section>
  );

  // `?only=<card>`: one card, nothing else.
  const single: Record<string, ReactNode> = {
    profile: profileCard, week: weekCard, recordings: recordingsCard, delivery: deliveryCard,
    alerts: <AlertSettingsCards />, whatsapp: whatsappCard, reports: reportsCard, privacy: privacyCard,
    parents: <ParentsSettings profile={profile} saving={saving} save={save}>{whatsappCard}</ParentsSettings>,
  };

  // Old Cameras and AI links: those cards now live on System health.
  if (movedToHealth) {
    const source = params.get('source');
    return <Navigate replace to={`/system?focus=section-${rawTab === 'ai' ? 'ai' : 'cameras'}${source ? `&source=${encodeURIComponent(source)}` : ''}`} />;
  }

  const tabs: [SettingsTabKey, string][] = [
    ['general', t('v2.settings.tabGeneral')], ['alerts', t('v2.settings.tabAlerts')],
    ['parents', t('v2.settings.tabParents')], ['reports', t('v2.settings.tabReports')],
  ];

  return (
    <div className="v2-hpage v2-hpage--narrow" style={{ gap: 14 }}>
      <LoadError error={loadError} onRetry={() => setTick((k) => k + 1)} />
      <PageHead title={t('v2.settings.title')} lead={t('v2.settings.leadManager')} />

      {!(only && single[only]) && (
        <div className="st-tabs" role="tablist">
          {tabs.map(([key, label]) => (
            <button
              key={key}
              type="button"
              role="tab"
              className="st-tab"
              aria-selected={tab === key}
              onClick={() => setParams((p) => { const q = new URLSearchParams(p); q.set('tab', key); q.delete('focus'); return q; })}
            >
              {label}
            </button>
          ))}
        </div>
      )}

      {saveError && (
        <div
          role="alert"
          style={{ fontSize: 13.5, color: 'var(--rd)', background: 'var(--rd-bg)', padding: '8px 14px', borderRadius: 10 }}
        >
          {saveError}
        </div>
      )}

      {only && single[only] ? single[only] : (
        <>
          {tab === 'general' && <>{profileCard}{weekCard}{recordingsCard}</>}
          {tab === 'alerts' && <AlertSettingsCards afterRules={deliveryCard} />}
          {tab === 'parents' && (
            <ParentsSettings profile={profile} saving={saving} save={save}>{whatsappCard}</ParentsSettings>
          )}
          {tab === 'reports' && <>{reportsCard}{privacyCard}</>}
        </>
      )}
    </div>
  );
}
