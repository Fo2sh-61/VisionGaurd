import { useMemo, useState } from 'react';
import { local } from './api';
import type { SharedAccount, SharedSite } from './types';
import { Confirm, Problem, Toast, useAction, whenText } from './ui';
import { useLoad } from './useLoad';

type Role = 'admin' | 'it';
const ROLE_LABEL: Record<Role, string> = { admin: 'Manager', it: 'Teacher' };

/** Everyone who signed up, and which site (if any) each one belongs to.
 *  Owner's PC only: the secret key is read by the console program, never by this page. */
export function Accounts({ onBack }: { onBack: () => void }) {
  const view = useLoad(() => local.accounts(), []);
  const [search, setSearch] = useState('');
  const [deleted, setDeleted] = useState('');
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
          <div className="dc-card">
            <h2>People ({accounts.length})</h2>
            {accounts.length > 5 && <input
              className="dc-search"
              type="search"
              placeholder="Search by name or email"
              aria-label="Search accounts"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setDeleted('');
              }}
            />}
            {deleted && <Toast text={deleted} />}
            {accounts.length === 0 && <div className="dc-muted">No accounts yet.</div>}
            {accounts.length > 0 && shown.length === 0 && <div className="dc-muted">No one matches that search.</div>}
            <div>
              {shown.map((a) => (
                <AccountRow key={a.id} account={a} sites={sites} onChanged={view.reload} onDeleted={setDeleted} />
              ))}
            </div>
          </div>
          <AddAccountCard sites={sites} onChanged={view.reload} />
          <SitesCard sites={sites} onChanged={view.reload} />
        </>
      )}
    </div>
  );
}

function AddAccountCard({ sites, onChanged }: { sites: SharedSite[]; onChanged: () => void }) {
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [siteId, setSiteId] = useState(sites.length === 1 ? sites[0].id : '');
  const [role, setRole] = useState<Role>('admin');
  const { busy, toast, run } = useAction();

  function add() {
    void run('add', async () => {
      const made = (await local.addAccount(name.trim(), email.trim(), password, siteId, role)).data;
      setName('');
      setEmail('');
      setPassword('');
      onChanged();
      if (made.warning) throw new Error(made.warning);
      return `${made.email} can sign in now.`;
    });
  }

  return (
    <form
      className="dc-card"
      onSubmit={(e) => {
        e.preventDefault();
        add();
      }}
    >
      <h2>Add an account</h2>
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
          <span>Password</span>
          <input value={password} onChange={(e) => setPassword(e.target.value)} placeholder="At least 8 characters" autoComplete="off" spellCheck={false} />
        </label>
        <label className="dc-field">
          <span>Site</span>
          <SiteSelect sites={sites} value={siteId} onChange={setSiteId} />
        </label>
        <label className="dc-field">
          <span>Role</span>
          <RoleSelect value={role} disabled={!siteId} onChange={setRole} />
        </label>
      </div>
      <div>
        <button type="submit" className="dc-btn dc-btn--primary" disabled={busy !== null || !name.trim() || !email.trim() || password.length < 8}>
          {busy ? 'Adding...' : 'Add account'}
        </button>
      </div>
      {toast && <Toast text={toast.text} bad={toast.bad} />}
    </form>
  );
}

function SiteSelect({ sites, value, disabled, label, onChange }: { sites: SharedSite[]; value: string; disabled?: boolean; label?: string; onChange: (id: string) => void }) {
  return (
    <select value={value} disabled={disabled} aria-label={label} onChange={(e) => onChange(e.target.value)}>
      <option value="">No site</option>
      {value && !sites.some((s) => s.id === value) && <option value={value}>{value}</option>}
      {sites.map((s) => (
        <option key={s.id} value={s.id}>
          {s.name}
        </option>
      ))}
    </select>
  );
}

function RoleSelect({ value, disabled, label, onChange }: { value: Role; disabled?: boolean; label?: string; onChange: (role: Role) => void }) {
  return (
    <select value={value} disabled={disabled} aria-label={label} onChange={(e) => onChange(e.target.value as Role)}>
      <option value="admin">Manager</option>
      <option value="it">Teacher</option>
    </select>
  );
}

/** Everything about one person, in place: a choice saves itself, a password saves on Enter. */
function AccountRow({ account, sites, onChanged, onDeleted }: { account: SharedAccount; sites: SharedSite[]; onChanged: () => void; onDeleted: (said: string) => void }) {
  const [password, setPassword] = useState('');
  const [deleting, setDeleting] = useState(false);
  const { busy, toast, run } = useAction();

  const who = account.name || account.email;
  const given = account.assignment;
  const role: Role = given?.role ?? 'admin';
  const nameOf = (id: string) => sites.find((s) => s.id === id)?.name ?? id;

  function change(work: () => Promise<unknown>, said: string) {
    void run('change', async () => {
      try {
        await work();
      } finally {
        onChanged(); // also after a failure: show what is really saved
      }
      return said;
    });
  }

  function place(siteId: string, next: Role) {
    if (siteId) change(() => local.assign(account.id, siteId, next), `Saved: ${ROLE_LABEL[next]} on ${nameOf(siteId)}.`);
    else change(() => local.unassign(account.id), 'Saved: no site.');
  }

  return (
    <div className="dc-acc-row">
      <div className="dc-acc-head">
        <span className="dc-avatar" aria-hidden="true">{(who[0] ?? '?').toUpperCase()}</span>
        <span style={{ minWidth: 0, overflowWrap: 'anywhere' }}>
          <b>{who}</b> {account.isSuper && <span className="dc-chip dc-chip--dark">DEVELOPER</span>}
          <br />
          <span className="dc-faint">{account.name ? account.email : ''}</span>
        </span>
        <span className="dc-faint">
          {account.lastSignInAt ? `Last sign-in ${whenText(account.lastSignInAt)}` : 'Never signed in'}
        </span>
        <button
          type="button"
          className="dc-btn dc-btn--small dc-btn--danger"
          disabled={busy !== null || account.isSuper}
          title={account.isSuper ? 'Take developer access away first' : undefined}
          onClick={() => setDeleting(true)}
        >
          Delete
        </button>
      </div>

      <div className="dc-acc-edit">
        <SiteSelect label={`Site of ${who}`} sites={sites} value={given?.siteId ?? ''} disabled={busy !== null} onChange={(id) => place(id, role)} />
        <RoleSelect label={`Role of ${who}`} value={role} disabled={busy !== null || !given} onChange={(next) => given && place(given.siteId, next)} />
        <form
          className="dc-acc-pass"
          onSubmit={(e) => {
            e.preventDefault();
            void run('password', async () => {
              await local.newPassword(account.id, password);
              setPassword('');
              return `The password of ${account.email} was changed.`;
            });
          }}
        >
          <input value={password} onChange={(e) => setPassword(e.target.value)} placeholder="Type a new password" aria-label={`New password for ${who}`} autoComplete="off" spellCheck={false} />
          <button type="submit" className="dc-btn dc-btn--small" disabled={busy !== null || password.length < 8} title={password.length < 8 ? 'At least 8 characters' : undefined}>
            Save password
          </button>
        </form>
      </div>

      {(given || account.isSuper) && (
        <div className="dc-inline">
          {given && (
            <label className="dc-inline dc-faint">
              <input
                type="checkbox"
                checked={given.alert}
                disabled={busy !== null}
                onChange={(e) =>
                  change(() => local.alert(account.id, given.siteId, e.target.checked), e.target.checked ? 'Saved: gets an email when the site is offline.' : 'Saved: no offline emails.')
                }
              />
              <span>Email them when the site is offline</span>
            </label>
          )}
          {account.isSuper && (
            <button type="button" className="dc-btn dc-btn--small" disabled={busy !== null} onClick={() => change(() => local.endDeveloper(account.id), 'Developer access was taken away.')}>
              Take developer access away
            </button>
          )}
        </div>
      )}

      {deleting && (
        <Confirm
          title={`Delete ${account.email} for good?`}
          body="This cannot be undone. If they signed in before, a box can still let them in for up to 1 hour."
          action="Delete"
          onCancel={() => setDeleting(false)}
          onConfirm={() => {
            setDeleting(false);
            void run('delete', async () => {
              await local.deleteAccount(account.id);
              onDeleted(`${account.email} was deleted.`);
              onChanged();
            });
          }}
        />
      )}
      {toast && <Toast text={toast.text} bad={toast.bad} />}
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
