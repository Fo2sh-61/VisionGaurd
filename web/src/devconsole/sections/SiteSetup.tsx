import { useEffect, useState } from 'react';
import { box } from '../api';
import type { SiteView } from '../types';
import { Problem, Section, Toast, useAction } from '../ui';
import { useLoad } from '../useLoad';

/** Site basics and the Gmail account alerts are sent from. The app password
 *  goes to the box once and is never shown again. */
export function SiteSetup({ boxId }: { boxId: string }) {
  const api = box(boxId);
  const loaded = useLoad(() => api.site(), [boxId]);
  const action = useAction();
  const [form, setForm] = useState({ name: '', timezone: '', hoursFrom: '', hoursTo: '', language: 'en' as 'en' | 'ar' });
  const [address, setAddress] = useState('');
  const [password, setPassword] = useState('');
  const [email, setEmail] = useState<SiteView['email'] | null>(null);

  function adopt(view: SiteView) {
    setForm({ name: view.name, timezone: view.timezone, hoursFrom: view.hoursFrom, hoursTo: view.hoursTo, language: view.language });
    setAddress(view.email.address ?? '');
    setPassword('');
    setEmail(view.email);
  }
  useEffect(() => {
    if (loaded.data) adopt(loaded.data);
  }, [loaded.data]);

  if (loaded.error && !loaded.data) return <Problem text={loaded.error} />;
  const view = loaded.data;
  if (!view) return <div className="dc-muted">Loading…</div>;
  const set = (key: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) =>
    setForm({ ...form, [key]: e.target.value });

  return (
    <>
      {action.toast && <Toast text={action.toast.text} bad={action.toast.bad} />}
      <Section title="Site">
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(220px, 100%), 1fr))', gap: 16 }}>
          <label className="dc-field"><span>Site name</span><input value={form.name} onChange={set('name')} /></label>
          <label className="dc-field">
            <span>Time zone</span>
            <select value={form.timezone} onChange={set('timezone')} style={{ height: 44, border: '1px solid var(--dc-line)', borderRadius: 10, padding: '0 12px', background: '#fff' }}>
              {view.timezones.map((tz) => <option key={tz}>{tz}</option>)}
            </select>
          </label>
          <label className="dc-field"><span>Working hours from</span><input type="time" value={form.hoursFrom} onChange={set('hoursFrom')} /></label>
          <label className="dc-field"><span>Working hours to</span><input type="time" value={form.hoursTo} onChange={set('hoursTo')} /></label>
          <label className="dc-field">
            <span>Default language for new accounts</span>
            <select value={form.language} onChange={set('language')} style={{ height: 44, border: '1px solid var(--dc-line)', borderRadius: 10, padding: '0 12px', background: '#fff' }}>
              <option value="ar">Arabic</option>
              <option value="en">English</option>
            </select>
          </label>
        </div>
      </Section>

      <Section title="Email alert sender" lead="The Gmail account alerts are sent from. The app password is stored on the box and never shown again.">
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(240px, 100%), 1fr))', gap: 16 }}>
          <label className="dc-field"><span>Gmail address</span><input type="email" value={address} placeholder="alerts@yourdomain" onChange={(e) => setAddress(e.target.value)} /></label>
          <label className="dc-field">
            <span>App password</span>
            <input type="password" value={password} autoComplete="new-password" placeholder={email?.set ? 'Saved. Type a new one to replace it' : '16 letters from Google'} onChange={(e) => setPassword(e.target.value)} />
          </label>
        </div>
        <div style={{ display: 'flex', gap: 10, alignItems: 'center', flexWrap: 'wrap' }}>
          <span className={`dc-chip ${email?.set ? 'dc-chip--soft' : 'dc-chip--amber'}`} style={{ fontSize: 12, padding: '3px 9px' }}>
            {email?.set ? `Set: alerts come from ${email.address}` : 'Not set: email alerts are skipped'}
          </span>
          <span style={{ flex: 1 }} />
          <button
            type="button"
            className="dc-btn dc-btn--small"
            disabled={action.busy !== null || !email?.set}
            title={email?.set ? undefined : 'Save a sender first'}
            onClick={() =>
              action.run('test', async () => {
                const r = (await api.testEmail()).data;
                if (!r.sent) throw new Error(r.reason ?? 'Not sent.');
                return `Test email sent to ${email?.address}. Check that inbox.`;
              })
            }
          >
            Send a test email
          </button>
        </div>
      </Section>

      <div style={{ display: 'flex', justifyContent: 'flex-end' }}>
        <button
          type="button"
          className="dc-btn dc-btn--primary"
          disabled={action.busy !== null}
          onClick={() =>
            action.run('save', async () => {
              const changedAddress = address.trim() !== (view.email.address ?? '');
              const result = (
                await api.saveSite({
                  ...form,
                  emailAddress: changedAddress || password ? address.trim() : null,
                  emailPassword: password || null,
                })
              ).data;
              adopt(result);
              return 'Saved on the box.';
            })
          }
        >
          {action.busy === 'save' ? 'Saving…' : 'Save'}
        </button>
      </div>
    </>
  );
}
