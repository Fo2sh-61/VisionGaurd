import { useState } from 'react';
import { Card, DataNotice, Empty, LoadError } from '@/components/ui';
import { Avatar } from '@/components/v2/Avatar';
import { PageHead } from '@/components/v2/PageHead';
import { getUsers, updateUserRole } from '@/services/api';
import { useLanguage, useT } from '@/app/LanguageContext';
import { useToast } from '@/app/ToastContext';
import type { MessageKey } from '@/i18n';
import type { Role, User } from '@/types';
import { useAccount } from '@/app/AuthContext';
import { useCapability } from '@/app/CapabilityContext';
import { useAsync } from '@/app/useAsync';

const NO_USERS: User[] = [];
const ROLES: Role[] = ['admin', 'it'];

/** What each role may do, in the design's order. A description of the policy,
 *  not the policy itself: the engine decides, by path (auth/deps.py). Adding
 *  or removing a camera is an administrator's change there (`/sources` and
 *  `/cameras` writes), so IT reads "No" on that row. */
const CAPS: { label: MessageKey; admin: boolean; it: boolean }[] = [
  { label: 'v2.health.cap1', admin: true, it: true },
  { label: 'v2.health.cap2', admin: true, it: false },
  { label: 'v2.health.cap3', admin: true, it: false },
  { label: 'v2.health.cap4', admin: true, it: false },
  { label: 'v2.health.cap5', admin: true, it: false },
  { label: 'v2.health.cap6', admin: true, it: false },
  { label: 'v2.health.cap8', admin: true, it: false },
  { label: 'v2.health.cap7', admin: true, it: false },
];

const roleWord = (role: Role): MessageKey =>
  role === 'admin' ? 'v2.health.roleAdmin' : 'v2.health.roleIt';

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

  async function changeRole(user: User, role: Role) {
    if (role === user.role) return;
    setRoleError(null);
    try {
      await updateUserRole(user.id, role);
      setEditing(null);
      toast.show(t('v2.health.roleSaved'));
      reload();
    } catch (err) {
      setRoleError(t('users.roleFailed', {
        reason: err instanceof Error ? err.message : t('common.engineRefused'),
      }));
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
      <PageHead title={t('users.title')} lead={t('users.lead')} />
      <DataNotice capability={capability} />
      <LoadError error={error} onRetry={reload} what="load.accountList" />

      <Card>
        <div className="v2-acc__heading">
          {counted
            ? t('users.canSignIn', { count: users.length })
            : t('users.whoCanSignIn')}
        </div>
        <div className="v2-acc__sub">
          {t('users.adminsOnly')}
        </div>

        {roleError && (
          <div role="alert" className="v2-acc__error">
            {roleError}
          </div>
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
                      background: user.role === 'admin' ? 'var(--chip)' : 'var(--bg)',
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
                {user.id === me.id ? t('v2.health.activeNow') : user.lastActive}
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
  admin: boolean;
  it: boolean;
}) {
  const t = useT();
  const cell = { padding: '9px 0', borderTop: '1px solid var(--line)' } as const;
  const yes = { ...cell, color: 'var(--ac2)', fontWeight: 600 } as const;
  const no = { ...cell, color: 'var(--tx3)' } as const;

  return (
    <>
      <span style={cell}>{t(label)}</span>
      <span style={admin ? yes : no}>{t(admin ? 'common.yes' : 'common.no')}</span>
      <span style={it ? yes : no}>{t(it ? 'common.yes' : 'common.no')}</span>
    </>
  );
}
