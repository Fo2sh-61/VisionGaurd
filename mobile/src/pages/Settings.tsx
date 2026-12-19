import { useEffect, useRef, useState } from 'react';
import { Navigate, useLocation, useSearchParams } from 'react-router-dom';
import { useAccount } from '@/app/AuthContext';
import { WEEK, dayName as dayNameOf, settingId, zoneText } from '@/app/settingsIndex';
import { CARD_TAB, SETTINGS_TABS, asTab, homeOf, type CardName, type SettingsTab } from '@/app/settingsTabs';
import { useSettingFocus } from '@/app/useSettingFocus';
import { useSettingsWords, type SettingsWord } from '@/app/settingsWords';
import { useLanguage } from '@/app/LanguageContext';
import { useToast } from '@/app/ToastContext';
import { AlertSettingsCards } from '@/components/AlertSettings';
import { LoadError, Toggle } from '@/components/ui';
import { PageHead } from '@/components/v2/PageHead';
import { Segmented } from '@/components/v2/Segmented';
import { ParentsCards } from '@/components/settings/ParentsCards';
import { Section } from '@/components/settings/SettingsParts';
import { getSchoolProfile, updateSiteSettings } from '@/services/api';
import { formatDayMonthYear } from '@/services/format';
import type { SchoolProfile, SiteSettingsUpdate } from '@/services/wire';
import '@/styles/health.css';
import '@/styles/settings.css';
import '@/styles/nursery/settings.css';

/*  Settings on a phone (Manager only; the route says so).
 *
 *  Four tabs, as on the console: General, Alerts, Parents, Reports. The tab is
 *  in the address (`?tab=`, General by default); `?only=<card>` draws one card
 *  alone with no tabs. The camera, AI analysis, remote access and website cards
 *  are on System health now; an old link to them lands there. Same reads, same
 *  writes, same words. A typed value is never shown as saved until the engine
 *  has said so; a refused save keeps the row open with what was typed. A
 *  phone's date and time pickers take focus away from the row while they are
 *  open, so a save on blur only sends what has actually been changed; Done
 *  always sends. Appearance and language live on My account, not here. */

type ProfileKey = 'name' | 'hours' | 'calendar' | 'cutoff' | 'arrival' | 'pickup' | 'ratio';

/** Each profile row's anchor (app/settingsIndex.ts); the target ratio is new
 *  and has no search entry yet. */
const ROW_ID: Record<ProfileKey, string> = {
  name: settingId('nursery-name'), hours: settingId('hours'), calendar: settingId('term'),
  cutoff: settingId('late-cutoff'), arrival: settingId('arrival-window'), pickup: settingId('pickup-window'),
  ratio: 'setting-default-target-ratio',
};

const TAB_WORD: Record<SettingsTab, SettingsWord> = {
  general: 'tabGeneral', alerts: 'tabAlerts', parents: 'tabParents', reports: 'tabReports',
};

/** The page. An old link to the Cameras or AI tab, or a search result for a
 *  card that moved, goes to System health, where those cards are now. */
export function Settings() {
  const [params] = useSearchParams();
  const tab = params.get('tab');
  const focus = params.get('focus');
  const source = params.get('source');
  const moved = homeOf(focus) === 'system';
  if (tab === 'cameras' || tab === 'ai' || moved) {
    const query = new URLSearchParams();
    if (source) query.set('source', source);
    if (moved && focus) query.set('focus', focus);
    const q = query.toString();
    return <Navigate to={`/system${q ? `?${q}` : ''}`} replace />;
  }
  return <SettingsPage />;
}

function SettingsPage() {
  const { language, t } = useLanguage();
  const w = useSettingsWords();
  const toast = useToast();
  // A hint only: the page is the Manager's (the route says so), and the
  // engine refuses a non-manager's write whatever this page shows.
  const admin = useAccount().role === 'admin';
  const [params, setParams] = useSearchParams();
  const { hash, key: visit } = useLocation();
  const focus = params.get('focus');
  const only = params.get('only') as CardName | null;
  // A search result opens the tab its row is on.
  const focusHome = homeOf(focus);
  const tab: SettingsTab = focusHome && focusHome !== 'system' ? focusHome : asTab(params.get('tab'));
  const single = !!(only && only in CARD_TAB);
  /** Is this card drawn: alone when `?only=` names it, else on its own tab. */
  const on = (card: CardName) => (single ? only === card : CARD_TAB[card] === tab);

  const [profile, setProfile] = useState<SchoolProfile | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);

  const ready = !admin || profile !== null || loadError !== null;
  useSettingFocus(focus, ready, visit);

  // An old `/settings#reports` link opens the Reports tab.
  const hashHandled = useRef(false);
  useEffect(() => {
    if (admin && hash === '#reports' && !hashHandled.current) {
      hashHandled.current = true;
      setParams({ tab: 'reports' }, { replace: true });
    }
  }, [admin, hash, setParams]);

  const [editKey, setEditKey] = useState<ProfileKey | null>(null);
  // What the open row is being changed to. Sent when the person presses Done.
  const draft = useRef<SiteSettingsUpdate>({});
  const edit = (patch: SiteSettingsUpdate) => {
    draft.current = { ...draft.current, ...patch };
  };
  const [saveError, setSaveError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  // The save in flight, if any. Tapping Done blurs the field first, and the
  // blur starts a save: Done then waits for that one instead of being lost.
  const pending = useRef<Promise<boolean> | null>(null);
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

  /** Send whatever has been typed. Called when focus leaves the row, and again
   *  by Done. A refused save puts the typed values back. */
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

  const n = (v: number) => v.toLocaleString(language === 'ar' ? 'ar-EG' : 'en-GB');
  const dayName = (py: number) => dayNameOf(py, language);
  const tzLabel = (zone: string) => zoneText(zone, t);
  const toggleDay = (py: number) => {
    if (!profile || !admin || saving) return;
    const working = profile.workingDays.includes(py);
    if (working && profile.workingDays.length === 1) return;   // a week of no days cannot be saved
    void save({ workingDays: working ? profile.workingDays.filter((d) => d !== py) : [...profile.workingDays, py] });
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
          // Through the catalogue so the two dates stay isolated from the
          // Arabic around them.
          display: profile.termFrom && profile.termTo
            ? t('v2.settings.termRange', {
                from: formatDayMonthYear(profile.termFrom, language),
                to: formatDayMonthYear(profile.termTo, language),
              })
            : t('settings.calendarNotSet'),
        },
        { key: 'cutoff', label: t('v2.settings.fieldCutoff'), display: profile.lateCutoff },
        // The door windows: drawn only when the engine sent them, since a row
        // for a value nobody can read would be a dead control.
        ...(profile.pickupWindow ? [{
          key: 'pickup' as const,
          label: t('v2.pickup.settingsPickup'),
          display: t('v2.settings.hoursRange', { from: profile.pickupWindow.from, to: profile.pickupWindow.to }),
        }] : []),
        ...(profile.defaultTargetRatio !== undefined ? [{
          key: 'ratio' as const,
          label: w('ratioL'),
          display: w('ratioValue', { n: n(profile.defaultTargetRatio) }),
        }] : []),
        ...(profile.arrivalWindow ? [{
          key: 'arrival' as const,
          label: t('v2.pickup.settingsArrival'),
          display: t('v2.settings.hoursRange', { from: profile.arrivalWindow.from, to: profile.arrivalWindow.to }),
        }] : []),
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

  // A door window is sent with both ends together: the engine checks them as
  // one window, so changing one end sends the other as it stands.
  const windowInput = (kind: 'arrivalWindow' | 'pickupWindow', end: 'from' | 'to', autoFocus = false) => {
    const now = () => draft.current[kind] ?? profile?.[kind] ?? { from: '', to: '' };
    return (
      <input
        className="input set-input"
        type="time"
        dir="ltr"
        autoFocus={autoFocus}
        defaultValue={now()[end]}
        onChange={(e) => e.target.value && edit({ [kind]: { ...now(), [end]: e.target.value } })}
      />
    );
  };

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

  // Quiet hours and how often a repeat may be sent: real engine settings, kept
  // next to the Alerts card they belong to.
  const deliveryCard = profile && (
    <section className="pcard set-card" id={settingId('section-delivery')}>
      <div className="set-title">{t('v2.health.delTitle')}</div>
      <div className="set-line" id={settingId('quiet-hours')}>
        <div className="set-line__text">
          <div className="set-name">{t('v2.health.quietL')}</div>
          <div className="set-sub">{t('v2.health.quietS')}</div>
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
            dir="ltr"
            defaultValue={profile.quietFrom}
            key={`from-${profile.quietFrom}`}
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
            aria-label={t('settings.to')}
            onBlur={(e) => { if (e.target.value && e.target.value !== profile.quietTo) void save({ quietTo: e.target.value }); }}
          />
        </div>
      )}
      <div className="set-line set-line--stack" id={settingId('repeat-alert')}>
        <div className="set-line__text">
          <div className="set-name">{t('v2.health.repL')}</div>
          <div className="set-sub">{t('v2.health.repS')}</div>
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
    </section>
  );

  return (
    <div className="set-page ns-settings">
      <LoadError error={loadError} onRetry={() => setTick((k) => k + 1)} />
      {!single && <PageHead title={t('v2.settings.title')} lead={t('v2.settings.leadManager')} />}
      {!single && (
        <Segmented<SettingsTab>
          tabs
          label={w('tabsLabel')}
          value={tab}
          onChange={(next) => setParams(next === 'general' ? {} : { tab: next }, { replace: true })}
          options={SETTINGS_TABS.map((k) => ({ value: k, label: w(TAB_WORD[k]) }))}
        />
      )}

      {saveError && <div className="set-err" role="alert">{saveError}</div>}

      {/* ---------------------------------------------------------- General */}
      {on('profile') && (
        <Section anchor="section-profile" title={t('v2.settings.profileTitle')} lead={t('v2.settings.profileSub')}>
          {rows.map((row) => {
            const editing = editKey === row.key;
            return (
              <div key={row.key} className="set-prow" id={ROW_ID[row.key]}>
                <span className="set-prow__label">{row.label}</span>
                <button
                  type="button"
                  className="linkbtn set-prow__act"
                  disabled={saving}
                  onClick={() => (editing ? void done() : open(row.key))}
                >
                  {t(editing ? 'settings.done' : 'settings.edit')}
                </button>

                {editing && profile ? (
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
                    {row.key === 'arrival' && (
                      <>
                        {windowInput('arrivalWindow', 'from', true)}
                        <span className="set-to">{t('settings.to')}</span>
                        {windowInput('arrivalWindow', 'to')}
                      </>
                    )}
                    {row.key === 'pickup' && (
                      <>
                        {windowInput('pickupWindow', 'from', true)}
                        <span className="set-to">{t('settings.to')}</span>
                        {windowInput('pickupWindow', 'to')}
                      </>
                    )}
                    {row.key === 'ratio' && (
                      <>
                        <input
                          className="input set-input"
                          type="number"
                          inputMode="numeric"
                          dir="ltr"
                          min={1}
                          max={20}
                          step={1}
                          autoFocus
                          defaultValue={profile.defaultTargetRatio}
                          aria-label={w('ratioL')}
                          onChange={(e) => e.target.value && edit({ defaultTargetRatio: Number(e.target.value) })}
                        />
                        <span className="set-sub">{w('ratioHelp')}</span>
                      </>
                    )}
                  </div>
                ) : (
                  <span className="set-prow__value">{row.display}</span>
                )}
              </div>
            );
          })}
          {profile && (
            <div className="set-line set-line--stack" id={settingId('time-zone')}>
              <div className="set-line__text">
                <div className="set-name">{t('v2.health.tzL')}</div>
                <div className="set-sub">{t('v2.health.tzS')}</div>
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
      )}

      {on('week') && profile && (
        <section className="pcard set-card" id={settingId('working-days')}>
          <div className="set-title">{w('weekT')}</div>
          <div className="set-lead">{w('weekS')}</div>
          <div className="ns-week" role="group" aria-label={w('weekT')}>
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
        </section>
      )}

      {on('recordings') && profile && (
        <section className="pcard set-card" id={settingId('section-recording')}>
          <div className="set-title">{w('recT')}</div>
          <div className="set-line set-line--stack" id={settingId('clip-retention')}>
            <div className="set-line__text">
              <div className="set-name">{w('keepL')}</div>
              <div className="set-sub">{w('keepS')}</div>
            </div>
            <select
              className="st-select"
              value={profile.clipRetentionDays}
              disabled={saving}
              onChange={(e) => void save({ clipRetentionDays: Number(e.target.value) })}
              aria-label={w('keepL')}
            >
              {profile.clipRetentionChoices.map((d) => (
                <option key={d} value={d}>{t('v2.health.daysN', { n: n(d) })}</option>
              ))}
            </select>
          </div>
          {profile.unknownPictureDays !== undefined && (profile.unknownPictureChoices ?? []).length > 0 && (
            <div className="set-line set-line--stack" id={settingId('unknown-pictures')}>
              <div className="set-line__text">
                <div className="set-name">{t('v2.pickup.settingsPicDays')}</div>
                <div className="set-sub">{t('v2.pickup.settingsPicDaysSub')}</div>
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
        </section>
      )}

      {/* ----------------------------------------------------------- Alerts */}
      {on('alerts') && (
        <AlertSettingsCards afterRules={on('delivery') && !single ? deliveryCard : null} />
      )}
      {single && on('delivery') && deliveryCard}

      {/* ---------------------------------------------------------- Parents */}
      {(tab === 'parents' || single) && (
        <ParentsCards profile={profile} saving={saving} save={save} show={(card) => on(card)} />
      )}

      {/* ---------------------------------------------------------- Reports */}
      {on('reports') && (
        <Section id="reports" anchor="section-reports" title={t('v2.settings.reportsTitle')} lead={t('v2.settings.reportsLead')}>
          {profile && profile.dailyReportTime !== undefined && profile.weeklyReportTime !== undefined ? (
            <>
              {([
                ['daily', 'v2.report.set.dailyL', 'v2.report.set.dailyS', profile.dailyReportTime, 'dailyReportTime', 'daily-report-time'],
                ['weekly', 'v2.report.set.weeklyL', 'v2.report.set.weeklyS', profile.weeklyReportTime, 'weeklyReportTime', 'weekly-report-time'],
              ] as const).map(([id, label, sub, time, field, anchor]) => (
                <div className="set-line set-line--stack" key={id} id={settingId(anchor)}>
                  <div className="set-line__text">
                    <div className="set-name">{t(label)}</div>
                    <div className="set-sub">{t(sub)}</div>
                  </div>
                  <input
                    className="st-time ns-time"
                    type="time"
                    dir="ltr"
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
              {/* The console's two preview links open report pages the phone
                  does not have, so they are not drawn here. */}
              <div className="set-line set-line--stack" id={settingId('report-email')}>
                <div className="set-line__text">
                  <div className="set-name">{t('v2.report.set.emailL')}</div>
                  <div className="set-sub">{t('v2.report.set.emailS')}</div>
                </div>
              </div>
            </>
          ) : (
            <div className="set-note" role="status">{t('v2.report.set.noProfile')}</div>
          )}
        </Section>
      )}

      {on('privacy') && (
        <Section title={w('privacyT')}>
          <div className="set-note" role="status">{t('v2.settings.privacyNotice')}</div>
        </Section>
      )}
    </div>
  );
}
