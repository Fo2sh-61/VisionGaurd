import { useState } from 'react';
import { Card, DataNotice, Empty, Field, LoadError } from '@/components/ui';
import { Avatar } from '@/components/v2/Avatar';
import { PageHead } from '@/components/v2/PageHead';
import { createUser, getSchoolProfile, getUsers, updateUserRole } from '@/services/api';
import { useLanguage, useT } from '@/app/LanguageContext';
import { useToast } from '@/app/ToastContext';
import type { MessageKey } from '@/i18n';
import type { Role, User } from '@/types';
import {
  CAPS, ROLES, isLastManager, lastSeen, roleRefusal, roleWord, type CapCell,
} from '@/app/accountsView';
import { useAccount } from '@/app/AuthContext';
import { useCapability } from '@/app/CapabilityContext';
import { useAsync } from '@/app/useAsync';

const NO_USERS: User[] = [];
const MANAGER_STRIP = { gridColumn: '1 / -1', background: 'var(--am-bg)', color: 'var(--am)',
  borderRadius: 8, padding: '7px 12px', fontSize: 13, fontWeight: 600 } as const;

export function Users() {
  const t = useT();
  const { language } = useLanguage();
  const me = useAccount();
  const capability = useCapability('users');
  const { data: users, error, loading, reload } = useAsync(() => getUsers(language), [language], NO_USERS);
  const toast = useToast();
  // The reason the engine gave for the last refused change, shown beside the
  // list where it can be read. A toast is for success only.
  const [roleError, setRoleError] = useState<string | null>(null);
  // The one row whose role is open for changing. Edit opens it; Done, or
  // choosing a role, closes it.
  const [editing, setEditing] = useState<string | null>(null);
  // The nursery's name, for the lead and the last-manager sentence. When the
  // profile cannot be read the sentences say "a nursery" instead of a name.
  const { data: school } = useAsync(
    () => getSchoolProfile().catch(() => null), [], null);
  const site = school?.name?.trim() || null;
  // The add-account form: closed until a manager opens it.
  const [adding, setAdding] = useState(false);
  const [draft, setDraft] = useState({ name: '', email: '', password: '', role: 'it' as Role });
  const [saving, setSaving] = useState(false);
  const [createError, setCreateError] = useState<string | null>(null);

  const lastManagerText = site
    ? t('v2.health.lastManager', { site }) : t('v2.health.lastManagerNoSite');

  async function addAccount() {
    setSaving(true);
    setCreateError(null);
    try {
      await createUser({
        name: draft.name.trim(), email: draft.email.trim(),
        password: draft.password, role: draft.role,
      }, language);
      // The toast comes after the engine's 201, never before.
      toast.show(t('v2.health.accCreated'));
      setAdding(false);
      setDraft({ name: '', email: '', password: '', role: 'it' });
      reload();
    } catch (err) {
      setCreateError(t('v2.health.accCreateFailed', {
        reason: err instanceof Error ? err.message : t('common.engineRefused'),
      }));
    } finally {
      setSaving(false);
    }
  }

  async function changeRole(user: User, role: Role) {
    if (role === user.role) return;
    setRoleError(null);
    if (isLastManager(users, user)) {
      // Said here first; the engine refuses it as well (409).
      setRoleError(lastManagerText);
      return;
    }
    try {
      await updateUserRole(user.id, role);
      setEditing(null);
      toast.show(t('v2.health.roleChanged'));
      reload();
    } catch (err) {
      setRoleError(roleRefusal(err, t));
      // The select shows what the server holds, not what was tried.
      reload();
    }
  }

  // "0 people can sign in" is a claim, and we can only make it when the
  // engine actually answered with none. While loading, or after a failure,
  // the honest header is the one that counts nothing.
  const counted = !loading && !error;

  return (
    <div className="v2-hpage v2-hpage--narrow">
      <PageHead
        title={t('users.title')}
        lead={site ? t('v2.health.accLead', { site }) : t('v2.health.accLeadNoSite')}
      />
      <DataNotice capability={capability} />
      <LoadError error={error} onRetry={reload} what="load.accountList" />

      <Card>
        <div className="v2-acc__heading">
          {counted
            ? t('users.canSignIn', { count: users.length })
            : t('users.whoCanSignIn')}
        </div>
        <div className="v2-acc__sub">
          {site ? t('v2.health.accNote', { site }) : t('v2.health.accNoteNoSite')}
        </div>

        {roleError && (
          <div role="alert" className="v2-acc__error">
            {roleError}
          </div>
        )}

        {me.role === 'admin' && (
          adding ? (
            <form
              className="v2-acc__add"
              style={{ display: 'grid', gap: 10, padding: '10px 0 14px', borderBottom: '1px solid var(--line)' }}
              onSubmit={(e) => { e.preventDefault(); void addAccount(); }}
            >
              <div style={{ fontWeight: 700, fontSize: 14 }}>{t('v2.health.addAccountTitle')}</div>
              <Field label={t('v2.health.accName')}>
                <input className="input" value={draft.name} required maxLength={80}
                  onChange={(e) => setDraft({ ...draft, name: e.target.value })} />
              </Field>
              <Field label={t('v2.health.accEmail')}>
                <input className="input" type="email" dir="ltr" value={draft.email} required
                  onChange={(e) => setDraft({ ...draft, email: e.target.value })} />
              </Field>
              <Field label={t('v2.health.accPassword')}>
                <input className="input" type="password" dir="ltr" value={draft.password}
                  required minLength={12} autoComplete="new-password"
                  onChange={(e) => setDraft({ ...draft, password: e.target.value })} />
              </Field>
              <Field label={t('v2.health.accRole')}>
                <select className="input" value={draft.role}
                  onChange={(e) => setDraft({ ...draft, role: e.target.value as Role })}>
                  {ROLES.map((r) => <option key={r} value={r}>{t(roleWord(r))}</option>)}
                </select>
              </Field>
              {createError && <div role="alert" className="v2-acc__error">{createError}</div>}
              <div style={{ display: 'flex', gap: 10 }}>
                <button type="submit" className="chip-btn chip-btn--on" disabled={saving}>
                  {t('v2.health.accCreate')}
                </button>
                <button type="button" className="linkbtn" disabled={saving}
                  onClick={() => { setAdding(false); setCreateError(null); }}>
                  {t('v2.health.accCancel')}
                </button>
              </div>
            </form>
          ) : (
            <div style={{ padding: '8px 0' }}>
              <button type="button" className="chip-btn chip-btn--off" onClick={() => setAdding(true)}>
                {t('v2.health.addAccount')}
              </button>
            </div>
          )
        )}

        {loading && <Empty>{t('users.loadingAccounts')}</Empty>}
        {counted && users.length === 0 && (
          <Empty>{t('users.none')}</Empty>
        )}

        {users.map((user) => {
          const open = editing === user.id;
          return (
            <div key={user.id} className="v2-acc__row">
              <span className="v2-acc__who">
                <Avatar name={user.name} size={28} />
                <span className="v2-acc__name">{user.name}</span>
              </span>
              <span>
                {open ? (
                  <select
                    className="v2-acc__select"
                    value={user.role}
                    aria-label={t('users.changeRole', { name: user.name })}
                    onChange={(e) => void changeRole(user, e.target.value as Role)}
                  >
                    {ROLES.map((r) => (
                      <option key={r} value={r}>{t(roleWord(r))}</option>
                    ))}
                  </select>
                ) : (
                  <span
                    className="v2-acc__role"
                    style={{
                      background: user.role === 'admin' ? 'var(--chip)' : 'var(--line)',
                      color: user.role === 'admin' ? 'var(--ac2)' : 'var(--tx2)',
                    }}
                  >
                    {t(roleWord(user.role))}
                  </span>
                )}
              </span>
              <span dir="ltr" className="v2-acc__email">{user.email}</span>
              {/* Only the person looking at the page is known to be here right
                  now. For everyone else the engine knows the last sign-in,
                  and that is what is shown. */}
              <span className="v2-acc__last">
                {lastSeen(user, me.id, t)}
              </span>
              <button
                type="button"
                className="v2-acc__edit"
                onClick={() => {
                  setRoleError(null);
                  setEditing(open ? null : user.id);
                }}
              >
                {t(open ? 'v2.health.done' : 'source.edit')}
              </button>
              {open && isLastManager(users, user) && (
                <div role="status" style={MANAGER_STRIP}>{lastManagerText}</div>
              )}
            </div>
          );
        })}

        <div className="section-title v2-acc__caps-title">
          {t('users.roleWhatEachCanDo')}
        </div>
        <div className="v2-acc__caps">
          <span className="v2-acc__cap-head">{t('users.capabilityHead')}</span>
          <span className="v2-acc__cap-head">{t('v2.health.roleAdmin')}</span>
          <span className="v2-acc__cap-head">{t('v2.health.roleIt')}</span>

          {CAPS.map((row) => (
            <Capability key={row.label} {...row} />
          ))}
        </div>
      </Card>
    </div>
  );
}

function Capability({
  label,
  admin,
  it,
}: {
  label: MessageKey;
  admin: CapCell;
  it: CapCell;
}) {
  const t = useT();
  const cell = { padding: '9px 0', borderTop: '1px solid var(--line)' } as const;
  const yes = { ...cell, color: 'var(--ac2)', fontWeight: 600 } as const;
  const no = { ...cell, color: 'var(--tx3)' } as const;
  // true is a tick, false a dash, and a key is a limit said in words.
  const show = (c: CapCell) => (c === true ? t('v2.health.capYes') : c === false ? t('v2.health.capNo') : t(c));

  return (
    <>
      <span style={cell}>{t(label)}</span>
      <span style={admin === false ? no : yes}>{show(admin)}</span>
      <span style={it === false ? no : typeof it === 'string' ? { ...cell, color: 'var(--tx2)' } : yes}>{show(it)}</span>
    </>
  );
}
