import '@/styles/nursery/rooms.css';
import { useState } from 'react';
import { useT } from '@/app/LanguageContext';
import { useToast } from '@/app/ToastContext';
import { markRoomRuler, setRoomRuler } from '@/services/api';
import type { Room, Ruler } from '@/types';
import { startRows, type RulerRow as Row } from './rulerRows';

/** Floor ruler: two people of known height, one near the camera and one far.
 *  The engine measures where each stands; the person only types the heights.
 *  Until it is set, children are not measured (and the page says so). */

const CM_MIN = 80;
const CM_MAX = 220;

const pct = (n: number) => String(Math.round(n * 100));

export function RoomRuler({ room, cameraSame }: {
  /** The saved room; null for a new one, which has no ruler yet. */
  room: Room | null;
  /** False when the camera was changed and not saved yet. */
  cameraSame: boolean;
}) {
  const t = useT();
  const toast = useToast();
  const [saved, setSaved] = useState<Ruler | null>(room?.ruler ?? null);
  const [rows, setRows] = useState<[Row, Row]>(() => startRows(room?.ruler ?? null));
  const [busy, setBusy] = useState<number | 'save' | 'clear' | null>(null);
  const [problem, setProblem] = useState<string | null>(null);

  if (!room || !cameraSame) {
    return (
      <div className="ed__ruler">
        <div className="ed__ruler-title">{t('v2.rooms.rulerTitle')}</div>
        <span className="ed__help">{t('v2.rooms.rulerSaveFirst')}</span>
      </div>
    );
  }

  const fail = (e: unknown) => setProblem(e instanceof Error ? e.message : t('v2.rooms.engineRefused'));
  const cmOf = (r: Row) => (/^\d+$/.test(r.cm) ? Number(r.cm) : NaN);
  const ready = rows.every((r) => r.mark !== null && cmOf(r) >= CM_MIN && cmOf(r) <= CM_MAX);

  function patch(i: 0 | 1, change: Partial<Row>) {
    setRows((old) => (i === 0 ? [{ ...old[0], ...change }, old[1]] : [old[0], { ...old[1], ...change }]));
  }

  async function measure(i: 0 | 1) {
    setBusy(i);
    setProblem(null);
    try {
      const m = await markRoomRuler(room!.id);
      patch(i, { mark: { footY: m.footY, height: m.height } });
    } catch (e) {
      fail(e);
    } finally {
      setBusy(null);
    }
  }

  async function save() {
    if (!ready) { setProblem(t('v2.rooms.rulerNeed')); return; }
    setBusy('save');
    setProblem(null);
    try {
      const marks = rows.map((r) => ({ footY: r.mark!.footY, height: r.mark!.height, cm: cmOf(r) }));
      const next = await setRoomRuler(room!.id, marks);
      setSaved(next.ruler);
      toast.show(t('v2.rooms.rulerSaved'), 'good');
    } catch (e) {
      fail(e);
    } finally {
      setBusy(null);
    }
  }

  async function clear() {
    setBusy('clear');
    setProblem(null);
    try {
      await setRoomRuler(room!.id, []);
      setSaved(null);
      setRows(startRows(null));
      toast.show(t('v2.rooms.rulerCleared'), 'good');
    } catch (e) {
      fail(e);
    } finally {
      setBusy(null);
    }
  }

  const labels = ['v2.rooms.rulerNear', 'v2.rooms.rulerFar'] as const;
  return (
    <div className="ed__ruler">
      <div className="ed__ruler-title">{t('v2.rooms.rulerTitle')}</div>
      <span className="ed__help">{t('v2.rooms.rulerHow')}</span>
      {rows.map((r, i) => (
        <div className="ed__ruler-row" key={labels[i]}>
          <span className="ed__ruler-name">{t(labels[i])}</span>
          <button type="button" className="ed__tool" disabled={busy !== null}
            onClick={() => void measure(i as 0 | 1)}>
            {busy === i ? t('v2.rooms.rulerMeasuring') : t('v2.rooms.rulerMeasure')}
          </button>
          <input type="number" inputMode="numeric" className="ed__input ed__input--num" min={CM_MIN} max={CM_MAX} value={r.cm} dir="ltr"
            aria-label={`${t(labels[i])} · ${t('v2.rooms.rulerCm')}`}
            placeholder={t('v2.rooms.rulerCm')}
            onChange={(e) => patch(i as 0 | 1, { cm: e.target.value })} />
          <span className="ed__help ed__ruler-note">
            {r.mark
              ? t('v2.rooms.rulerMeasured', { y: pct(r.mark.footY), h: pct(r.mark.height) })
              : t('v2.rooms.rulerNotMeasured')}
          </span>
        </div>
      ))}
      <div className="ed__tools">
        <button type="button" className="ed__tool" disabled={busy !== null || !ready}
          onClick={() => void save()}>
          {t('v2.rooms.rulerSave')}
        </button>
        <button type="button" className="ed__tool" disabled={busy !== null || (!saved && !rows.some((r) => r.mark || r.cm))}
          onClick={() => void clear()}>
          {t('v2.rooms.rulerClear')}
        </button>
      </div>
      {problem && <div role="alert" className="ed__error">{problem}</div>}
      <span className={`ed__help${saved ? '' : ' ed__help--warn'}`}>
        {saved ? t('v2.rooms.rulerIsSet', { who: saved.setBy }) : t('v2.rooms.rulerNotSet')}
      </span>
    </div>
  );
}
