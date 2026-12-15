import { useEffect, useRef, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { useAccount } from '@/app/AuthContext';
import { useLanguage } from '@/app/LanguageContext';
import { useTheme } from '@/app/ThemeContext';
import { useToast } from '@/app/ToastContext';
import { AlertSettingsCards } from '@/components/AlertSettings';
import { PhoneNotifications } from '@/components/PhoneNotifications';
import { AiAnalysis } from '@/components/AiAnalysis';
import { CameraSources } from '@/components/CameraSources';
import { WebsiteLinkCard } from '@/components/WebsiteLinkCard';
import { LoadError, Toggle } from '@/components/ui';
import { LANGUAGES } from '@/i18n';
import { getCameraSources, getSchoolProfile, getSystemHealth, updateSiteSettings } from '@/services/api';
import { analysisView, type SettingsTab } from '@/app/healthView';
import { useAsync } from '@/app/useAsync';
import {
  alertSound, setAlertSound, setStartPage, startPage, type StartPage,
} from '@/app/devicePrefs';
import type { MessageKey } from '@/i18n/keys';
import '@/styles/health.css';
import { formatDayMonthYear } from '@/services/format';
import type { SchoolProfile, SiteSettingsUpdate } from '@/services/wire';
import '@/styles/settings.css';

/*  Settings on a phone (spec 030, slice 3).
 *
 *  Same reads, writes and wording as the console's Settings, laid out for a
 *  thumb: the site profile (editable by an administrator, read-only for IT),
 *  the alert cards, then Appearance. The back header already names the page,
 *  so there is no heading here, only the lead.
 *
 *  The profile shows what the engine answered with and nothing else: a typed
 *  value is never shown as saved until the engine has said so, and a refused
 *  save keeps the row open with what was typed. A phone's date and time
 *  pickers take focus away from the row while they are open, so a save on
 *  blur only sends what has actually been changed (an empty draft sends
 *  nothing); Done always sends. */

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

export function Settings() {
  const { dark, toggle } = useTheme();
  const { language, setLanguage, t } = useLanguage();
  const toast = useToast();
  // A hint for what to draw. The engine refuses a non-administrator's write.
  const admin = useAccount().role === 'admin';
  const [params, setParams] = useSearchParams();
  const tab: SettingsTab = (TABS.find((x) => x.key === params.get('tab'))?.key) ?? 'general';
  const openSource = params.get('source');
  const goTab = (key: SettingsTab) => setParams(key === 'general' ? {} : { tab: key }, { replace: true });
  // The numbers on the tabs, read from the engine, never guessed.
  const sourcesNow = useAsync(() => (admin ? getCameraSources() : Promise.resolve([])), [admin], [], 15_000);
  const healthNow = useAsync(
    () => (admin ? getSystemHealth(language) : Promise.resolve(null)),
    [language, admin], null, 15_000);
  const badCams = sourcesNow.data.filter((s) => s.enabled && s.status !== 'ok').length;
  const behind = analysisView(t, healthNow.data, sourcesNow.data).tone === 'bad' ? 1 : 0;
  const [start, setStart] = useState<StartPage>(startPage);
  const [sound, setSound] = useState(alertSound);

  const [profile, setProfile] = useState<SchoolProfile | null>(null);
  const [editKey, setEditKey] = useState<ProfileKey | null>(null);
  const draft = useRef<SiteSettingsUpdate>({});
  const edit = (patch: SiteSettingsUpdate) => {
    draft.current = { ...draft.current, ...patch };
  };
  const [saveError, setSaveError] = useState<string | null>(null);
  // The save in flight, if any. Tapping Done blurs the field first, and the
  // blur starts a save: Done then waits for that one instead of being lost
  // behind a disabled button (a dropped tap left the row open).
  const pending = useRef<Promise<boolean> | null>(null);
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

  /** Send a change; show the profile only as the engine returned it. */
  async function save(change: SiteSettingsUpdate): Promise<boolean> {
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

  async function commit(): Promise<boolean> {
    if (pending.current && !(await pending.current)) return false;
    const change = draft.current;
    if (Object.keys(change).length === 0) return true;
    draft.current = {};
    const sending = save(change);
    pending.current = sending;
    const ok = await sending;
    if (pending.current === sending) pending.current = null;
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
          // Through the catalogue so the two dates stay isolated from the
          // Arabic around them.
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

  const timeInput = (value: string, field: 'hoursFrom' | 'hoursTo' | 'lateCutoff', autoFocus = false) => (
    <input
      className="input set-input"
      type="time"
      dir="ltr"
      autoFocus={autoFocus}
      defaultValue={value}
      onChange={(e) => e.target.value && edit({ [field]: e.target.value })}
    />
  );

  const dateInput = (value: string, field: 'termFrom' | 'termTo', autoFocus = false) => (
    <input
      className="input set-input"
      type="date"
      dir="ltr"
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
    if (!profile || !admin) return;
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
    <div className="set-page">
      <LoadError error={loadError} onRetry={() => setTick((k) => k + 1)} />
      <p className="plead">{t('settings.lead')}</p>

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

      {saveError && tab !== 'general' && <div className="set-err" role="alert">{saveError}</div>}

      {tab === 'general' && profile && (
        <>
          <section className="pcard set-card">
            <div className="set-title">{t('settings.profile.title')}</div>
            <div className="set-lead">{t(admin ? 'v2.health.stSaved' : 'settings.profile.adminOnly')}</div>
            {saveError && <div className="set-err" role="alert">{saveError}</div>}

            {rows.map((row) => {
              const editing = editKey === row.key;
              return (
                <div key={row.key} className="set-prow">
                  <span className="set-prow__label">{row.label}</span>
                  {admin && (
                    <button
                      type="button"
                      className="linkbtn set-prow__act"
                      onClick={() => (editing ? void done() : open(row.key))}
                    >
                      {t(editing ? 'settings.done' : 'settings.edit')}
                    </button>
                  )}
                  {editing ? (
                    <div
                      className="set-prow__edit"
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
                          className="input set-input"
                          autoFocus
                          defaultValue={profile.name}
                          onChange={(e) => edit({ name: e.target.value })}
                        />
                      )}
                      {row.key === 'hours' && (
                        <>
                          {timeInput(profile.hoursFrom, 'hoursFrom', true)}
                          <span className="set-to">{t('settings.to')}</span>
                          {timeInput(profile.hoursTo, 'hoursTo')}
                        </>
                      )}
                      {row.key === 'calendar' && (
                        <>
                          {dateInput(profile.termFrom, 'termFrom', true)}
                          <span className="set-to">{t('settings.to')}</span>
                          {dateInput(profile.termTo, 'termTo')}
                        </>
                      )}
                      {row.key === 'cutoff' && timeInput(profile.lateCutoff, 'lateCutoff', true)}
                    </div>
                  ) : (
                    <span className="set-prow__value">{row.display}</span>
                  )}
                </div>
              );
            })}
          </section>

          <section className="pcard set-card">
            <div className="set-title">{t('v2.health.weekTitle')}</div>
            <div className="set-lead">{t('v2.health.weekSub')}</div>
            <div className="st-days" role="group" aria-label={t('v2.health.weekTitle')}>
              {WEEK.map((py) => (
                <button
                  key={py}
                  type="button"
                  className="st-day"
                  aria-pressed={profile.workingDays.includes(py)}
                  disabled={!admin}
                  onClick={() => toggleDay(py)}
                >
                  {dayName(py)}
                </button>
              ))}
            </div>
          </section>

          <section className="pcard set-card">
            <div className="set-title">{t('v2.health.recTitle')}</div>
            <div className="set-line set-line--stack">
              <div className="set-line__text">
                <div className="set-name">{t('v2.health.clipL')}</div>
                <div className="set-sub">{t('v2.health.clipS')}</div>
              </div>
              <select
                className="st-select"
                value={profile.clipRetentionDays}
                disabled={!admin}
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
            <div className="set-line set-line--stack">
              <div className="set-line__text">
                <div className="set-name">{t('v2.health.tzL')}</div>
                <div className="set-sub">{t('v2.health.tzS')}</div>
              </div>
              <select
                className="st-select"
                value={profile.timezone}
                disabled={!admin}
                onChange={(e) => void save({ timezone: e.target.value })}
                aria-label={t('v2.health.tzL')}
              >
                {profile.timezoneChoices.map((z) => (
                  <option key={z} value={z}>{tzLabel(z)}</option>
                ))}
              </select>
            </div>
          </section>
          {admin && <WebsiteLinkCard />}
        </>
      )}

      {tab === 'cameras' && (
        <div className="legacy">
          <CameraSources openId={openSource} />
        </div>
      )}

      {tab === 'ai' && (
        <div className="legacy">
          <AiAnalysis />
        </div>
      )}

      {tab === 'alerts' && (
        <>
          {/* This person's own phone first: anyone may ask for notifications;
              an administrator switches the phone on, in the list below. */}
          <PhoneNotifications />
          <AlertSettingsCards />
          {profile && (
            <section className="pcard set-card">
              <div className="set-title">{t('v2.health.delTitle')}</div>
              <div className="set-line">
                <div className="set-line__text">
                  <div className="set-name">{t('v2.health.quietL')}</div>
                  <div className="set-sub">{t('v2.health.quietS')}</div>
                </div>
                <Toggle
                  on={profile.quietOn}
                  onToggle={() => { if (admin) void save({ quietOn: !profile.quietOn }); }}
                  label={t('v2.health.quietL')}
                />
              </div>
              {profile.quietOn && (
                <div className="st-quiet">
                  <input
                    className="st-time"
                    type="time"
                    dir="ltr"
                    defaultValue={profile.quietFrom}
                    key={`from-${profile.quietFrom}`}
                    disabled={!admin}
                    aria-label={t('v2.health.quietL')}
                    onBlur={(e) => { if (e.target.value && e.target.value !== profile.quietFrom) void save({ quietFrom: e.target.value }); }}
                  />
                  <span className="set-to">{t('settings.to')}</span>
                  <input
                    className="st-time"
                    type="time"
                    dir="ltr"
                    defaultValue={profile.quietTo}
                    key={`to-${profile.quietTo}`}
                    disabled={!admin}
                    aria-label={t('settings.to')}
                    onBlur={(e) => { if (e.target.value && e.target.value !== profile.quietTo) void save({ quietTo: e.target.value }); }}
                  />
                </div>
              )}
              <div className="set-line set-line--stack">
                <div className="set-line__text">
                  <div className="set-name">{t('v2.health.repL')}</div>
                  <div className="set-sub">{t('v2.health.repS')}</div>
                </div>
                <select
                  className="st-select"
                  value={profile.repeatMinutes}
                  disabled={!admin}
                  onChange={(e) => void save({ repeatMinutes: Number(e.target.value) })}
                  aria-label={t('v2.health.repL')}
                >
                  {profile.repeatChoices.map((m) => (
                    <option key={m} value={m}>{t('v2.health.repOpt', { n: n(m) })}</option>
                  ))}
                </select>
              </div>
              {!admin && <div className="set-note">{t('v2.health.adminOnlyChange')}</div>}
            </section>
          )}
        </>
      )}

      {tab === 'look' && (
        <>
          <section className="pcard set-card">
            <div className="set-title">{t('settings.appearance.title')}</div>
            <div className="set-line">
              <div className="set-line__text">
                <div className="set-name">{t('settings.dark')}</div>
                <div className="set-sub">{t('settings.dark.lead')}</div>
              </div>
              <Toggle on={dark} onToggle={toggle} label={t('settings.dark')} />
            </div>
            <div className="set-line set-line--stack">
              <div className="set-line__text">
                <div className="set-name">{t('settings.language')}</div>
                <div className="set-sub">{t('v2.health.languageSub')}</div>
              </div>
              <div className="set-lang" role="group" aria-label={t('settings.language')}>
                {LANGUAGES.map((k) => (
                  <button
                    key={k}
                    type="button"
                    className={`chip-btn ${language === k ? 'chip-btn--on' : 'chip-btn--off'}`}
                    aria-pressed={language === k}
                    onClick={() => setLanguage(k)}
                  >
                    {t(`settings.language.${k}`)}
                  </button>
                ))}
              </div>
            </div>
          </section>
          <section className="pcard set-card">
            <div className="set-line set-line--stack">
              <div className="set-line__text">
                <div className="set-name">{t('v2.health.startL')}</div>
                <div className="set-sub">{t('v2.health.startS')}</div>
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
            <div className="set-line">
              <div className="set-line__text">
                <div className="set-name">{t('v2.health.soundL')}</div>
                <div className="set-sub">{t('v2.health.soundS')}</div>
              </div>
              <Toggle
                on={sound}
                onToggle={() => { setSound(!sound); setAlertSound(!sound); }}
                label={t('v2.health.soundL')}
              />
            </div>
          </section>
        </>
      )}
    </div>
  );
}
