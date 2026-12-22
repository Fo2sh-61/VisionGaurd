import { useMemo, useState } from 'react';
import { local } from './api';
import type { SharedAccount, SharedSite } from './types';
import { Confirm, Problem, Toast, useAction, whenText } from './ui';
import { useLoad } from './useLoad';

type Role = 'admin' | 'it';
const ROLE_LABEL: Record<Role, string> = { admin: 'Admin', it: 'IT' };

/** What the person will be able to do, said before the owner saves. */
function assignSentence(who: string, site: SharedSite | undefined, role: Role): string {
  const where = site ? `${site.name} (${site.id})` : 'that site';
  const can =
    role === 'admin'
      ? "Admin gets the site's full console, including its accounts."
      : "IT gets the technical side of the site's console, as the Roles page lists it.";
  return `${who} will be able to sign in to ${where} as ${ROLE_LABEL[role]} from the website. ${can} It replaces any site they have now.`;
}

/** Everyone who signed up, and which site (if any) each one belongs to.
 *  Owner's PC only: the secret key is read by the console program, never by this page. */
export function Accounts({ onBack }: { onBack: () => void }) {
  const view = useLoad(() => local.accounts(), []);
  const [search, setSearch] = useState('');
  const [deleted, setDeleted] = useState('');
  // Kept here, not in a card or a row: a search or a failed reload takes those off the page.
  const [made, setMade] = useState<MadePassword | null>(null);
  const data = view.data;
  const sites = data?.sites ?? [];
  const accounts = data?.accounts ?? [];

  const shown = useMemo(() => {
    const q = search.trim().toLowerCase();
    return q ? accounts.filter((a) => `${a.name} ${a.email}`.toLowerCase().includes(q)) : accounts;
  }, [accounts, search]);

  return (
    <div className="dc-home">
      <div>
        <h1>Accounts and sites</h1>
        <div className="dc-muted">
          Everyone with a website account, and the sites they can open. Only this PC can change it.
        </div>
      </div>
      <div>
        <button type="button" className="dc-btn dc-btn--small" onClick={onBack}>
          All boxes
        </button>
      </div>

      {made?.warning && <Problem text={made.warning} />}
      {made && <PasswordNote email={made.email} password={made.password} onClose={() => setMade(null)} />}

      {view.error && <Problem text={view.error} />}
      {view.loading && !data && <div className="dc-muted">Loading...</div>}

      {data && data.state === 'no_key' && (
        <div className="dc-card">
          <h2>The Supabase secret key is not on this PC</h2>
          <div className="dc-muted">{data.message}</div>
          <div>
            <button type="button" className="dc-btn" onClick={view.reload}>
              Check again
            </button>
          </div>
        </div>
      )}
      {data && data.state === 'invalid' && (
        <div className="dc-card">
          <h2>The Supabase settings are wrong</h2>
          <div className="dc-muted">{data.message}</div>
          <div>
            <button type="button" className="dc-btn" onClick={view.reload}>
              Check again
            </button>
          </div>
        </div>
      )}
      {data && data.state === 'unreachable' && (
        <div className="dc-card">
          <h2>Supabase did not answer</h2>
          <div className="dc-muted">{data.message}</div>
          {data.since && <div className="dc-faint">Not answering since {whenText(data.since)}.</div>}
          <div>
            <button type="button" className="dc-btn" onClick={view.reload}>
              Try again
            </button>
          </div>
        </div>
      )}

      {data && !['ok', 'no_key', 'invalid', 'unreachable'].includes(data.state) && (
        // `refused` (Supabase answered but said no) and any state added later: never a blank page
        <div className="dc-card">
          <h2>{data.state === 'refused' ? 'Supabase refused the request' : 'Accounts cannot be shown'}</h2>
          <div className="dc-muted">{data.message ?? `State: ${data.state}`}</div>
          <div>
            <button type="button" className="dc-btn" onClick={view.reload}>
              Check again
            </button>
          </div>
        </div>
      )}

      {data && data.state === 'ok' && (
        <>
          <SitesCard sites={sites} onChanged={view.reload} />
          <AddAccountCard sites={sites} onChanged={view.reload} waiting={made !== null} onMade={setMade} />
          <div className="dc-card">
            <h2>People ({accounts.length})</h2>
            <input
              className="dc-search"
              type="search"
              placeholder="Search by name or email"
              aria-label="Search accounts"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setDeleted('');
              }}
            />
            {deleted && <Toast text={deleted} />}
            {accounts.length === 0 && <div className="dc-muted">No accounts yet.</div>}
            {accounts.length > 0 && shown.length === 0 && <div className="dc-muted">No one matches that search.</div>}
            <div>
              {shown.map((a) => (
                <AccountRow key={a.id} account={a} sites={sites} onChanged={view.reload} onDeleted={setDeleted} waiting={made !== null} onMade={setMade} />
              ))}
            </div>
          </div>
        </>
      )}
    </div>
  );
}

interface MadePassword {
  email: string;
  password: string;
  warning?: string | null;
}

/** A password the owner has to pass on. It is on this page only, until it is closed. */
function PasswordNote({ email, password, onClose }: { email: string; password: string; onClose: () => void }) {
  const [copied, setCopied] = useState(false);
  async function copy() {
    try {
      await navigator.clipboard.writeText(password);
      setCopied(true);
    } catch {
      setCopied(false);
    }
  }
  return (
    <div className="dc-note" role="status" style={{ position: 'sticky', top: 8, zIndex: 5, boxShadow: '0 14px 36px rgba(20,30,25,.16)' }}>
      <b>Password for {email}.</b> It will not be shown again. Give it to the person now.
      <div className="dc-mono" style={{ fontSize: 18, letterSpacing: '.06em', color: 'var(--dc-ink)', margin: '8px 0', userSelect: 'all' }}>{password}</div>
      <div className="dc-inline">
        <button type="button" className="dc-btn dc-btn--small" onClick={() => void copy()}>
          {copied ? 'Copied' : 'Copy'}
        </button>
        <button type="button" className="dc-btn dc-btn--small" onClick={onClose}>
          I have saved it
        </button>
      </div>
    </div>
  );
}

function AddAccountCard({ sites, onChanged, waiting, onMade }: { sites: SharedSite[]; onChanged: () => void; waiting: boolean; onMade: (made: MadePassword) => void }) {
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [siteId, setSiteId] = useState('');
  const [role, setRole] = useState<Role>('admin');
  const { busy, toast, run } = useAction();

  function add() {
    void run('add', async () => {
      try {
        onMade((await local.addAccount(name.trim(), email.trim(), siteId, role)).data);
        setName('');
        setEmail('');
      } finally {
        onChanged();
      }
    });
  }

  return (
    <div className="dc-card">
      <h2>Add an account</h2>
      <div className="dc-muted">You get a password to give to the person. No email is sent.</div>
      <div className="dc-grid2">
        <label className="dc-field">
          <span>Name</span>
          <input value={name} onChange={(e) => setName(e.target.value)} autoComplete="off" />
        </label>
        <label className="dc-field">
          <span>Email</span>
          <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="off" />
        </label>
        <label className="dc-field">
          <span>Site</span>
          <select value={siteId} onChange={(e) => setSiteId(e.target.value)}>
            <option value="">No site yet</option>
            {sites.map((s) => (
              <option key={s.id} value={s.id}>
                {s.name} ({s.id})
              </option>
            ))}
          </select>
        </label>
        <label className="dc-field">
          <span>Role</span>
          <select value={role} disabled={!siteId} onChange={(e) => setRole(e.target.value as Role)}>
            <option value="admin">Admin</option>
            <option value="it">IT</option>
          </select>
        </label>
      </div>
      <div>
        <button type="button" className="dc-btn dc-btn--primary" disabled={busy !== null || waiting || !name.trim() || !email.trim()} onClick={add}>
          {busy ? 'Adding...' : 'Add account'}
        </button>
      </div>
      {toast?.bad && <Problem text={toast.text} />}
    </div>
  );
}

function AccountRow({ account, sites, onChanged, onDeleted, waiting, onMade }: { account: SharedAccount; sites: SharedSite[]; onChanged: () => void; onDeleted: (said: string) => void; waiting: boolean; onMade: (made: MadePassword) => void }) {
  const [open, setOpen] = useState(false);
  const [siteId, setSiteId] = useState(account.assignment?.siteId ?? sites[0]?.id ?? '');
  const [role, setRole] = useState<Role>(account.assignment?.role ?? 'admin');
  const [confirm, setConfirm] = useState<'assign' | 'remove' | 'owner' | 'password' | 'delete' | null>(null);
  const { busy, toast, run } = useAction();

  const who = account.name || account.email;
  const given = account.assignment;
  const site = sites.find((s) => s.id === siteId);
  const givenSite = sites.find((s) => s.id === given?.siteId);

  function change(label: string, work: () => Promise<unknown>, said: string) {
    setConfirm(null);
    void run(label, async () => {
      await work();
      onChanged();
      return said;
    });
  }

  return (
    <div className="dc-acc-row">
      <div className="dc-acc-head">
        <span className="dc-avatar" aria-hidden="true">{(who[0] ?? '?').toUpperCase()}</span>
        <span style={{ minWidth: 0 }}>
          <b>{who}</b>
          <br />
          <span className="dc-faint">{account.name ? account.email : ''}</span>
        </span>
        <span className="dc-faint">
          Signed up {whenText(account.createdAt) || 'unknown'}
          <br />
          {account.lastSignInAt ? `Last sign-in ${whenText(account.lastSignInAt)}` : 'Never signed in'}
        </span>
        <span>
          {given ? (
            <>
              {givenSite ? givenSite.name : given.siteId} · <b>{ROLE_LABEL[given.role]}</b>
              {given.alert && <div className="dc-faint">Gets offline emails</div>}
            </>
          ) : (
            <span className="dc-muted">Not assigned</span>
          )}
        </span>
        <span className="dc-inline">
          {account.isSuper && <span className="dc-chip dc-chip--dark">OWNER</span>}
          <button type="button" className="dc-btn dc-btn--small" aria-expanded={open} onClick={() => setOpen(!open)}>
            {open ? 'Close' : 'Manage'}
          </button>
        </span>
      </div>

      {open && (
        <div className="dc-acc-panel">
          <div className="dc-inline">
            <label className="dc-field">
              <span>Site</span>
              <select value={siteId} onChange={(e) => setSiteId(e.target.value)} disabled={sites.length === 0}>
                {sites.length === 0 && <option value="">No sites yet</option>}
                {sites.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name} ({s.id})
                  </option>
                ))}
              </select>
            </label>
            <label className="dc-field">
              <span>Role</span>
              <select value={role} onChange={(e) => setRole(e.target.value as Role)}>
                <option value="admin">Admin</option>
                <option value="it">IT</option>
              </select>
            </label>
            <button
              type="button"
              className="dc-btn dc-btn--primary"
              style={{ alignSelf: 'flex-end' }}
              disabled={!siteId || busy !== null}
              onClick={() => setConfirm('assign')}
            >
              Assign
            </button>
          </div>

          {confirm === 'assign' && (
            <Confirm
              title={`Assign ${who}?`}
              body={assignSentence(who, site, role)}
              action="Save"
              onCancel={() => setConfirm(null)}
              onConfirm={() =>
                change('assign', () => local.assign(account.id, siteId, role), `${who} is now ${ROLE_LABEL[role]} on ${site?.name ?? siteId}.`)
              }
            />
          )}

          {given && (
            <label className="dc-inline">
              <input
                type="checkbox"
                checked={given.alert}
                disabled={busy !== null}
                onChange={(e) =>
                  change(
                    'alert',
                    () => local.alert(account.id, given.siteId, e.target.checked),
                    e.target.checked ? `${who} will get offline emails for this site.` : `${who} will not get offline emails.`,
                  )
                }
              />
              <span>Gets offline emails for this site</span>
            </label>
          )}

          <div className="dc-inline">
            {given && (
              <button type="button" className="dc-btn dc-btn--small dc-btn--danger" disabled={busy !== null} onClick={() => setConfirm('remove')}>
                Remove from site
              </button>
            )}
            <button type="button" className="dc-btn dc-btn--small" disabled={busy !== null} onClick={() => setConfirm('owner')}>
              {account.isSuper ? 'Remove owner' : 'Make owner'}
            </button>
            <button type="button" className="dc-btn dc-btn--small" disabled={busy !== null || waiting} onClick={() => setConfirm('password')}>
              New password
            </button>
            <button type="button" className="dc-btn dc-btn--small dc-btn--danger" disabled={busy !== null || account.isSuper} title={account.isSuper ? 'Remove owner first' : undefined} onClick={() => setConfirm('delete')}>
              Delete account
            </button>
          </div>

          {confirm === 'password' && (
            <Confirm
              title={`Make a new password for ${who}?`}
              body="They can no longer sign in with the old one. You see the new one once, to give to them. A console they already have open stays open."
              action="Make password"
              onCancel={() => setConfirm(null)}
              onConfirm={() => {
                setConfirm(null);
                void run('password', async () => {
                  onMade((await local.newPassword(account.id)).data);
                });
              }}
            />
          )}
          {confirm === 'delete' && (
            <Confirm
              title={`Delete ${account.email} for good?`}
              body="This cannot be undone. They can no longer sign in on the website. If they signed in before, a box can still let them in for up to 1 hour. To stop that now, turn off their account in that box's own Accounts page."
              action="Delete"
              onCancel={() => setConfirm(null)}
              onConfirm={() => {
                setConfirm(null);
                void run('delete', async () => {
                  await local.deleteAccount(account.id);
                  onDeleted(`${account.email} was deleted.`);
                  onChanged();
                });
              }}
            />
          )}

          {confirm === 'remove' && (
            <Confirm
              title={`Remove ${who} from the site?`}
              body="They will no longer be able to open the site from the website, and their offline emails stop."
              action="Remove"
              onCancel={() => setConfirm(null)}
              onConfirm={() => change('remove', () => local.unassign(account.id), `${who} was removed from the site.`)}
            />
          )}
          {confirm === 'owner' && (
            <Confirm
              title={account.isSuper ? `Remove ${who} as owner?` : `Make ${who} an owner?`}
              body={
                account.isSuper
                  ? 'They will stop seeing every site.'
                  : 'An owner can open every site as Admin and see all of them. Only give this to yourself or someone you trust fully.'
              }
              action={account.isSuper ? 'Remove owner' : 'Make owner'}
              onCancel={() => setConfirm(null)}
              onConfirm={() =>
                change('owner', () => local.owner(account.id, !account.isSuper), account.isSuper ? `${who} is no longer an owner.` : `${who} is now an owner.`)
              }
            />
          )}
          {toast && <Toast text={toast.text} bad={toast.bad} />}
        </div>
      )}
      {!open && toast && <Toast text={toast.text} bad={toast.bad} />}
    </div>
  );
}

function SitesCard({ sites, onChanged }: { sites: SharedSite[]; onChanged: () => void }) {
  const [id, setId] = useState('');
  const [name, setName] = useState('');
  const [made, setMade] = useState<{ id: string; name: string; code: string } | null>(null);
  const [copied, setCopied] = useState(false);
  const { busy, toast, run } = useAction();

  function create() {
    void run('create', async () => {
      const reply = await local.createSite(id.trim(), name.trim());
      setMade({ id: reply.data.id, name: reply.data.name, code: reply.data.linkCode });
      setCopied(false);
      setId('');
      setName('');
      onChanged();
    });
  }

  async function copy() {
    if (!made) return;
    try {
      await navigator.clipboard.writeText(made.code);
      setCopied(true);
    } catch {
      setCopied(false);
    }
  }

  return (
    <div className="dc-card">
      <h2>Sites ({sites.length})</h2>
      {sites.length === 0 && <div className="dc-muted">No sites yet. Create the first one below.</div>}
      {sites.map((s) => (
        <div key={s.id}>
          <b>{s.name}</b> <span className="dc-mono">{s.id}</span>
        </div>
      ))}

      <div className="dc-grid2">
        <label className="dc-field">
          <span>Site id</span>
          <input value={id} onChange={(e) => setId(e.target.value)} placeholder="s2" />
        </label>
        <label className="dc-field">
          <span>Name</span>
          <input value={name} onChange={(e) => setName(e.target.value)} placeholder="Compound B" />
        </label>
      </div>
      <div>
        <button type="button" className="dc-btn dc-btn--primary" disabled={busy !== null || !id.trim() || !name.trim()} onClick={create}>
          {busy ? 'Creating...' : 'Create site'}
        </button>
      </div>
      {toast?.bad && <Problem text={toast.text} />}

      {made && (
        <div className="dc-note" role="status">
          <b>Link code for {made.name} ({made.id}).</b> It will not be shown again. Copy it now and paste it on the box.
          <textarea className="dc-code" readOnly value={made.code} aria-label="Link code" onFocus={(e) => e.currentTarget.select()} />
          <div className="dc-inline">
            <button type="button" className="dc-btn dc-btn--small" onClick={() => void copy()}>
              {copied ? 'Copied' : 'Copy'}
            </button>
            <button type="button" className="dc-btn dc-btn--small" onClick={() => setMade(null)}>
              I have saved it
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
