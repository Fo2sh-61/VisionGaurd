/** The register form and the import steps, full screen on a phone (the
 *  console's `web/src/components/plates/RegisterPanel.tsx`, same props; the
 *  shell's Back replaces its close button).
 *
 *  Two things carried over from the console are load-bearing:
 *  - an alert that sent somebody here is cleared only once the form SAVED -
 *    leaving the form leaves it waiting (the page says so);
 *  - removing a car says what will happen before it happens: the register
 *    entry goes, its recorded passes stay. */

import { useEffect, useRef, useState } from 'react';
import { useLanguage, useT } from '@/app/LanguageContext';
import { useToast } from '@/app/ToastContext';
import { useAsync } from '@/app/useAsync';
import { Field, Select } from '@/components/ui';
import {
  addVehicle, editVehicle, getVehicleLastImport, getVehicleRegister, importVehicles,
  removeVehicle,
} from '@/services/api';
import {
  canonicalPlate, formatCount, formatEventTime, plateLatin,
} from '@/services/format';
import { apiBase } from '@/services/http';
import type * as W from '@/services/wire';
import { splitPlate } from './kit';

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

const CATEGORIES = ['staff', 'visitor', 'vip', 'blacklist'] as const;
const CATEGORY_WORD = {
  staff: 'v2.plates.catStaff', visitor: 'v2.plates.catVisitor',
  vip: 'v2.plates.catVip', blacklist: 'v2.plates.catBlack',
} as const;

async function findOnRegister(plate: string): Promise<W.RegisteredVehicle | null> {
  const wanted = canonicalPlate(plate);
  if (!wanted) return null;
  const found = await getVehicleRegister(wanted);
  return found.find((v) => canonicalPlate(v.plate) === wanted) ?? null;
}

export function RegisterForm({ prefill, onSaved, onClose }: {
  /** Keep the object steady between renders: a new one reloads the form. */
  prefill: RegisterPrefill;
  /** Saved: the canonical plate, and the alert that sent the guard here. */
  onSaved: (plate: string, passId: string | undefined) => void;
  /** Cancel, or the entry was removed. */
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
  useEffect(() => {
    alive.current = true;
    return () => { alive.current = false; };
  }, []);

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
                 opts: { placeholder?: string; type?: string; ltr?: boolean; hint?: string } = {}) => (
    <div>
      <Field label={label}>
        <input
          className="input"
          type={opts.type}
          dir={opts.ltr ? 'ltr' : undefined}
          placeholder={opts.placeholder}
          value={(form?.[key] as string) ?? ''}
          onChange={(e) => setForm((f) => (f ? { ...f, [key]: e.target.value } : f))}
        />
      </Field>
      {opts.hint && <div className="plp-hint">{opts.hint}</div>}
    </div>
  );

  return (
    <div className="plp-page">
      <div className="plead">{t(editing ? 'v2.plates.editLead' : 'v2.plates.addLead')}</div>
      {!form ? (
        <div className="plp-muted">{t('v2.home.loading')}</div>
      ) : (
        <>
          <div className="field">
            <span className="field__label">{t('v2.plates.plateL')}</span>
            <div className="plp-halves">
              <input className="input" dir="rtl" value={letters} placeholder="ب ج د"
                aria-label={t('v2.plates.letters')} onChange={(e) => setLetters(e.target.value)} />
              <input className="input" dir="rtl" inputMode="numeric" value={number} placeholder="١٢٣٤"
                aria-label={t('v2.plates.digits')} onChange={(e) => setNumber(e.target.value)} />
            </div>
            <div className="plp-hint">{t('v2.plates.plateHint')}</div>
          </div>
          <Field label={t('v2.plates.category')}>
            <Select
              value={form.category ?? 'visitor'}
              onChange={(v) => setForm({ ...form, category: v })}
              options={CATEGORIES}
              label={(o) => (o in CATEGORY_WORD ? t(CATEGORY_WORD[o as keyof typeof CATEGORY_WORD]) : o)}
            />
          </Field>
          {input('owner', t('v2.plates.owner'), { placeholder: t('v2.plates.ownerPh') })}
          {input('phone', t('v2.plates.phone'), { type: 'tel', ltr: true, placeholder: '01x xxx xxxx' })}
          {input('unit', t('v2.plates.unit'), { placeholder: t('v2.plates.unitPh') })}
          {input('carMake', t('v2.plates.carMake'), { placeholder: t('v2.plates.carMakePh') })}
          {input('carColour', t('v2.plates.colour'))}
          {input('validUntil', t('v2.plates.validUntil'), {
            type: 'date', ltr: true, hint: t('v2.plates.validHint'),
          })}
          {input('notes', t('v2.plates.notes'), { placeholder: t('v2.plates.notesPh') })}

          {note && (
            <div role="status" className="plp-muted">
              {note}
              {prefill.renew && ` ${t('v2.plates.renewHint')}`}
              {form.category === 'blacklist' && prefill.category === 'blacklist' && ` ${t('v2.plates.blacklistHint')}`}
            </div>
          )}
          {problem && <div role="alert" className="plp-problem">{problem}</div>}

          <div className="btnrow">
            <button type="button" className="btn" disabled={busy} onClick={() => void save()}>
              {t(busy ? 'v2.plates.saving' : editing ? 'v2.plates.saveChanges' : 'v2.plates.addToReg')}
            </button>
            <button type="button" className="btn btn--soft" onClick={() => onClose()}>
              {t('v2.plates.cancel')}
            </button>
          </div>

          {editing && !confirming && (
            <button type="button" className="btn btn--danger-outline" onClick={() => setConfirming(true)}>
              {t('v2.plates.removeReg')}
            </button>
          )}
          {editing && confirming && (
            <div className="plp-confirm">
              <span>{t('v2.plates.removeRegQ', { plate: plateLatin(editing.plateDisplay) })}</span>
              <div className="btnrow">
                <button type="button" className="btn btn--danger" disabled={busy} onClick={() => void drop()}>
                  {t('v2.plates.removeReg')}
                </button>
                <button type="button" className="btn btn--soft" onClick={() => setConfirming(false)}>
                  {t('v2.plates.cancel')}
                </button>
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}

export function ImportPanel({ onImported }: {
  onImported: () => void;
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
    <div className="plp-page">
      <div className="plead">{t('v2.plates.importLead')}</div>
      <a href={`${apiBase}/vehicles/template`} className="btn btn--soft">1 · {t('v2.plates.regTemplate')}</a>
      <label className={`btn${busy ? ' plp-busy' : ''}`}>
        2 · {t(busy ? 'v2.plates.uploading' : 'v2.plates.upload')}
        <input
          type="file"
          accept=".csv,.xlsx,.xlsm"
          disabled={busy}
          hidden
          onChange={(e) => {
            const file = e.target.files?.[0];
            if (file) void upload(file);
            e.target.value = '';
          }}
        />
      </label>
      {/* A fact or nothing: a register nobody ever imported into draws no line. */}
      {last && (
        <div className="plp-muted">
          {t('v2.plates.lastImport', { added: n(last.added) })}
          {last.skipped > 0 && ` · ${t('v2.plates.lastImportSkipped', { count: n(last.skipped) })}`}
          {last.rejected > 0 && ` · ${t('v2.plates.lastImportRejected', { count: n(last.rejected) })}`}
          {' · '}{formatEventTime(last.at, language)}
        </div>
      )}
      {/* Every rejected row is named: an office that believes a list is loaded
          finds out at the gate otherwise. */}
      {result && (
        <div className="plp-muted">
          {t('v2.plates.importResult', {
            added: n(result.added), updated: n(result.skippedDuplicates), problems: n(result.problems.length),
          })}
          {result.problems.length > 0 && (
            <ul className="plp-rejected">{result.problems.map((p) => <li key={p}>{p}</li>)}</ul>
          )}
        </div>
      )}
      {problem && <div role="alert" className="plp-problem">{problem}</div>}
    </div>
  );
}
