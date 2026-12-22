import { useEffect, useState } from 'react';
import { box } from '../api';
import { Confirm, Problem, Section, Toast, useAction } from '../ui';
import { useLoad } from '../useLoad';

/** Passwords, backups, storage and clearing test data. */
export function DataAccounts({ boxId }: { boxId: string }) {
  const api = box(boxId);
  const accounts = useLoad(() => api.accounts(), [boxId]);
  const storage = useLoad(() => api.storage(), [boxId]);
  const action = useAction();
  const [who, setWho] = useState('');
  const [otp, setOtp] = useState<{ password: string; name: string; note: string } | null>(null);
  const [restoreFile, setRestoreFile] = useState<File | null>(null);
  const [confirmRestore, setConfirmRestore] = useState(false);
  const [progress, setProgress] = useState<string | null>(null);
  const [clipDays, setClipDays] = useState<number | null>(null);
  const [word, setWord] = useState('');

  useEffect(() => {
    if (accounts.data?.length && !who) setWho(accounts.data[0].id);
  }, [accounts.data, who]);
  useEffect(() => {
    if (storage.data) setClipDays(storage.data.clipDays);
  }, [storage.data]);

  const selectStyle = { flex: 1, minWidth: 240, height: 44, border: '1px solid var(--dc-line)', borderRadius: 10, padding: '0 12px', background: '#fff' } as const;

  return (
    <>
      {action.toast && <Toast text={action.toast.text} bad={action.toast.bad} />}

      <Section title="Reset a password" lead="Gives a one-time password to read to the person. Every session of that account ends. The site's history says the password was reset, not by whom.">
        {accounts.error ? (
          <Problem text={accounts.error} />
        ) : (
          <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
            <select aria-label="Account" value={who} onChange={(e) => { setWho(e.target.value); setOtp(null); }} style={selectStyle}>
              {(accounts.data ?? []).map((a) => (
                <option key={a.id} value={a.id}>{a.name} ({a.role === 'admin' ? 'Manager' : 'Teacher'}){a.disabled ? ', disabled' : ''}</option>
              ))}
            </select>
            <button
              type="button"
              className="dc-btn dc-btn--primary"
              disabled={!who || action.busy !== null}
              onClick={() => action.run('otp', async () => {
                const r = (await api.oneTimePassword(who)).data;
                setOtp(r);
                return `One-time password made for ${r.name}. It is shown once.`;
              })}
            >
              Make one-time password
            </button>
          </div>
        )}
        {otp && (
          <>
            <div style={{ display: 'flex', alignItems: 'center', gap: 12, padding: '10px 14px', borderRadius: 10, background: 'var(--dc-bg)' }}>
              <span className="dc-muted">One-time password</span>
              <span className="dc-mono" style={{ fontSize: 16, letterSpacing: '.08em' }}>{otp.password}</span>
            </div>
            <div className="dc-faint">{otp.note}</div>
          </>
        )}
      </Section>

      <Section title="Backup and restore" lead="Settings, accounts, enrolled faces, history, the relay key and .env in one file. Clips are not included. Restoring replaces those on this box; what it replaces is kept on the box.">
        <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap', alignItems: 'center' }}>
          <button
            type="button"
            className="dc-btn dc-btn--primary"
            disabled={action.busy !== null}
            onClick={() => action.run('backup', async () => {
              setProgress('Making the backup on the box…');
              try {
                const offer = (await api.backup()).data;
                await api.download(offer, (d, t) => setProgress(`Downloading part ${d} of ${t}…`));
                return `Backup downloaded (${Math.ceil(offer.size / 1024)} KB). Keep it somewhere safe: it holds the site's accounts and faces.`;
              } finally {
                setProgress(null);
              }
            })}
          >
            {progress && action.busy === 'backup' ? progress : 'Download backup'}
          </button>
          <label className="dc-btn" style={{ display: 'inline-flex', alignItems: 'center', border: '1.5px dashed var(--dc-line-strong)', color: 'var(--dc-muted)', cursor: 'pointer' }}>
            {restoreFile ? restoreFile.name : 'Restore from a backup'}
            <input type="file" accept=".zip" style={{ display: 'none' }} onChange={(e) => { setRestoreFile(e.target.files?.[0] ?? null); setConfirmRestore(!!e.target.files?.[0]); }} />
          </label>
        </div>
        {confirmRestore && restoreFile && (
          <Confirm
            title="Restore this backup?"
            body={`${restoreFile.name} replaces the accounts, faces, history and settings on this box. The engine stops for about 30 seconds.`}
            action="Restore"
            onCancel={() => { setConfirmRestore(false); setRestoreFile(null); }}
            onConfirm={() => {
              setConfirmRestore(false);
              const file = restoreFile;
              void action.run('restore', async () => {
                try {
                  const id = await api.upload(file, 'backup', (d, t) => setProgress(`Sending part ${d} of ${t}…`));
                  return (await api.restore(id)).data.message;
                } finally {
                  setProgress(null);
                  setRestoreFile(null);
                }
              });
            }}
          />
        )}
        {progress && action.busy === 'restore' && <div className="dc-muted">{progress}</div>}
      </Section>

      <Section title="Storage">
        {storage.error ? (
          <Problem text={storage.error} />
        ) : storage.data ? (
          <>
            <div className="dc-muted" style={{ fontSize: 13 }}>
              {storage.data.diskUsedGb === null
                ? storage.data.diskReason
                : `Disk: ${storage.data.diskUsedGb.toFixed(0)} GB used of ${storage.data.diskTotalGb?.toFixed(0)} GB. Older clips are removed each night.`}
            </div>
            <div style={{ display: 'flex', gap: 10, alignItems: 'flex-end', flexWrap: 'wrap' }}>
              <label className="dc-field" style={{ minWidth: 220 }}>
                <span>Keep clips (days)</span>
                <select value={clipDays ?? ''} onChange={(e) => setClipDays(Number(e.target.value))} style={{ ...selectStyle, flex: 'none' }}>
                  {storage.data.clipChoices.map((d) => <option key={d} value={d}>{d}</option>)}
                </select>
              </label>
              <button
                type="button"
                className="dc-btn"
                disabled={clipDays === null || clipDays === storage.data.clipDays || action.busy !== null}
                onClick={() => action.run('storage', async () => {
                  await api.saveStorage(clipDays!);
                  storage.reload();
                  return `Clips are now kept ${clipDays} days.`;
                })}
              >
                Save
              </button>
            </div>
            <div className="dc-faint">{storage.data.historyNote}</div>
          </>
        ) : (
          <div className="dc-muted">Loading…</div>
        )}
      </Section>

      <Section title="Clear test data" lead="Before handing the box over. Removes events, clips and attendance. Accounts, cameras, faces and settings stay. Weapon alerts are never removed. Cannot be undone.">
        <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap', alignItems: 'center' }}>
          <label style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            <span className="dc-muted" style={{ fontSize: 13.5 }}>Type CLEAR to confirm</span>
            <input value={word} onChange={(e) => setWord(e.target.value)} className="dc-mono" style={{ width: 120, height: 44, border: '1px solid var(--dc-line)', borderRadius: 10, padding: '0 12px' }} />
          </label>
          <button
            type="button"
            className="dc-btn"
            disabled={word.trim() !== 'CLEAR' || action.busy !== null}
            style={word.trim() === 'CLEAR' ? { border: 'none', background: 'var(--dc-red)', color: '#fff', fontWeight: 700 } : undefined}
            onClick={() => action.run('clear', async () => {
              const r = (await api.clear()).data;
              setWord('');
              return `Test data cleared: ${r.rows} rows and ${r.removed.files ?? 0} files. ${r.note}`;
            })}
          >
            Clear test data
          </button>
        </div>
      </Section>
    </>
  );
}
