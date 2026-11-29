import { useEffect, useRef, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { useAccount } from '@/app/AuthContext';
import { useLanguage } from '@/app/LanguageContext';
import { useTheme } from '@/app/ThemeContext';
import { useToast } from '@/app/ToastContext';
import { AlertSettingsCards } from '@/components/AlertSettings';
import { AiAnalysis } from '@/components/AiAnalysis';
import { CameraSources } from '@/components/CameraSources';
import { WebsiteLinkCard } from '@/components/WebsiteLinkCard';
import { Badge, Card, LoadError, Toggle } from '@/components/ui';
import { PageHead } from '@/components/v2/PageHead';
import { LANGUAGES } from '@/i18n';
import { getCameraSources, getRemoteLink, getSchoolProfile, getSystemHealth, updateSiteSettings } from '@/services/api';
import { analysisView, type SettingsTab } from '@/app/healthView';
import { useAsync } from '@/app/useAsync';
import {
  alertSound, setAlertSound, setStartPage, startPage, type StartPage,
} from '@/app/devicePrefs';
import { formatDayMonthYear } from '@/services/format';
import type { RemoteLink, SchoolProfile, SiteSettingsUpdate } from '@/services/wire';
import type { MessageKey } from '@/i18n/keys';

type ProfileKey = 'name' | 'hours' | 'calendar' | 'cutoff';

const TABS: { key: SettingsTab; label: MessageKey }[] = [
  { key: 'general', label: 'v2.health.tabGeneral' },
  { key: 'cameras', label: 'v2.health.tabCameras' },
  { key: 'ai', label: 'v2.health.tabAi' },
  { key: 'alerts', label: 'v2.health.tabAlerts' },
  { key: 'look', label: 'v2.health.tabLook' },
];

/** Python weekday numbers in the order a week is read here: Sunday first. */
const WEEK = [6, 0, 1, 2, 3, 4, 5];

/** Settings > Remote access (administrators, spec 020): the two links that open
 *  this site from outside, through the relay, and the site's fingerprint.
 *  Says plainly why when there is nothing to show; never invents a link. */
function RemoteAccessCard() {
  const { t } = useLanguage();
  const toast = useToast();
  const link = useAsync<RemoteLink | null>(() => getRemoteLink(), [], null);

  async function copy(text: string) {
    try {
      await navigator.clipboard.writeText(text);
      toast.show(t('v2.remote.copied'));
    } catch {
      toast.show(t('v2.remote.copyFailed'));
    }
  }

  const data = link.data;
  const row = (label: string, value: string | null) => (
    <div className="st-row">
      <div className="st-row__text" style={{ minWidth: 0 }}>
        <div className="st-row__l">{label}</div>
        <div className="st-row__s" dir="ltr" style={{ wordBreak: 'break-all', userSelect: 'all' }}>{value}</div>
      </div>
      {value && (
        <button type="button" className="chip-btn chip-btn--off" onClick={() => void copy(value)}>
          {t('v2.remote.copy')}
        </button>
      )}
    </div>
  );

  return (
    <Card>
      <div style={{ fontWeight: 700, fontSize: 15 }}>{t('v2.remote.cardTitle')}</div>
      <div style={{ fontSize: 13, color: 'var(--tx2)', margin: '2px 0 6px' }}>{t('v2.remote.cardLead')}</div>
      <LoadError error={link.error} onRetry={link.reload} />
      {link.loading && !data && !link.error && (
        <div style={{ fontSize: 13, color: 'var(--tx3)' }}>{t('v2.remote.loading')}</div>
      )}
      {data && !data.configured && (
        <div style={{ display: 'flex', gap: 10, alignItems: 'baseline', flexWrap: 'wrap', paddingTop: 6 }}>
          <Badge tone="warn" glyph="!">{t('v2.remote.notSetUp')}</Badge>
          <span style={{ fontSize: 13.5 }}>{data.reason ?? t('v2.remote.noReason')}</span>
        </div>
      )}
      {data && data.configured && (
        <>
          {row(t('v2.remote.phoneLink'), data.phone)}
          {row(t('v2.remote.consoleLink'), data.console)}
          <div className="st-row">
            <div className="st-row__text">
              <div className="st-row__l">{t('v2.remote.fingerprint')}</div>
              <div className="st-row__s" dir="ltr" style={{ fontFamily: 'ui-monospace, Consolas, monospace', wordBreak: 'break-all' }}>
                {data.fingerprint}
              </div>
              <div className="st-row__s">{t('v2.remote.fingerprintNote')}</div>
            </div>
          </div>
        </>
      )}
    </Card>
  );
}

export function Settings() {
  const { dark, toggle } = useTheme();
  const { language, setLanguage, t } = useLanguage();
  const toast = useToast();
  // A hint for what to draw. The engine refuses a non-administrator's write
  // whatever this page shows.
  const admin = useAccount().role === 'admin';
  const [params, setParams] = useSearchParams();
  const tab: SettingsTab = (TABS.find((x) => x.key === params.get('tab'))?.key) ?? 'general';
  const openSource = params.get('source');
  const goTab = (key: SettingsTab) => setParams(key === 'general' ? {} : { tab: key }, { replace: true });

  // The numbers on the tabs: cameras that are not answering, and the person
  // detector running behind. Read from the engine, never guessed.
  const sourcesNow = useAsync(() => (admin ? getCameraSources() : Promise.resolve([])), [admin], [], 15_000);
  const healthNow = useAsync(() => getSystemHealth(language), [language], null, 15_000);
  const badCams = sourcesNow.data.filter((s) => s.enabled && s.status !== 'ok').length;
  const behind = analysisView(t, healthNow.data, sourcesNow.data).tone === 'bad' ? 1 : 0;
  const [start, setStart] = useState<StartPage>(startPage);
  const [sound, setSound] = useState(alertSound);

  const [profile, setProfile] = useState<SchoolProfile | null>(null);
  const [editKey, setEditKey] = useState<ProfileKey | null>(null);
  // What the open row is being changed to. Sent when the person presses Done.
  const draft = useRef<SiteSettingsUpdate>({});
  const edit = (patch: SiteSettingsUpdate) => {
    draft.current = { ...draft.current, ...patch };
  };
  const [saveError, setSaveError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const [loadError, setLoadError] = useState<string | null>(null);
  const [tick, setTick] = useState(0);

  useEffect(() => {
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
  }, [tick]);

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

  const time = (hhmm: string) => {
    const [h, m] = hhmm.split(':').map(Number);
    if (Number.isNaN(h) || Number.isNaN(m)) return hhmm;
    return new Date(2000, 0, 1, h, m).toLocaleTimeString(language, {
      hour: 'numeric',
      minute: '2-digit',
    });
  };

  const rows: { key: ProfileKey; label: string; display: string }[] = profile
    ? [
        { key: 'name', label: t('settings.field.name'), display: profile.name || t('settings.calendarNotSet') },
        {
          key: 'hours',
          label: t('settings.field.hours'),
          display: t('settings.hoursRange', { from: time(profile.hoursFrom), to: time(profile.hoursTo) }),
        },
        {
          key: 'calendar',
          label: t('settings.field.calendar'),
          // Through the message catalogue rather than joined here, so the two
          // dates are isolated from the Arabic around them.
          display: profile.termFrom && profile.termTo
            ? t('settings.termRange', {
                from: formatDayMonthYear(profile.termFrom, language),
                to: formatDayMonthYear(profile.termTo, language),
              })
            : t('settings.calendarNotSet'),
        },
        {
          key: 'cutoff',
          label: t('settings.field.cutoff'),
          display: t('settings.cutoffDisplay', { time: time(profile.lateCutoff) }),
        },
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

  const n = (v: number) => v.toLocaleString(language === 'ar' ? 'ar-EG' : 'en-GB');
  const dayName = (py: number) =>
    // 2024-01-01 was a Monday, Python's day 0.
    new Date(Date.UTC(2024, 0, 1 + py)).toLocaleDateString(language === 'ar' ? 'ar-EG' : 'en-GB',
      { weekday: 'short', timeZone: 'UTC' });
  const tzLabel = (zone: string) => {
    let offset = '';
    try {
      offset = new Intl.DateTimeFormat('en-GB', { timeZone: zone, timeZoneName: 'shortOffset' })
        .formatToParts(new Date()).find((p) => p.type === 'timeZoneName')?.value ?? '';
    } catch {
      offset = '';
    }
    const key = `v2.health.tz.${zone}` as MessageKey;
    const name = t(key) === key ? zone : t(key);
    return offset ? `${name} (${offset})` : name;
  };
  const bytes = (b: number) => {
    const tb = b / 1e12;
    if (tb >= 1) return `${tb.toLocaleString(language === 'ar' ? 'ar-EG' : 'en-GB', { maximumFractionDigits: 1 })} TB`;
    return `${(b / 1e9).toLocaleString(language === 'ar' ? 'ar-EG' : 'en-GB', { maximumFractionDigits: 0 })} GB`;
  };
  const toggleDay = (py: number) => {
    if (!profile || !admin || saving) return;
    const on = profile.workingDays.includes(py);
    if (on && profile.workingDays.length === 1) return;   // a week of no days cannot be saved
    void save({ workingDays: on ? profile.workingDays.filter((d) => d !== py) : [...profile.workingDays, py] });
  };
  const startOptions: { value: StartPage; label: string }[] = [
    { value: '/', label: t('nav.home') },
    { value: '/cameras', label: t('nav.cameras.label') },
    ...(admin ? [{ value: '/attendance' as StartPage, label: t('nav.attendance.label') }] : []),
    { value: '/system', label: t('health.title') },
  ];

  return (
    <div className="v2-hpage v2-hpage--narrow" style={{ gap: 16 }}>
      <LoadError error={loadError} onRetry={() => setTick((k) => k + 1)} />
      <PageHead title={t('settings.title')} lead={t('settings.lead')} />

      <div className="st-tabs" role="tablist" aria-label={t('settings.title')}>
        {TABS.map((x) => {
          const count = x.key === 'cameras' ? badCams : x.key === 'ai' ? behind : 0;
          return (
            <button
              key={x.key}
              type="button"
              role="tab"
              className="st-tab"
              aria-selected={tab === x.key}
              onClick={() => goTab(x.key)}
            >
              {t(x.label)}
              {count > 0 && <span className="st-tab__n">{n(count)}</span>}
            </button>
          );
        })}
      </div>

      {saveError && (
        <div
          role="alert"
          style={{ fontSize: 13.5, color: 'var(--rd)', background: 'var(--rd-bg)', padding: '8px 14px', borderRadius: 10 }}
        >
          {saveError}
        </div>
      )}

      {tab === 'general' && (
        <>
          <Card>
            <div style={{ fontWeight: 700, fontSize: 15 }}>{t('settings.profile.title')}</div>
            <div style={{ fontSize: 13, color: 'var(--tx2)', margin: '2px 0 4px' }}>
              {t(admin ? 'v2.health.stSaved' : 'settings.profile.adminOnly')}
            </div>

            {rows.map((row) => (
              <div key={row.key} className="edit-row">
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
                    {row.key === 'cutoff' && timeInput(profile.lateCutoff, 'lateCutoff', true)}
                  </div>
                ) : (
                  <span
                    style={{ fontWeight: 600, cursor: admin ? 'pointer' : 'default' }}
                    onClick={admin ? () => open(row.key) : undefined}
                  >
                    {row.display}
                  </span>
                )}

                {admin && (
                  <button
                    type="button"
                    className="linkbtn"
                    style={{ textAlign: 'end' }}
                    disabled={saving}
                    onClick={() => (editKey === row.key ? void done() : open(row.key))}
                  >
                    {t(editKey === row.key ? 'settings.done' : 'settings.edit')}
                  </button>
                )}
              </div>
            ))}
          </Card>

          {admin && <RemoteAccessCard />}
          {admin && <WebsiteLinkCard />}

          {profile && (
            <Card>
              <div className="st-card__t">{t('v2.health.weekTitle')}</div>
              <div className="st-card__s">{t('v2.health.weekSub')}</div>
              <div className="st-days" role="group" aria-label={t('v2.health.weekTitle')}>
                {WEEK.map((py) => (
                  <button
                    key={py}
                    type="button"
                    className="st-day"
                    aria-pressed={profile.workingDays.includes(py)}
                    disabled={!admin || saving}
                    onClick={() => toggleDay(py)}
                  >
                    {dayName(py)}
                  </button>
                ))}
              </div>
            </Card>
          )}

          {profile && (
            <Card>
              <div className="st-card__t" style={{ marginBottom: 6 }}>{t('v2.health.recTitle')}</div>
              <div className="st-row">
                <div className="st-row__text">
                  <div className="st-row__l">{t('v2.health.clipL')}</div>
                  <div className="st-row__s">{t('v2.health.clipS')}</div>
                </div>
                <select
                  className="st-select"
                  value={profile.clipRetentionDays}
                  disabled={!admin || saving}
                  onChange={(e) => void save({ clipRetentionDays: Number(e.target.value) })}
                  aria-label={t('v2.health.clipL')}
                >
                  {profile.clipRetentionChoices.map((d) => (
                    <option key={d} value={d}>{t('v2.health.daysN', { n: n(d) })}</option>
                  ))}
                </select>
              </div>
              <div className="st-disk">
                {profile.diskTotalBytes ? (
                  <>
                    <div className="st-disk__track">
                      <div
                        className="st-disk__fill"
                        style={{ width: `${Math.min(100, Math.round(((profile.diskUsedBytes ?? 0) / profile.diskTotalBytes) * 100))}%` }}
                      />
                    </div>
                    <div className="st-disk__s">
                      {t('v2.health.disk', { used: bytes(profile.diskUsedBytes ?? 0), total: bytes(profile.diskTotalBytes) })}
                    </div>
                  </>
                ) : (
                  <div className="st-disk__s">{t('v2.health.diskUnread')}</div>
                )}
              </div>
              <div className="st-row">
                <div className="st-row__text">
                  <div className="st-row__l">{t('v2.health.tzL')}</div>
                  <div className="st-row__s">{t('v2.health.tzS')}</div>
                </div>
                <select
                  className="st-select"
                  value={profile.timezone}
                  disabled={!admin || saving}
                  onChange={(e) => void save({ timezone: e.target.value })}
                  aria-label={t('v2.health.tzL')}
                >
                  {profile.timezoneChoices.map((z) => (
                    <option key={z} value={z}>{tzLabel(z)}</option>
                  ))}
                </select>
              </div>
            </Card>
          )}
        </>
      )}

      {tab === 'cameras' && <CameraSources openId={openSource} />}

      {tab === 'ai' && <AiAnalysis />}

      {tab === 'alerts' && (
        <>
          <AlertSettingsCards />
          {profile && (
            <Card>
              <div className="st-card__t" style={{ marginBottom: 6 }}>{t('v2.health.delTitle')}</div>
              <div className="st-row">
                <div className="st-row__text">
                  <div className="st-row__l">{t('v2.health.quietL')}</div>
                  <div className="st-row__s">{t('v2.health.quietS')}</div>
                </div>
                <Toggle
                  on={profile.quietOn}
                  onToggle={() => { if (admin && !saving) void save({ quietOn: !profile.quietOn }); }}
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
                    disabled={!admin}
                    aria-label={t('v2.health.quietL')}
                    onBlur={(e) => { if (e.target.value && e.target.value !== profile.quietFrom) void save({ quietFrom: e.target.value }); }}
                  />
                  <span style={{ color: 'var(--tx3)', fontSize: 13 }}>{t('settings.to')}</span>
                  <input
                    className="st-time"
                    type="time"
                    defaultValue={profile.quietTo}
                    key={`to-${profile.quietTo}`}
                    disabled={!admin}
                    aria-label={t('settings.to')}
                    onBlur={(e) => { if (e.target.value && e.target.value !== profile.quietTo) void save({ quietTo: e.target.value }); }}
                  />
                </div>
              )}
              <div className="st-row">
                <div className="st-row__text">
                  <div className="st-row__l">{t('v2.health.repL')}</div>
                  <div className="st-row__s">{t('v2.health.repS')}</div>
                </div>
                <select
                  className="st-select"
                  value={profile.repeatMinutes}
                  disabled={!admin || saving}
                  onChange={(e) => void save({ repeatMinutes: Number(e.target.value) })}
                  aria-label={t('v2.health.repL')}
                >
                  {profile.repeatChoices.map((m) => (
                    <option key={m} value={m}>{t('v2.health.repOpt', { n: n(m) })}</option>
                  ))}
                </select>
              </div>
              {!admin && <div className="st-row__s" style={{ paddingTop: 8 }}>{t('v2.health.adminOnlyChange')}</div>}
            </Card>
          )}
        </>
      )}

      {tab === 'look' && (
        <>
          <Card>
            <div style={{ fontWeight: 700, fontSize: 15, marginBottom: 4 }}>{t('settings.appearance.title')}</div>
            <div className="st-row st-row--first" style={{ paddingTop: 9 }}>
              <div className="st-row__text">
                <div className="st-row__l">{t('settings.dark')}</div>
                <div className="st-row__s">{t('settings.dark.lead')}</div>
              </div>
              <Toggle on={dark} onToggle={toggle} label={t('settings.dark')} />
            </div>
            <div className="st-row">
              <div className="st-row__text">
                <div className="st-row__l">{t('settings.language')}</div>
                <div className="st-row__s">{t('v2.health.languageSub')}</div>
              </div>
              <div style={{ display: 'flex', gap: 6 }}>
                {LANGUAGES.map((k) => (
                  <button
                    key={k}
                    type="button"
                    className={`v2-lang${language === k ? ' v2-lang--on' : ''}${k === 'ar' ? ' v2-lang--ar' : ''}`}
                    onClick={() => setLanguage(k)}
                  >
                    {t(`settings.language.${k}`)}
                  </button>
                ))}
              </div>
            </div>
          </Card>
          <Card>
            <div className="st-row st-row--first">
              <div className="st-row__text">
                <div className="st-row__l">{t('v2.health.startL')}</div>
                <div className="st-row__s">{t('v2.health.startS')}</div>
              </div>
              <select
                className="st-select"
                value={start}
                aria-label={t('v2.health.startL')}
                onChange={(e) => {
                  const page = e.target.value as StartPage;
                  setStart(page);
                  setStartPage(page);
                }}
              >
                {startOptions.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
              </select>
            </div>
            <div className="st-row">
              <div className="st-row__text">
                <div className="st-row__l">{t('v2.health.soundL')}</div>
                <div className="st-row__s">{t('v2.health.soundS')}</div>
              </div>
              <Toggle
                on={sound}
                onToggle={() => { setSound(!sound); setAlertSound(!sound); }}
                label={t('v2.health.soundL')}
              />
            </div>
          </Card>
        </>
      )}
    </div>
  );
}
