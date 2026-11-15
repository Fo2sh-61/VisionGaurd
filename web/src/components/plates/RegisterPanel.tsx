/** The side panel's other two jobs on the Car plates page: the register form
 *  (add, edit, renew, blacklist, remove) and the import steps.
 *
 *  Two things carried over from v1 are load-bearing:
 *  - an alert that sent somebody here is cleared only once the form SAVED —
 *    closing the form leaves it waiting, and says so;
 *  - removing a car says what will happen before it happens: the register
 *    entry goes, its recorded passes stay. */

import { useEffect, useRef, useState } from 'react';
import { useLanguage, useT } from '@/app/LanguageContext';
import { useToast } from '@/app/ToastContext';
import { useAsync } from '@/app/useAsync';
import { DetailPanel } from '@/components/v2/DetailPanel';
import {
  addVehicle, editVehicle, getVehicleLastImport, getVehicleRegister, importVehicles,
  removeVehicle,
} from '@/services/api';
import { apiBase } from '@/services/http';
import {
  canonicalPlate, foldDigits, formatCount, formatEventTime, plateLatin,
} from '@/services/format';
import type * as W from '@/services/wire';

/** Somebody acting on a car: an alert's Add or Renew, the profile's Add, Add
 *  to blacklist, Renew or Edit, or "+ Add a vehicle" (empty plate).
 *  `passId` is the alert to clear after the form has saved, never before. */
export interface RegisterPrefill {
  plate: string;
  category?: string;
  passId?: string;
  renew?: boolean;
}

const EMPTY: W.VehicleRegistration = {
  plate: '', category: 'visitor', owner: '', phone: '', unit: '',
  carMake: '', carColour: '', validUntil: '', notes: '',
};

/** "ب ج د ١٢٣٤" back into its two halves for the two inputs. */
function splitPlate(text: string): { letters: string; number: string } {
  const number = foldDigits(text).replace(/[^0-9]/g, '');
  const letters = text.replace(/[0-9٠-٩۰-۹]/g, '').replace(/\s+/g, ' ').trim();
  return { letters, number };
}

async function findOnRegister(plate: string): Promise<W.RegisteredVehicle | null> {
  const wanted = canonicalPlate(plate);
  if (!wanted) return null;
  const found = await getVehicleRegister(wanted);
  return found.find((v) => canonicalPlate(v.plate) === wanted) ?? null;
}

export function RegisterForm({ prefill, onSaved, onClose }: {
  prefill: RegisterPrefill;
  /** Saved: the canonical plate, and the alert that sent the guard here. */
  onSaved: (plate: string, passId: string | undefined) => void;
  /** Closed without saving, or the entry was removed. */
  onClose: (removed?: boolean) => void;
}) {
  const t = useT();
  const toast = useToast();
  const [form, setForm] = useState<W.VehicleRegistration | null>(null);
  const [editing, setEditing] = useState<W.RegisteredVehicle | null>(null);
  const [letters, setLetters] = useState('');
  const [number, setNumber] = useState('');
  const [note, setNote] = useState<string | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const alive = useRef(true);
  useEffect(() => () => { alive.current = false; }, []);

  // A plate already on the register opens its EDIT form: adding it again
  // would only be refused.
  useEffect(() => {
    let cancelled = false;
    setForm(null);
    setConfirming(false);
    setProblem(null);
    void (async () => {
      let existing: W.RegisteredVehicle | null = null;
      let failed = false;
      try {
        existing = prefill.plate ? await findOnRegister(prefill.plate) : null;
      } catch {
        failed = true;
      }
      if (cancelled) return;
      const halves = splitPlate(existing ? existing.plateDisplay : prefill.plate);
      setLetters(halves.letters);
      setNumber(halves.number);
      setEditing(existing);
      setForm({
        ...(existing ? {
          plate: existing.plateDisplay,
          category: existing.category,
          owner: existing.owner ?? '',
          phone: existing.phone ?? '',
          unit: existing.unit ?? '',
          carMake: existing.carMake ?? '',
          carColour: existing.carColour ?? '',
          validUntil: existing.validUntil ?? '',
          notes: existing.notes ?? '',
        } : { ...EMPTY, plate: prefill.plate }),
        ...(prefill.category ? { category: prefill.category } : {}),
        ...(prefill.renew ? { validUntil: '' } : {}),
      });
      setNote(!prefill.plate ? null
        : failed ? t('v2.plates.prefillLookupFailed')
          : existing ? t('v2.plates.prefillExists') : t('v2.plates.prefillNew'));
    })();
    return () => { cancelled = true; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [prefill]);

  function close() {
    // Closing without saving leaves the alert where it was, and says so.
    if (prefill.passId) toast.show(t('v2.plates.alertKept'));
    onClose();
  }

  async function save() {
    const plate = `${letters.trim()} ${number.trim()}`.trim();
    if (!form || !plate) {
      setProblem(t('v2.plates.needsPlate'));
      return;
    }
    setBusy(true);
    setProblem(null);
    try {
      if (!editing && await findOnRegister(plate)) {
        setProblem(t('v2.plates.duplicate'));
        return;
      }
      const body = { ...form, plate };
      const saved = editing ? await editVehicle(editing.id, body) : await addVehicle(body);
      if (!alive.current) return;
      onSaved(saved.plate, prefill.passId);
    } catch (err) {
      setProblem(err instanceof Error && err.message ? err.message : t('v2.plates.notSaved'));
    } finally {
      if (alive.current) setBusy(false);
    }
  }

  async function drop() {
    if (!editing) return;
    setBusy(true);
    setProblem(null);
    try {
      await removeVehicle(editing.id);
      toast.show(t('v2.plates.regRemoved'));
      onClose(true);
    } catch (err) {
      setProblem(err instanceof Error && err.message ? err.message : t('v2.plates.notRemoved'));
      setBusy(false);
    }
  }

  const input = (key: keyof W.VehicleRegistration, label: string,
                 opts: { placeholder?: string; type?: string; ltr?: boolean; hint?: string; autoFocus?: boolean } = {}) => (
    <label className="pl1__field">
      {label}
      <input
        className="pl1__input"
        type={opts.type}
        dir={opts.ltr ? 'ltr' : undefined}
        placeholder={opts.placeholder}
        autoFocus={opts.autoFocus}
        value={(form?.[key] as string) ?? ''}
        onChange={(e) => setForm((f) => (f ? { ...f, [key]: e.target.value } : f))}
      />
      {opts.hint && <span className="pl1__hint">{opts.hint}</span>}
    </label>
  );

  return (
    <DetailPanel
      gap={16}
      label={t(editing ? 'v2.plates.editingV' : 'v2.plates.addVehicle')}
      onClose={close}
      head={(
        <div>
          <div className="pl1__ptitle">{t(editing ? 'v2.plates.editingV' : 'v2.plates.addVehicle')}</div>
          <div className="pl1__plead">{t(editing ? 'v2.plates.editLead' : 'v2.plates.addLead')}</div>
        </div>
      )}
    >
      {!form ? (
        <div className="pl1__muted">{t('v2.home.loading')}</div>
      ) : (
        <>
          <div className="pl1__field">
            {t('v2.plates.plateL')}
            <div className="pl1__halves">
              <input className="pl1__input pl1__ar" dir="rtl" value={letters} placeholder="ب ج د"
                aria-label={t('v2.plates.letters')} onChange={(e) => setLetters(e.target.value)} />
              <input className="pl1__input pl1__ar" dir="rtl" inputMode="numeric" value={number} placeholder="١٢٣٤"
                aria-label={t('v2.plates.digits')} onChange={(e) => setNumber(e.target.value)} />
            </div>
            <span className="pl1__hint">{t('v2.plates.plateHint')}</span>
          </div>
          <label className="pl1__field">
            {t('v2.plates.category')}
            <select
              className="pl1__input"
              value={form.category ?? 'visitor'}
              onChange={(e) => setForm({ ...form, category: e.target.value })}
            >
              <option value="staff">{t('v2.plates.catStaff')}</option>
              <option value="visitor">{t('v2.plates.catVisitor')}</option>
              <option value="vip">{t('v2.plates.catVip')}</option>
              <option value="blacklist">{t('v2.plates.catBlack')}</option>
            </select>
          </label>
          {input('owner', t('v2.plates.owner'), { placeholder: t('v2.plates.ownerPh') })}
          <div className="pl1__pair">
            {input('phone', t('v2.plates.phone'), { type: 'tel', ltr: true, placeholder: '01x xxx xxxx' })}
            {input('unit', t('v2.plates.unit'), { placeholder: t('v2.plates.unitPh') })}
            {input('carMake', t('v2.plates.carMake'), { placeholder: t('v2.plates.carMakePh') })}
            {input('carColour', t('v2.plates.colour'))}
          </div>
          {input('validUntil', t('v2.plates.validUntil'), {
            type: 'date', hint: t('v2.plates.validHint'), autoFocus: prefill.renew,
          })}
          {input('notes', t('v2.plates.notes'), { placeholder: t('v2.plates.notesPh') })}

          {note && (
            <div role="status" className="pl1__muted">
              {note}
              {prefill.renew && ` ${t('v2.plates.renewHint')}`}
              {form.category === 'blacklist' && prefill.category === 'blacklist' && ` ${t('v2.plates.blacklistHint')}`}
            </div>
          )}
          {problem && <div role="alert" className="v2-pl__problem">{problem}</div>}

          <div className="pl1__formfoot">
            <button type="button" className="pl1__save" disabled={busy} onClick={() => void save()}>
              {t(busy ? 'v2.plates.saving' : editing ? 'v2.plates.saveChanges' : 'v2.plates.addToReg')}
            </button>
            <button type="button" className="v2-pl__linkbtn v2-pl__linkbtn--grey" onClick={close}>
              {t('v2.plates.cancel')}
            </button>
          </div>

          {editing && !confirming && (
            <button type="button" className="pl1__danger" onClick={() => setConfirming(true)}>
              {t('v2.plates.removeReg')}
            </button>
          )}
          {editing && confirming && (
            <div className="pl1__confirm">
              <span>{t('v2.plates.removeRegQ', { plate: plateLatin(editing.plateDisplay) })}</span>
              <div>
                <button type="button" className="v2-pl__rdbtn" disabled={busy} onClick={() => void drop()}>
                  {t('v2.plates.removeReg')}
                </button>
                <button type="button" className="v2-pl__linkbtn v2-pl__linkbtn--grey" onClick={() => setConfirming(false)}>
                  {t('v2.plates.cancel')}
                </button>
              </div>
            </div>
          )}
        </>
      )}
    </DetailPanel>
  );
}

export function ImportPanel({ onImported, onClose }: {
  onImported: () => void;
  onClose: () => void;
}) {
  const t = useT();
  const { language } = useLanguage();
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [result, setResult] = useState<W.VehicleImportResult | null>(null);
  const { data: last, reload } = useAsync(() => getVehicleLastImport(), [], null);
  const n = (v: number) => formatCount(v, language);

  async function upload(file: File) {
    setBusy(true);
    setProblem(null);
    setResult(null);
    try {
      setResult(await importVehicles(file));
      reload();
      onImported();
    } catch (err) {
      setProblem(err instanceof Error && err.message ? err.message : t('v2.plates.fileNotLoaded'));
    } finally {
      setBusy(false);
    }
  }

  return (
    <DetailPanel
      gap={16}
      label={t('v2.plates.importT')}
      onClose={onClose}
      head={<div className="pl1__ptitle">{t('v2.plates.importT')}</div>}
    >
      <div className="pl1__plead">{t('v2.plates.importLead')}</div>
      <div className="pl1__steps">
        <a href={`${apiBase}/vehicles/template`} className="pl1__step1">1 · {t('v2.plates.regTemplate')}</a>
        <label className={`pl1__step2${busy ? ' is-busy' : ''}`}>
          2 · {t(busy ? 'v2.plates.uploading' : 'v2.plates.upload')}
          <input
            type="file"
            accept=".csv,.xlsx,.xlsm"
            disabled={busy}
            style={{ display: 'none' }}
            onChange={(e) => {
              const file = e.target.files?.[0];
              if (file) void upload(file);
              e.target.value = '';
            }}
          />
        </label>
      </div>
      {/* A fact or nothing: a register nobody ever imported into draws no line. */}
      {last && (
        <div className="pl1__lastimport">
          {t('v2.plates.lastImport', { added: n(last.added) })}
          {last.skipped > 0 && ` · ${t('v2.plates.lastImportSkipped', { count: n(last.skipped) })}`}
          {last.rejected > 0 && ` · ${t('v2.plates.lastImportRejected', { count: n(last.rejected) })}`}
          {' · '}{formatEventTime(last.at, language)}
        </div>
      )}
      {/* Every rejected row is named: an office that believes a list is loaded
          finds out at the gate otherwise. */}
      {result && (
        <div className="pl1__muted">
          {t('v2.plates.importResult', {
            added: n(result.added), updated: n(result.skippedDuplicates), problems: n(result.problems.length),
          })}
          {result.problems.length > 0 && (
            <ul className="v2-pl__rejected">{result.problems.map((p) => <li key={p}>{p}</li>)}</ul>
          )}
        </div>
      )}
      {problem && <div role="alert" className="v2-pl__problem">{problem}</div>}
    </DetailPanel>
  );
}
