import { useState } from 'react';
import { useT } from '@/app/LanguageContext';
import { useToast } from '@/app/ToastContext';
import { editCamera, getCameraSources } from '@/services/api';
import type { CameraSource } from '@/types';

/** How long to watch for the stream to come back after a reconnect: the
 *  engine reopens it at once, and a camera that answers does so in seconds. */
const CHECKS = 5;
const GAP_MS = 2000;

const wait = (ms: number) => new Promise((resolve) => { setTimeout(resolve, ms); });

/** The top of an open camera whose picture is missing: what is wrong, in one
 *  line, and the one thing to do about it (design, 23 Nov 2026).
 *
 *  A wrong password is fixed here: the user name and password are sent to the
 *  engine, which writes them into the stream address and reopens it. A camera
 *  that is not answering cannot be fixed from a browser - the engine already
 *  retries on its own - so "Try again" only looks again, and says plainly
 *  whether it answered. Nothing turns green until the engine says it is up. */
export function SourceFix({ source, onChanged }: {
  source: CameraSource;
  onChanged: (updated: CameraSource) => void;
}) {
  const t = useT();
  const toast = useToast();
  const auth = source.status === 'auth';
  const [user, setUser] = useState('admin');
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');

  async function reconnect() {
    if (busy) return;
    if (auth && !password) {
      setMessage(t('v2.health.enterPwFirst'));
      return;
    }
    setBusy(true);
    setMessage('');
    try {
      if (auth) {
        const result = await editCamera(source.id, { username: user.trim() || 'admin', password });
        onChanged(result.camera);
      }
      for (let i = 0; i < CHECKS; i += 1) {
        await wait(GAP_MS);
        const now = (await getCameraSources()).find((s) => s.id === source.id);
        if (!now) break;
        if (now.status === 'ok') {
          onChanged(now);
          toast.show(t('v2.health.connectedAgain', { name: now.name }));
          return;
        }
        if (i === CHECKS - 1) onChanged(now);
      }
      setMessage(t(auth ? 'v2.health.stillAuth' : 'v2.health.stillDown'));
    } catch (error) {
      setMessage(error instanceof Error ? error.message : t('common.engineRefused'));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className={`st-fix st-fix--${auth ? 'auth' : 'down'}`}>
      <div>
        <div className="st-fix__t">{t(auth ? 'v2.health.fixAuthT' : 'v2.health.fixDownT')}</div>
        <div className="st-fix__s">{t(auth ? 'v2.health.fixAuthS' : 'v2.health.fixDownS')}</div>
      </div>
      {auth && (
        <div className="st-fix__fields">
          <div className="st-field">
            <label htmlFor={`fix-user-${source.id}`}>{t('v2.health.username')}</label>
            <input
              id={`fix-user-${source.id}`}
              dir="ltr"
              autoComplete="off"
              value={user}
              onChange={(e) => setUser(e.target.value)}
            />
          </div>
          <div className="st-field">
            <label htmlFor={`fix-pw-${source.id}`}>{t('v2.health.password')}</label>
            <input
              id={`fix-pw-${source.id}`}
              type="password"
              autoComplete="new-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              onKeyDown={(e) => { if (e.key === 'Enter') void reconnect(); }}
            />
          </div>
        </div>
      )}
      <div className="st-fix__act">
        <button type="button" className="st-primary" disabled={busy} onClick={() => void reconnect()}>
          {busy ? t('v2.health.connecting') : t(auth ? 'v2.health.reconnect' : 'v2.health.tryAgain')}
        </button>
        {message && <span role="status" style={{ fontSize: 13, color: 'var(--tx)' }}>{message}</span>}
      </div>
    </div>
  );
}
