import { useState } from 'react';
import { DataNotice, Empty, LoadError } from '@/components/ui';
import { Avatar } from '@/components/v2/Avatar';
import { Segmented } from '@/components/v2/Segmented';
import { getUsers, updateUserRole } from '@/services/api';
import { useLanguage, useT } from '@/app/LanguageContext';
import { useToast } from '@/app/ToastContext';
import { useAccount } from '@/app/AuthContext';
import { useCapability } from '@/app/CapabilityContext';
import { useAsync } from '@/app/useAsync';
import { CAPS, ROLES, lastSeen, roleRefusal, roleWord } from '@/app/accountsView';
import type { Role, User } from '@/types';
import '@/styles/accounts.css';

const NO_USERS: User[] = [];

/** Accounts: who can sign in, and which role each has (spec 030). The
 *  console's Users page on a phone: same call, same honest header, same
 *  refusals. The title is the shell's; the engine's own 409 is the only guard
 *  on the last administrator. */
export function Users() {
  const t = useT();
  const { language } = useLanguage();
  const me = useAccount();
  const capability = useCapability('users');
  const { data: users, error, loading, reload } = useAsync(() => getUsers(language), [language], NO_USERS);
  const toast = useToast();
  // The reason the engine gave for the last refused change, kept beside the
  // list. A toast is for success only.
  const [roleError, setRoleError] = useState<string | null>(null);
  // The one row whose role is open for changing.
  const [editing, setEditing] = useState<string | null>(null);

  async function changeRole(user: User, role: Role) {
    if (role === user.role) return;
    setRoleError(null);
    try {
      await updateUserRole(user.id, role);
      setEditing(null);
      toast.show(t('v2.health.roleSaved'));
      reload();
    } catch (err) {
      setRoleError(roleRefusal(err, t));
      // The control shows what the server holds, not what was tried.
      reload();
    }
  }

  // "0 people can sign in" is a claim made only when the engine answered.
  const counted = !loading && !error;

  return (
    <div className="acc">
      <p className="plead">{t('users.lead')}</p>
      <DataNotice capability={capability} />
      <LoadError error={error} onRetry={reload} what="load.accountList" />

      <section className="pcard acc__card">
        <div className="acc__heading">
          {counted ? t('users.canSignIn', { count: users.length }) : t('users.whoCanSignIn')}
        </div>
        <div className="acc__sub">{t('users.adminsOnly')}</div>

        {roleError && <div role="alert" className="acc__error">{roleError}</div>}

        {loading && <Empty>{t('users.loadingAccounts')}</Empty>}
        {counted && users.length === 0 && <Empty>{t('users.none')}</Empty>}

        {users.map((user) => {
          const open = editing === user.id;
          return (
            <div key={user.id} className="acc__row">
              <span className="acc__who">
                <Avatar name={user.name} size={28} />
                <span className="acc__name">{user.name}</span>
              </span>
              <span className="acc__role">
                {open ? (
                  <Segmented
                    size="sm"
                    value={user.role}
                    label={t('users.changeRole', { name: user.name })}
                    options={ROLES.map((r) => ({ value: r, label: t(roleWord(r)) }))}
                    onChange={(r) => void changeRole(user, r)}
                  />
                ) : (
                  <span className={user.role === 'admin' ? 'ptag' : 'ptag ptag--neutral'}>
                    {t(roleWord(user.role))}
                  </span>
                )}
              </span>
              <span dir="ltr" className="acc__email">{user.email}</span>
              <span className="acc__last">{lastSeen(user, me.id, t)}</span>
              <button
                type="button"
                className="linkbtn acc__edit"
                onClick={() => {
                  setRoleError(null);
                  setEditing(open ? null : user.id);
                }}
              >
                {t(open ? 'v2.health.done' : 'source.edit')}
              </button>
            </div>
          );
        })}
      </section>

      <section className="pcard acc__card">
        <div className="acc__heading">{t('users.roleWhatEachCanDo')}</div>
        <div className="acc__caps">
          <span className="acc__cap-head">{t('users.capabilityHead')}</span>
          <span className="acc__cap-head">{t('v2.health.roleAdmin')}</span>
          <span className="acc__cap-head">{t('v2.health.roleIt')}</span>
          {CAPS.map((row) => (
            <Capability key={row.label} {...row} />
          ))}
        </div>
      </section>
    </div>
  );
}

function Capability({ label, admin, it }: (typeof CAPS)[number]) {
  const t = useT();
  // true is a tick, false a dash, and a key is a limit said in words.
  const show = (c: typeof admin) => (c === true ? t('v2.health.capYes') : c === false ? t('v2.health.capNo') : t(c));
  return (
    <>
      <span className="acc__cap">{t(label)}</span>
      <span className={admin ? 'acc__cap acc__yes' : 'acc__cap acc__no'}>{show(admin)}</span>
      <span className={it ? 'acc__cap acc__yes' : 'acc__cap acc__no'}>{show(it)}</span>
    </>
  );
}
