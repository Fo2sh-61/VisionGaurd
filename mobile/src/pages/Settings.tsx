import { useEffect, useRef, useState, type ReactNode } from 'react';
import { useLocation, useSearchParams } from 'react-router-dom';
import { useAccount } from '@/app/AuthContext';
import { WEEK, dayName as dayNameOf, daysText, isFocusKey, settingId, zoneText, type SectionKey } from '@/app/settingsIndex';
import { useLanguage } from '@/app/LanguageContext';
import { useToast } from '@/app/ToastContext';
import { useAsync } from '@/app/useAsync';
import { AlertSettingsCards } from '@/components/AlertSettings';
import { AiAnalysis } from '@/components/AiAnalysis';
import { CameraSources } from '@/components/CameraSources';
import { WebsiteLinkCard } from '@/components/WebsiteLinkCard';
import { Badge, LoadError, Toggle } from '@/components/ui';
import { PageHead } from '@/components/v2/PageHead';
import { getRemoteLink, getSchoolProfile, updateSiteSettings } from '@/services/api';
import { formatDayMonthYear } from '@/services/format';
import type { RemoteLink, SchoolProfile, SiteSettingsUpdate } from '@/services/wire';
import '@/styles/health.css';
import '@/styles/settings.css';
import '@/styles/nursery/settings.css';

/*  Settings on a phone (Manager only; the route says so).
 *
 *  The console's page, one column of cards in the console's order: nursery
 *  profile, Alerts (with delivery after the rules and the WhatsApp note after
 *  the recipients), Reports, Privacy, then Cameras & recorders, AI analysis,
 *  Remote access, Website link and Recording. Same reads, same writes, same
 *  words. A typed value is never shown as saved until the engine has said so;
 *  a refused save keeps the row open with what was typed. A phone's date and
 *  time pickers take focus away from the row while they are open, so a save
 *  on blur only sends what has actually been changed; Done always sends.
 *  Appearance and language live on My account, not here. */

type ProfileKey = 'name' | 'hours' | 'days' | 'calendar' | 'cutoff' | 'arrival' | 'pickup';

/** Each profile row's key in the settings table (app/settingsIndex.ts). */
const ROW_ID = {
  name: 'nursery-name', hours: 'hours', days: 'working-days', calendar: 'term',
  cutoff: 'late-cutoff', arrival: 'arrival-window', pickup: 'pickup-window',
} as const;

/** One whole-width card with the design's title and lead. */
function Section({ title, lead, children, id, anchor }: {
  title: string; lead?: string; children: ReactNode; id?: string; anchor?: SectionKey;
}) {
  return (
    <div id={id}>
      <section className="pcard set-card" id={anchor && settingId(anchor)}>
        <div className="set-title">{title}</div>
        {lead && <div className="set-lead">{lead}</div>}
        {children}
      </section>
    </div>
  );
}

/** Settings > Remote access (spec 020): the two links that open this site from
 *  outside, through the relay, and the site's fingerprint. Says plainly why
 *  when there is nothing to show; never invents a link. */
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
    <div className="set-line set-line--stack">
      <div className="set-line__text">
        <div className="set-name">{label}</div>
        <div className="set-sub ns-mono" dir="ltr">{value}</div>
      </div>
      {value && (
        <button type="button" className="chip-btn chip-btn--off ns-copy" onClick={() => void copy(value)}>
          {t('v2.remote.copy')}
        </button>
      )}
    </div>
  );

  return (
    <section className="pcard set-card" id={settingId('section-remote')}>
      <div className="set-title">{t('v2.remote.cardTitle')}</div>
      <div className="set-lead">{t('v2.remote.cardLead')}</div>
      <LoadError error={link.error} onRetry={link.reload} />
      {link.loading && !data && !link.error && (
        <div className="set-sub">{t('v2.remote.loading')}</div>
      )}
      {data && !data.configured && (
        <div className="ns-why">
          <Badge tone="warn" glyph="!">{t('v2.remote.notSetUp')}</Badge>
          <span>{data.reason ?? t('v2.remote.noReason')}</span>
        </div>
      )}
      {data && data.configured && (
        <>
          {row(t('v2.remote.phoneLink'), data.phone)}
          {row(t('v2.remote.consoleLink'), data.console)}
          <div className="set-line set-line--stack">
            <div className="set-line__text">
              <div className="set-name">{t('v2.remote.fingerprint')}</div>
              <div className="set-sub ns-mono" dir="ltr">{data.fingerprint}</div>
              <div className="set-sub">{t('v2.remote.fingerprintNote')}</div>
            </div>
          </div>
        </>
      )}
    </section>
  );
}

export function Settings() {
  const { language, t } = useLanguage();
  const toast = useToast();
  // A hint only: the page is the Manager's (the route says so), and the
  // engine refuses a non-manager's write whatever this page shows.
  const admin = useAccount().role === 'admin';
  const [params] = useSearchParams();
  const { hash, key: visit } = useLocation();
  // Old links (`?tab=cameras&source=...`, `?tab=ai`) land on the Cameras &
  // recorders section at the foot of the page.
  const wantCameras = params.get('tab') === 'cameras' || params.get('tab') === 'ai';
  const openSource = params.get('source');
  const camerasRef = useRef<HTMLDivElement | null>(null);
  const [profile, setProfile] = useState<SchoolProfile | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const focus = params.get('focus');
  // Again once the profile has loaded: the sections above it grow then.
  useEffect(() => {
    if (admin && wantCameras) camerasRef.current?.scrollIntoView({ block: 'start' });
  }, [admin, wantCameras, profile]);

  useEffect(() => {
    if (admin && hash === '#reports') document.getElementById('reports')?.scrollIntoView({ block: 'start' });
  }, [admin, hash, profile]);

  // `/settings?focus=<key>` (from search) lands on one row or section and
  // lights it. The sections above it grow while the profile and the alert
  // rules load, so it waits for the profile, scrolls, and looks again twice in
  // case the page moved, unless the person has scrolled. A key Settings does
  // not know, or a row this role does not draw, lights nothing.
  const ready = !admin || profile !== null || loadError !== null;
  useEffect(() => {
    if (!isFocusKey(focus) || !ready) return;
    let cleanup: (() => void) | null = null;
    let poll: number | undefined;
    const land = (el: HTMLElement) => {
      el.scrollIntoView({ block: 'start' });
      el.classList.remove('set-focus');
      void el.offsetWidth;   // so a second landing on the same row pulses again
      el.classList.add('set-focus');
      let moved = false;
      const stop = () => { moved = true; };
      const events = ['wheel', 'touchstart', 'keydown', 'pointerdown'] as const;
      events.forEach((e) => window.addEventListener(e, stop, { passive: true }));
      const again = [350, 900].map((ms) => window.setTimeout(() => {
        if (!moved) el.scrollIntoView({ block: 'start' });
      }, ms));
      cleanup = () => {
        again.forEach(window.clearTimeout);
        events.forEach((e) => window.removeEventListener(e, stop));
        el.classList.remove('set-focus');
      };
    };
    const first = document.getElementById(settingId(focus));
    if (first) land(first);
    else {
      let tries = 0;
      poll = window.setInterval(() => {
        const el = document.getElementById(settingId(focus));
        if (el) { window.clearInterval(poll); land(el); }
        else if (++tries >= 40) window.clearInterval(poll);   // 6 s: a row this role does not draw
      }, 150);
    }
    return () => {
      if (poll !== undefined) window.clearInterval(poll);
      cleanup?.();
    };
  }, [focus, ready, visit]);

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
  const daysDisplay = (days: number[]) => daysText(days, language, t);
  const tzLabel = (zone: string) => zoneText(zone, t);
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

  const rows: { key: ProfileKey; label: string; display: string }[] = profile
    ? [
        { key: 'name', label: t('v2.settings.fieldName'), display: profile.name || t('settings.calendarNotSet') },
        {
          key: 'hours',
          label: t('v2.settings.fieldHours'),
          display: t('v2.settings.hoursRange', { from: profile.hoursFrom, to: profile.hoursTo }),
        },
        { key: 'days', label: t('v2.settings.fieldDays'), display: daysDisplay(profile.workingDays) },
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

  // Parent messages by WhatsApp. Nothing sends them, so the card says that and
  // shows no connect button, switch, preview or test.
  const whatsappCard = (
    <Section title={t('v2.settings.waTitle')} lead={t('v2.settings.waLead')}>
      <div className="ns-wa" role="status">
        <span className="ns-wa__dot" aria-hidden />
        {t('v2.settings.waStatus')}
      </div>
      <div className="set-sub ns-gap">{t('v2.settings.waWhy')}</div>
      <div className="set-note">{t('v2.settings.waNote')}</div>
    </Section>
  );

  return (
    <div className="set-page ns-settings">
      <LoadError error={loadError} onRetry={() => setTick((k) => k + 1)} />
      <PageHead title={t('v2.settings.title')} lead={t('v2.settings.leadManager')} />

      {saveError && <div className="set-err" role="alert">{saveError}</div>}

      <Section anchor="section-profile" title={t('v2.settings.profileTitle')} lead={t('v2.settings.profileSub')}>
        {rows.map((row) => {
          const editing = editKey === row.key;
          return (
            <div key={row.key} className="set-prow" id={settingId(ROW_ID[row.key])}>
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
                  {row.key === 'days' && (
                    <div className="st-days" role="group" aria-label={t('v2.settings.fieldDays')}>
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
                </div>
              ) : (
                <span className="set-prow__value">{row.display}</span>
              )}
            </div>
          );
        })}
      </Section>

      <AlertSettingsCards afterRules={deliveryCard} afterRecipients={whatsappCard} />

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

      <Section title={t('v2.settings.privacyTitle')}>
        <div className="set-note" role="status">{t('v2.settings.privacyNotice')}</div>
      </Section>

      {/* Where the old Cameras and AI analysis tabs went. System health links
          here (`?tab=cameras&source=`, `?tab=ai`). */}
      <div ref={camerasRef} className="ns-cams">
        <Section anchor="section-cameras" title={t('v2.settings.camerasTitle')} lead={t('v2.settings.camerasLead')}>
          <span />
        </Section>
        <div className="legacy"><CameraSources openId={openSource} /></div>
        <div className="legacy"><AiAnalysis /></div>
        <RemoteAccessCard />
        <WebsiteLinkCard />
        {profile && (
          <section className="pcard set-card" id={settingId('section-recording')}>
            <div className="set-title">{t('v2.health.recTitle')}</div>
            <div className="set-line set-line--stack" id={settingId('clip-retention')}>
              <div className="set-line__text">
                <div className="set-name">{t('v2.health.clipL')}</div>
                <div className="set-sub">{t('v2.health.clipS')}</div>
              </div>
              <select
                className="st-select"
                value={profile.clipRetentionDays}
                disabled={saving}
                onChange={(e) => void save({ clipRetentionDays: Number(e.target.value) })}
                aria-label={t('v2.health.clipL')}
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
          </section>
        )}
      </div>
    </div>
  );
}
