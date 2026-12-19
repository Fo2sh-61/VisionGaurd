/** Cameras > Recordings: every recording saved on this box, the disk it lives
 *  on, and a normal video player. A sub-page of Cameras; the live page is
 *  unchanged. Renaming and deleting are an administrator's — the engine
 *  decides that (`/recordings` in ADMIN_WRITE_PREFIXES); hiding the buttons
 *  is only a hint. Nothing here is made up: an engine that cannot list
 *  recordings says so with its reason. */

import { useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAccount } from '@/app/AuthContext';
import { useLanguage } from '@/app/LanguageContext';
import { useAsync } from '@/app/useAsync';
import { Empty } from '@/components/ui';
import { PageHead } from '@/components/v2/PageHead';
import { deleteRecording, editRecording, getRecordings } from '@/services/api';
import type { RecordingList, SavedRecording } from '@/types';

const EMPTY: RecordingList = { ok: true, reason: null, storage: null, items: [] };

function gb(bytes: number): string {
  if (bytes < 1024 ** 3) return `${Math.max(1, Math.round(bytes / 1024 ** 2)).toLocaleString()} MB`;
  return `${(bytes / 1024 ** 3).toLocaleString(undefined, { maximumFractionDigits: 1 })} GB`;
}

function length(seconds: number | null): string {
  if (seconds == null) return '—';
  const s = Math.round(seconds);
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
}

export function Recordings() {
  const { t, language } = useLanguage();
  const navigate = useNavigate();
  const admin = useAccount().role === 'admin';
  const { data, error, reload } = useAsync(() => getRecordings(language), [language], EMPTY, 10000);
  const [camera, setCamera] = useState<string>('');
  const [find, setFind] = useState('');
  const [open, setOpen] = useState<SavedRecording | null>(null);
  const [editing, setEditing] = useState(false);
  const [title, setTitle] = useState('');
  const [note, setNote] = useState('');
  const [message, setMessage] = useState<string | null>(null);

  const cameras = useMemo(() => {
    const seen = new Map<string, { name: string; n: number }>();
    for (const r of data.items) {
      const c = seen.get(r.cameraId) ?? { name: r.cameraName, n: 0 };
      c.n += 1;
      seen.set(r.cameraId, c);
    }
    return [...seen.entries()];
  }, [data.items]);

  const shown = data.items.filter((r) => {
    if (camera && r.cameraId !== camera) return false;
    const q = find.trim().toLowerCase();
    if (!q) return true;
    return [r.title, r.note, r.cameraName, r.name].some((v) => v?.toLowerCase().includes(q));
  });

  const st = data.storage;
  const full = st ? st.freeBytes <= st.reserveBytes : false;

  const play = (r: SavedRecording) => {
    setOpen(r);
    setEditing(false);
    setTitle(r.title ?? '');
    setNote(r.note ?? '');
    setMessage(null);
  };

  const save = async () => {
    if (!open) return;
    try {
      await editRecording(open.name, title, note);
      setEditing(false);
      setOpen({ ...open, title: title || null, note: note || null });
      reload();
    } catch (e) {
      setMessage(e instanceof Error ? e.message : String(e));
    }
  };

  const remove = async () => {
    if (!open || !window.confirm(t('v2.cameras.recDeleteAsk'))) return;
    try {
      await deleteRecording(open.name);
      setOpen(null);
      reload();
    } catch (e) {
      setMessage(e instanceof Error ? e.message : String(e));
    }
  };

  return (
    <div className="cb-page">
      <PageHead
        title={t('v2.cameras.recordings')}
        lead={t('v2.cameras.recordingsSub')}
        actions={
          <button type="button" className="rec-btn" onClick={() => navigate('/cameras')}>
            {t('v2.cameras.recordingsBack')}
          </button>
        }
      />

      {error && <div className="cb-note">{error}</div>}
      {!data.ok && <div className="cb-note">{data.reason}</div>}

      {st && (
        <section className="rec-store" aria-label={t('v2.cameras.storage')}>
          <div className="rec-store__head">
            <b>{t('v2.cameras.storage')}</b>
            <span dir="ltr">{t('v2.cameras.storageFree', { free: gb(st.freeBytes), total: gb(st.totalBytes) })}</span>
          </div>
          <div className="rec-store__bar" aria-hidden="true">
            <div className="rec-store__used"
              style={{ width: `${Math.max(0, (st.totalBytes - st.freeBytes - st.recordingsBytes) / st.totalBytes) * 100}%` }} />
            <div className="rec-store__rec" style={{ width: `${(st.recordingsBytes / st.totalBytes) * 100}%` }} />
            <div className="rec-store__res" style={{ width: `${(st.reserveBytes / st.totalBytes) * 100}%` }} />
          </div>
          <div className="rec-store__legend">
            {t('v2.cameras.storageLegend', { rec: gb(st.recordingsBytes), reserve: gb(st.reserveBytes) })}
          </div>
          {full && <div className="cb-note" role="status">{t('v2.cameras.storageFull')}</div>}
        </section>
      )}

      {open && (
        <section className="rec-player" aria-label={open.title ?? open.name}>
          <div className="rec-store__head">
            <b>{open.title ?? `${open.cameraName} · ${open.when}`}</b>
            <span className="rec-card__sub">
              {open.cameraName} · {open.when} · {length(open.seconds)} · {gb(open.bytes)}
              {open.startedBy ? ` · ${t('v2.cameras.recBy', { name: open.startedBy })}` : ''}
            </span>
          </div>
          {/* The browser's own player: play, pause, seek, sound, speed, full screen. */}
          <video key={open.name} src={open.url} controls autoPlay playsInline preload="metadata" />
          {open.note && !editing && <div>{open.note}</div>}
          {editing && (
            <div className="rec-player__foot">
              <input className="cb-search" value={title} placeholder={t('v2.cameras.recTitle')}
                aria-label={t('v2.cameras.recTitle')} onChange={(e) => setTitle(e.target.value)} />
              <input className="cb-search" value={note} placeholder={t('v2.cameras.recNote')}
                aria-label={t('v2.cameras.recNote')} onChange={(e) => setNote(e.target.value)} />
              <button type="button" className="cb-wallbtn" onClick={() => void save()}>{t('v2.cameras.recSave')}</button>
            </div>
          )}
          {message && <div className="cb-note" role="status">{message}</div>}
          <div className="rec-player__foot">
            <a className="cb-wallbtn" href={open.url} download={open.name}>{t('v2.cameras.recDownload')}</a>
            {admin && (
              <button type="button" className="rec-btn" onClick={() => setEditing((v) => !v)}>
                {t('v2.cameras.recRename')}
              </button>
            )}
            {admin && (
              <button type="button" className="rec-btn" style={{ borderColor: 'var(--rd)', color: 'var(--rd)' }}
                onClick={() => void remove()}>
                {t('v2.cameras.recDelete')}
              </button>
            )}
          </div>
        </section>
      )}

      <div className="v2-chips" style={{ display: 'flex', flexWrap: 'wrap', gap: 8, alignItems: 'center' }}>
        <button type="button" className={`chip-btn ${camera === '' ? 'chip-btn--on' : 'chip-btn--off'}`}
          onClick={() => setCamera('')}>
          {t('v2.cameras.recAll')} {data.items.length}
        </button>
        {cameras.map(([id, c]) => (
          <button key={id} type="button" className={`chip-btn ${camera === id ? 'chip-btn--on' : 'chip-btn--off'}`}
            onClick={() => setCamera(id)}>
            {c.name} {c.n}
          </button>
        ))}
        <label className="cb-search">
          <input type="search" value={find} placeholder={t('v2.cameras.recFind')}
            aria-label={t('v2.cameras.recFind')} onChange={(e) => setFind(e.target.value)} />
        </label>
      </div>

      {data.ok && data.items.length === 0 && <Empty className="cb-note">{t('v2.cameras.recordingsNone')}</Empty>}

      <div className="rec-grid">
        {shown.map((r) => (
          <div key={r.name} className="rec-card">
            <button type="button" className="rec-card__thumb" onClick={() => play(r)}
              aria-label={r.title ?? `${r.cameraName} ${r.when}`}>
              <video src={`${r.url}#t=1`} preload="metadata" muted />
              <span><b>{r.cameraName}</b><span>{gb(r.bytes)}</span></span>
              <span><span>{r.when}</span><span className="rec-card__len" dir="ltr">{length(r.seconds)}</span></span>
            </button>
            <div className="rec-card__title">{r.title ?? `${r.cameraName} · ${r.when}`}</div>
            {r.startedBy && <div className="rec-card__sub">{t('v2.cameras.recBy', { name: r.startedBy })}</div>}
          </div>
        ))}
      </div>
    </div>
  );
}
