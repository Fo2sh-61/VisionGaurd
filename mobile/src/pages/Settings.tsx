import { useEffect, useRef, useState } from 'react';
import { useAccount } from '@/app/AuthContext';
import { useLanguage } from '@/app/LanguageContext';
import { useTheme } from '@/app/ThemeContext';
import { useToast } from '@/app/ToastContext';
import { AlertSettingsCards } from '@/components/AlertSettings';
import { LoadError, Toggle } from '@/components/ui';
import { LANGUAGES } from '@/i18n';
import { getSchoolProfile, updateSiteSettings } from '@/services/api';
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

export function Settings() {
  const { dark, toggle } = useTheme();
  const { language, setLanguage, t } = useLanguage();
  const toast = useToast();
  // A hint for what to draw. The engine refuses a non-administrator's write.
  const admin = useAccount().role === 'admin';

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

  return (
    <div className="set-page">
      <LoadError error={loadError} onRetry={() => setTick((n) => n + 1)} />
      <p className="plead">{t('settings.lead')}</p>

      {profile && (
        <section className="pcard set-card">
          <div className="set-title">{t('settings.profile.title')}</div>
          <div className="set-lead">{t(admin ? 'v2.phone.tapEdit' : 'settings.profile.adminOnly')}</div>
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
      )}

      <AlertSettingsCards />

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
    </div>
  );
}
