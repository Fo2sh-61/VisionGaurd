import { useState, type FormEvent, type ReactNode } from 'react';
import { useAccount, useAuth } from '@/app/AuthContext';
import { alertSound, setAlertSound } from '@/app/devicePrefs';
import { useLanguage } from '@/app/LanguageContext';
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
import '@/styles/nursery/account.css';

/** One whole-width card with a title and, when it has one, a lead. */
function Section({ title, lead, children }: { title: string; lead?: string; children: ReactNode }) {
  return (
    <Card className="ac__card">
      <div className="ac__t">{title}</div>
      {lead && <div className="ac__lead">{lead}</div>}
      {children}
    </Card>
  );
}

const reasonOf = (error: unknown, fallback: string) => (error instanceof Error ? error.message : fallback);

/** My account (every signed-in role), phone version of the console page: the
 *  same calls and words. Everything here is about the signed-in person only;
 *  no call takes an account id, and the engine decides what is allowed. */
export function Account() {
  const account = useAccount();
  const { signOut } = useAuth();
  const { language, setLanguage, t } = useLanguage();
  const { dark, toggle } = useTheme();
  const toast = useToast();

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

  // ---- sessions
  const sessions = useAsync(() => getMySessions(), [], null);
  const [sessionError, setSessionError] = useState<string | null>(null);
  const others = sessions.data?.items.filter((s) => !s.current) ?? [];
  // An account with no sign-in rows of its own has no password of its own either.
  const ownPassword = !(sessions.data && sessions.data.items.length === 0);
  const version = useAsync(() => getEngineVersion(), [], null);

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

  const roleWord = t(isAdmin ? 'v2.nursery.roleManager' : 'v2.nursery.roleTeacher');
  const notAvailable = (label: string) => (
    <div className="ac__row ac__row--off" aria-disabled="true">
      <div className="ac__text">
        <div className="ac__l">{label}</div>
        <div className="ac__s">{t('v2.account.notOnDevice')}</div>
      </div>
    </div>
  );

  return (
    <div className="ac">
      <PageHead title={t('v2.account.title')} lead={t('v2.account.lead')} />

      <Card className="ac__card">
        <div className="ac__who">
          <Avatar initials={account.initials} size={52} />
          <div className="ac__who-text">
            <div className="ac__name">{account.name}</div>
            <div className="ac__sub">{roleWord}</div>
            <div className="ac__sub" dir="ltr" lang="en">{account.email}</div>
          </div>
        </div>
      </Card>

      <Section title={t('v2.account.securityTitle')}>
        <div className="ac__row ac__row--first">
          <div className="ac__text">
            <div className="ac__l">{t('v2.account.password')}</div>
            {changedAt && (
              <div className="ac__s">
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
          <form className="ac__form" onSubmit={(e) => void submitPassword(e)}>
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
            {pwError && <div role="alert" className="ac__err">{pwError}</div>}
            <div className="ac__btns">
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
        {noteError && <div role="alert" className="ac__err">{noteError}</div>}
        {phones.data && phones.data.length === 0 && (
          <div className="ac__note">{t('v2.account.noPhone')}</div>
        )}
        {notes.data && notes.data.items.length === 0 && <Empty>{t('v2.account.notifNone')}</Empty>}
        {notes.data?.items.map((n, i) => {
          const label = t(`settings.alerts.kind.${n.kind}` as MessageKey);
          const off = !n.allowed;
          return (
            <div key={n.kind} className={`ac__row${i === 0 ? ' ac__row--first' : ''}${off ? ' ac__row--off' : ''}`}>
              <div className="ac__text">
                <div className="ac__l">{label}</div>
                {off && <div className="ac__s">{t('v2.account.notifOffByManager')}</div>}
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
        <div className="ac__row">
          <div className="ac__text">
            <div className="ac__l">{t('v2.account.sound')}</div>
            <div className="ac__s">{t('v2.account.soundSub')}</div>
          </div>
          <Toggle on={sound} onToggle={flipSound} label={t('v2.account.sound')} />
        </div>
      </Section>

      <Section title={t('v2.account.devicesTitle')}>
        <LoadError error={sessions.error} onRetry={sessions.reload} />
        {sessionError && <div role="alert" className="ac__err">{sessionError}</div>}
        {sessions.data && sessions.data.items.length === 0 && <Empty>{t('v2.account.devicesNone')}</Empty>}
        {sessions.data?.items.map((s, i) => (
          <div key={s.id} className={`ac__row${i === 0 ? ' ac__row--first' : ''}`}>
            <div className="ac__text">
              <div className="ac__l">
                {s.label}
                {s.current && <span className="ac__here">{t('v2.account.thisDevice')}</span>}
              </div>
              <div className="ac__s">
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
          <div className="ac__btns" style={{ paddingTop: 10 }}>
            <button type="button" className="chip-btn chip-btn--off" onClick={() => void endOthers()}>
              {t('v2.account.signOutOthers')}
            </button>
          </div>
        )}
      </Section>

      <Section title={t('v2.settings.appearanceTitle')} lead={t('v2.account.appearanceSub')}>
        <div className="ac__row ac__row--first">
          <div className="ac__text">
            <div className="ac__l">{t('settings.dark')}</div>
            <div className="ac__s">{t('settings.dark.lead')}</div>
          </div>
          <Toggle on={dark} onToggle={toggle} label={t('settings.dark')} />
        </div>
        <div className="ac__row">
          <div className="ac__text">
            <div className="ac__l">{t('settings.language')}</div>
            <div className="ac__s">{t('v2.health.languageSub')}</div>
          </div>
          <div className="ac__lang">
            {LANGUAGES.map((k) => (
              <button
                key={k}
                type="button"
                lang={k}
                className={k === 'ar' ? 'ac__ar' : undefined}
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
        <div className="ac__row ac__row--first">
          <div className="ac__text">
            <div className="ac__l">{t('v2.menu.help')}</div>
            <div className="ac__s">{t('v2.account.helpOpen')}</div>
          </div>
          <a className="chip-btn chip-btn--off" href={helpUrl(language)} target="_blank" rel="noreferrer">
            {t('v2.menu.help')}
          </a>
        </div>
        <div className="ac__row">
          <div className="ac__text">
            <div className="ac__l">{t('v2.account.aboutName')}</div>
            <div className="ac__s">
              {version.data
                ? t('v2.account.aboutVersion', { version: version.data.version })
                : version.error ? t('v2.account.aboutNoVersion') : '…'}
            </div>
          </div>
        </div>
      </Section>

      <div className="ac__out">
        <button type="button" className="chip-btn chip-btn--off" onClick={() => void signOut()}>
          {t('v2.nursery.menuSignOut')}
        </button>
      </div>
    </div>
  );
}
