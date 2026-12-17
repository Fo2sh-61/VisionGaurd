import { useEffect, useRef, useState, type ReactNode } from 'react';
import { useLocation, useNavigate, useSearchParams } from 'react-router-dom';
import { useAccount } from '@/app/AuthContext';
import { WEEK, dayName as dayNameOf, daysText, isFocusKey, settingId, zoneText, type SectionKey } from '@/app/settingsIndex';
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
import { getRemoteLink, getSchoolProfile, updateSiteSettings } from '@/services/api';
import { useAsync } from '@/app/useAsync';
import { formatDayMonthYear } from '@/services/format';
import type { RemoteLink, SchoolProfile, SiteSettingsUpdate } from '@/services/wire';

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
    <div id={id}><div id={anchor && settingId(anchor)}><Card>
      <div style={{ fontWeight: 700, fontSize: 15 }}>{title}</div>
      {lead && <div style={{ fontSize: 13, color: 'var(--tx2)', margin: '2px 0 6px' }}>{lead}</div>}
      {children}
    </Card></div></div>
  );
}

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
    <div id={settingId('section-remote')}><Card>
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
    </Card></div>
  );
}

export function Settings() {
  const { dark, toggle } = useTheme();
  const { language, setLanguage, t } = useLanguage();
  const toast = useToast();
  // A hint for what to draw: a Teacher sees Appearance & language only. The
  // engine refuses a non-manager's write whatever this page shows.
  const admin = useAccount().role === 'admin';
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const { hash, key: visit } = useLocation();
  // Old links (`?tab=cameras&source=...`, `?tab=ai`) land on the Cameras &
  // recorders section at the foot of the page.
  const wantCameras = params.get('tab') === 'cameras' || params.get('tab') === 'ai';
  const openSource = params.get('source');
  const camerasRef = useRef<HTMLDivElement | null>(null);
  const [profile, setProfile] = useState<SchoolProfile | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const focus = params.get('focus');
  // Again once the profile has loaded: the sections above it grow then, and
  // the first scroll would leave the page at the nursery profile instead.
  useEffect(() => {
    if (admin && wantCameras) camerasRef.current?.scrollIntoView({ block: 'start' });
  }, [admin, wantCameras, profile]);

  // `/settings#reports` (from Ctrl K) lands on the Reports section, once the
  // profile has loaded and the page above it has taken its size.
  useEffect(() => {
    if (admin && hash === '#reports') document.getElementById('reports')?.scrollIntoView({ block: 'start' });
  }, [admin, hash, profile]);

  // `/settings?focus=<key>` (from Ctrl K) lands on one row or section, and lights
  // it (three pulses, then the ring stays until the next landing or the page
  // is left). It lands again on every visit, even to the same row. The sections above it grow while the profile and the alert
  // rules load, so it waits for the profile (as `#reports` does), scrolls, and
  // looks again twice in case the page moved, unless the person has scrolled.
  // A key Settings does not know, or a row this role does not draw, lights nothing.
  const ready = !admin || profile !== null || loadError !== null;
  useEffect(() => {
    if (!isFocusKey(focus) || !ready) return;
    // The alert rules, the delivery card and the remote card load on their own
    // reads, so the row may not be there yet: look again for a few seconds.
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
    </Section>
  );

  const appearance = (
    <>
      <div id={settingId('section-appearance')}><Card>
        <div style={{ fontWeight: 700, fontSize: 15, marginBottom: 4 }}>{t('v2.settings.appearanceTitle')}</div>
        <div className="st-row st-row--first" id={settingId('dark-mode')} style={{ paddingTop: 9 }}>
          <div className="st-row__text">
            <div className="st-row__l">{t('settings.dark')}</div>
            <div className="st-row__s">{t('settings.dark.lead')}</div>
          </div>
          <Toggle on={dark} onToggle={toggle} label={t('settings.dark')} />
        </div>
        <div className="st-row" id={settingId('language')}>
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
      </Card></div>
    </>
  );

  if (!admin) {
    return (
      <div className="v2-hpage v2-hpage--narrow" style={{ gap: 14 }}>
        <PageHead title={t('v2.settings.title')} lead={t('v2.settings.leadTeacher')} />
        {appearance}
      </div>
    );
  }

  return (
    <div className="v2-hpage v2-hpage--narrow" style={{ gap: 14 }}>
      <LoadError error={loadError} onRetry={() => setTick((k) => k + 1)} />
      <PageHead title={t('v2.settings.title')} lead={t('v2.settings.leadManager')} />

      {saveError && (
        <div
          role="alert"
          style={{ fontSize: 13.5, color: 'var(--rd)', background: 'var(--rd-bg)', padding: '8px 14px', borderRadius: 10 }}
        >
          {saveError}
        </div>
      )}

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
                    <span style={{ color: 'var(--tx3)', fontSize: 13 }}>{t('settings.to')}</span>
                    {dateInput(profile.termTo, 'termTo')}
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
      </Section>

      <AlertSettingsCards afterRules={deliveryCard} afterRecipients={whatsappCard} />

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

      <Section title={t('v2.settings.privacyTitle')}>
        <div role="status" style={{ fontSize: 13, color: 'var(--tx2)', background: 'var(--bg)', borderRadius: 8, padding: '9px 12px' }}>
          {t('v2.settings.privacyNotice')}
        </div>
      </Section>

      {appearance}

      {/* Where the old Cameras and AI analysis tabs went. System health links
          here (`?tab=cameras&source=`, `?tab=ai`). */}
      <div ref={camerasRef} style={{ display: 'flex', flexDirection: 'column', gap: 14, scrollMarginTop: 16 }}>
        <Section anchor="section-cameras" title={t('v2.settings.camerasTitle')} lead={t('v2.settings.camerasLead')}>
          <span />
        </Section>
        <CameraSources openId={openSource} />
        <AiAnalysis />
        <RemoteAccessCard />
        <WebsiteLinkCard />
        {profile && (
          <div id={settingId('section-recording')}><Card>
            <div className="st-card__t" style={{ marginBottom: 6 }}>{t('v2.health.recTitle')}</div>
            <div className="st-row" id={settingId('clip-retention')}>
              <div className="st-row__text">
                <div className="st-row__l">{t('v2.health.clipL')}</div>
                <div className="st-row__s">{t('v2.health.clipS')}</div>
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
          </Card></div>
        )}
      </div>
    </div>
  );
}
