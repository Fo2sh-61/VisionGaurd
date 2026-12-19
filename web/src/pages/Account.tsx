import { useEffect, useState, type FormEvent, type ReactNode } from 'react';
import { useSearchParams } from 'react-router-dom';
import { useAccount, useAuth } from '@/app/AuthContext';
import { alertSound, setAlertSound } from '@/app/devicePrefs';
import { useLanguage } from '@/app/LanguageContext';
import { settingId, type SectionKey } from '@/app/settingsIndex';
import { useTheme } from '@/app/ThemeContext';
import { useToast } from '@/app/ToastContext';
import { useAsync } from '@/app/useAsync';
import { helpUrl } from '@/app/siteLinks';
import { Card, Empty, LoadError, Toggle } from '@/components/ui';
import { Avatar } from '@/components/v2/Avatar';
import { PageHead } from '@/components/v2/PageHead';
import { LANGUAGES, type MessageKey } from '@/i18n';
import {
  changeMyPassword, endMyOtherSessions, endMySession, getEngineVersion, getMyNotifications,
  getPushDevices, getMySessions, setMyNotificationMuted,
} from '@/services/api';
import { formatEventTime } from '@/services/format';
import type { Instant } from '@/services/wire';

/** One whole-width card with a title and, when it has one, a lead. `anchor`
 *  is the Ctrl K target (`/account?focus=...`). */
function Section({ title, lead, children, anchor }: {
  title: string; lead?: string; children: ReactNode; anchor?: SectionKey;
}) {
  return (
    <div id={anchor && settingId(anchor)}><Card>
      <div style={{ fontWeight: 700, fontSize: 15 }}>{title}</div>
      {lead && <div style={{ fontSize: 13, color: 'var(--tx2)', margin: '2px 0 6px' }}>{lead}</div>}
      {children}
    </Card></div>
  );
}

const reasonOf = (error: unknown, fallback: string) => (error instanceof Error ? error.message : fallback);

/** My account (every signed-in role): who I am, my password, which alerts I
 *  take on my phones, where I am signed in, and how this console looks to me.
 *  Everything here is about the signed-in person only; no call takes an
 *  account id, and the engine decides what is allowed. */
export function Account() {
  const account = useAccount();
  const { signOut } = useAuth();
  const { language, setLanguage, t } = useLanguage();
  const { dark, toggle } = useTheme();
  const toast = useToast();
  const [params] = useSearchParams();
  const focus = params.get('focus');

  const isAdmin = account.role === 'admin';

  // ---- password
  const [changing, setChanging] = useState(false);
  const [current, setCurrent] = useState('');
  const [next, setNext] = useState('');
  const [again, setAgain] = useState('');
  const [pwError, setPwError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [changedAt, setChangedAt] = useState<Instant | null>(account.passwordChangedAt ?? null);

  const closeForm = () => {
    setChanging(false); setCurrent(''); setNext(''); setAgain(''); setPwError(null);
  };

  async function submitPassword(event: FormEvent) {
    event.preventDefault();
    if (saving) return;
    if (next !== again) { setPwError(t('v2.account.pwMismatch')); return; }
    setSaving(true);
    setPwError(null);
    try {
      const done = await changeMyPassword({ current, new: next });
      setChangedAt(done.passwordChangedAt);
      closeForm();
      sessions.reload();
      toast.show(t('v2.account.pwSaved'));
    } catch (error) {
      setPwError(t('v2.account.pwFailed', { reason: reasonOf(error, t('common.engineRefused')) }));
    } finally {
      setSaving(false);
    }
  }

  // ---- notifications
  const notes = useAsync(() => getMyNotifications(), [], null);
  const phones = useAsync(() => getPushDevices(), [], null);
  const [noteError, setNoteError] = useState<string | null>(null);

  async function setMuted(kind: Parameters<typeof setMyNotificationMuted>[0], muted: boolean) {
    setNoteError(null);
    try {
      await setMyNotificationMuted(kind, muted);
      notes.reload();
    } catch (error) {
      setNoteError(t('v2.account.notifFailed', { reason: reasonOf(error, t('common.engineRefused')) }));
    }
  }

  const [sound, setSound] = useState(alertSound);
  const flipSound = () => { setAlertSound(!sound); setSound(!sound); };

  // ---- sessions
  const sessions = useAsync(() => getMySessions(), [], null);
  const [sessionError, setSessionError] = useState<string | null>(null);
  const others = sessions.data?.items.filter((s) => !s.current) ?? [];
  // An account with no sign-in rows of its own (the owner's, a hidden one) has
  // no password of its own to change either.
  const ownPassword = !(sessions.data && sessions.data.items.length === 0);
  const version = useAsync(() => getEngineVersion(), [], null);

  async function endOne(id: string) {
    setSessionError(null);
    try {
      await endMySession(id);
      sessions.reload();
    } catch (error) {
      setSessionError(t('v2.account.sessionFailed', { reason: reasonOf(error, t('common.engineRefused')) }));
    }
  }

  async function endOthers() {
    setSessionError(null);
    try {
      await endMyOtherSessions();
      sessions.reload();
      toast.show(t('v2.account.signedOutOthers'));
    } catch (error) {
      setSessionError(t('v2.account.sessionFailed', { reason: reasonOf(error, t('common.engineRefused')) }));
    }
  }

  // `/account?focus=dark-mode` (from Ctrl K) lights the row it names.
  useEffect(() => {
    if (!focus) return;
    const el = document.getElementById(settingId(focus as SectionKey));
    if (!el) return;
    el.scrollIntoView({ block: 'start' });
    el.classList.remove('set-focus');
    void el.offsetWidth;
    el.classList.add('set-focus');
    return () => el.classList.remove('set-focus');
  }, [focus]);

  const roleWord = t(isAdmin ? 'v2.nursery.roleManager' : 'v2.nursery.roleTeacher');
  const notAvailable = (label: string) => (
    <div className="st-row" style={{ opacity: 0.55 }} aria-disabled="true">
      <div className="st-row__text">
        <div className="st-row__l">{label}</div>
        <div className="st-row__s">{t('v2.account.notOnDevice')}</div>
      </div>
    </div>
  );

  return (
    <div className="v2-hpage v2-hpage--narrow" style={{ gap: 14 }}>
      <PageHead title={t('v2.account.title')} lead={t('v2.account.lead')} />

      <Card>
        <div style={{ display: 'flex', alignItems: 'center', gap: 14 }}>
          <Avatar initials={account.initials} size={52} />
          <div style={{ minWidth: 0 }}>
            <div style={{ fontWeight: 700, fontSize: 16 }}>{account.name}</div>
            <div style={{ fontSize: 13, color: 'var(--tx2)' }}>{roleWord}</div>
            <div style={{ fontSize: 13, color: 'var(--tx2)' }} dir="ltr" lang="en">{account.email}</div>
          </div>
        </div>
      </Card>

      <Section title={t('v2.account.securityTitle')}>
        <div className="st-row st-row--first" style={{ paddingTop: 9 }}>
          <div className="st-row__text">
            <div className="st-row__l">{t('v2.account.password')}</div>
            {changedAt && (
              <div className="st-row__s">
                {t('v2.account.passwordChanged', { date: formatEventTime(changedAt, language) })}
              </div>
            )}
          </div>
          {!changing && ownPassword && (
            <button type="button" className="chip-btn chip-btn--off" onClick={() => setChanging(true)}>
              {t('v2.account.changePassword')}
            </button>
          )}
        </div>
        {changing && (
          <form onSubmit={(e) => void submitPassword(e)} style={{ display: 'grid', gap: 8, maxWidth: 360, paddingBottom: 6 }}>
            <input
              className="input" type="password" autoComplete="current-password" required
              value={current} onChange={(e) => setCurrent(e.target.value)}
              placeholder={t('v2.account.pwCurrent')} aria-label={t('v2.account.pwCurrent')}
            />
            <input
              className="input" type="password" autoComplete="new-password" required
              value={next} onChange={(e) => setNext(e.target.value)}
              placeholder={t('v2.account.pwNew')} aria-label={t('v2.account.pwNew')}
            />
            <input
              className="input" type="password" autoComplete="new-password" required
              value={again} onChange={(e) => setAgain(e.target.value)}
              placeholder={t('v2.account.pwRepeat')} aria-label={t('v2.account.pwRepeat')}
            />
            {pwError && (
              <div role="alert" style={{ fontSize: 13, color: 'var(--rd)' }}>{pwError}</div>
            )}
            <div style={{ display: 'flex', gap: 8 }}>
              <button type="submit" className="chip-btn chip-btn--on" disabled={saving || !current || !next || !again}>
                {t('v2.account.pwSave')}
              </button>
              <button type="button" className="chip-btn chip-btn--off" onClick={closeForm}>
                {t('v2.account.pwCancel')}
              </button>
            </div>
          </form>
        )}
        {notAvailable(t('v2.account.faceUnlock'))}
        {notAvailable(t('v2.account.fingerprintUnlock'))}
      </Section>

      <Section title={t('v2.account.notifTitle')} lead={t('v2.account.notifNote')}>
        <LoadError error={notes.error} onRetry={notes.reload} />
        {noteError && (
          <div role="alert" style={{ fontSize: 13, color: 'var(--rd)', padding: '6px 0' }}>{noteError}</div>
        )}
        {phones.data && phones.data.length === 0 && (
          <div style={{ fontSize: 13, color: 'var(--tx2)', padding: '4px 0' }}>{t('v2.account.noPhone')}</div>
        )}
        {notes.data && notes.data.items.length === 0 && (
          <Empty>{t('v2.account.notifNone')}</Empty>
        )}
        {notes.data?.items.map((n, i) => {
          const label = t(`settings.alerts.kind.${n.kind}` as MessageKey);
          const off = !n.allowed;
          return (
            <div key={n.kind} className={`st-row${i === 0 ? ' st-row--first' : ''}`}
              style={off ? { opacity: 0.55 } : undefined}>
              <div className="st-row__text">
                <div className="st-row__l">{label}</div>
                {off && <div className="st-row__s">{t('v2.account.notifOffByManager')}</div>}
              </div>
              <Toggle
                on={!off && !n.muted}
                label={label}
                onToggle={() => {
                  if (off) toast.show(t('v2.account.notifExplain'));
                  else void setMuted(n.kind, !n.muted);
                }}
              />
            </div>
          );
        })}
        {notAvailable(t('v2.account.lateNotAlert'))}
        {isAdmin && notAvailable(t('v2.account.staffNotAlert'))}
        {notAvailable(t('v2.account.quietHours'))}
        <div className="st-row">
          <div className="st-row__text">
            <div className="st-row__l">{t('v2.account.sound')}</div>
            <div className="st-row__s">{t('v2.account.soundSub')}</div>
          </div>
          <Toggle on={sound} onToggle={flipSound} label={t('v2.account.sound')} />
        </div>
      </Section>

      <Section title={t('v2.account.devicesTitle')}>
        <LoadError error={sessions.error} onRetry={sessions.reload} />
        {sessionError && (
          <div role="alert" style={{ fontSize: 13, color: 'var(--rd)', padding: '6px 0' }}>{sessionError}</div>
        )}
        {sessions.data && sessions.data.items.length === 0 && (
          <Empty>{t('v2.account.devicesNone')}</Empty>
        )}
        {sessions.data?.items.map((s, i) => (
          <div key={s.id} className={`st-row${i === 0 ? ' st-row--first' : ''}`}>
            <div className="st-row__text">
              <div className="st-row__l">
                {s.label}
                {s.current && (
                  <span style={{ marginInlineStart: 8, fontSize: 12, fontWeight: 600, color: 'var(--ac2)' }}>
                    {t('v2.account.thisDevice')}
                  </span>
                )}
              </div>
              <div className="st-row__s">
                {s.lastSeenAt
                  ? t('v2.account.lastActive', { when: formatEventTime(s.lastSeenAt, language) })
                  : t('v2.account.signedInAt', { when: formatEventTime(s.createdAt, language) })}
              </div>
            </div>
            {!s.current && (
              <button type="button" className="chip-btn chip-btn--off" onClick={() => void endOne(s.id)}>
                {t('v2.account.signOutDevice')}
              </button>
            )}
          </div>
        ))}
        {others.length > 0 && (
          <div style={{ paddingTop: 10 }}>
            <button type="button" className="chip-btn chip-btn--off" onClick={() => void endOthers()}>
              {t('v2.account.signOutOthers')}
            </button>
          </div>
        )}
      </Section>

      <Section title={t('v2.settings.appearanceTitle')} lead={t('v2.account.appearanceSub')} anchor="section-appearance">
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
                aria-pressed={language === k}
                aria-label={t(`settings.language.${k}`)}
                onClick={() => setLanguage(k)}
              >
                {k === 'ar' ? 'ع' : 'EN'}
              </button>
            ))}
          </div>
        </div>
      </Section>

      <Section title={t('v2.account.helpTitle')}>
        <div className="st-row st-row--first" style={{ paddingTop: 9 }}>
          <div className="st-row__text">
            <div className="st-row__l">{t('v2.menu.help')}</div>
            <div className="st-row__s">{t('v2.account.helpOpen')}</div>
          </div>
          <a className="chip-btn chip-btn--off" href={helpUrl(language)} target="_blank" rel="noreferrer">
            {t('v2.menu.help')}
          </a>
        </div>
        <div className="st-row">
          <div className="st-row__text">
            <div className="st-row__l">{t('v2.account.aboutName')}</div>
            <div className="st-row__s">
              {version.data
                ? t('v2.account.aboutVersion', { version: version.data.version })
                : version.error ? t('v2.account.aboutNoVersion') : '…'}
            </div>
          </div>
        </div>
      </Section>

      <div>
        <button type="button" className="chip-btn chip-btn--off" onClick={() => void signOut()}>
          {t('v2.nursery.menuSignOut')}
        </button>
      </div>
    </div>
  );
}
