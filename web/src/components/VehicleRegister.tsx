/** The Registered vehicles tab: import, search, add, edit, remove.
 *
 *  Split out of `VehicleGate.tsx` because one page holding three tabs' worth
 *  of state is how a form's `busy` flag ends up disabling a button on a
 *  different tab.
 *
 *  Two things here are load-bearing rather than cosmetic:
 *
 *  - **An empty register says it is empty and how to fill it.** The design
 *    this was built from shows "2,140 on record"; that figure is invented and
 *    a first-run console must not imply a list exists.
 *  - **Removing a car states what will happen before it happens.** The car
 *    keeps passing and is still photographed — it is the *register entry*
 *    that goes, and its past passes stay. Somebody clicking Remove is
 *    entitled to know that before they click, not after.
 */

import { useEffect, useRef, useState } from 'react';
import { useLanguage, useT } from '@/app/LanguageContext';
import { useToast } from '@/app/ToastContext';
import { useAsync } from '@/app/useAsync';
import { Plate } from '@/components/Plate';
import { carLine } from '@/components/VehiclePasses';
import { LoadError } from '@/components/ui';
import {
  addVehicle, editVehicle, getVehicleLastImport, getVehicleRegister,
  importVehicles, removeVehicle,
} from '@/services/api';
import { apiBase } from '@/services/http';
import {
  canonicalPlate, foldDigits, formatCount, formatEventTime, formatShortDate, plateLatin,
} from '@/services/format';
import type * as W from '@/services/wire';

const NO_VEHICLES: W.RegisteredVehicle[] = [];

const CATEGORIES = ['all', 'staff', 'visitor', 'vip', 'blacklist'] as const;
type Category = (typeof CATEGORIES)[number];

const CHIP_LABEL = {
  all: 'v2.plates.cAll', staff: 'v2.plates.cStaff', visitor: 'v2.plates.cVisitor',
  vip: 'v2.plates.cVip', blacklist: 'v2.plates.cBlack',
} as const;

const CATEGORY_LABEL = {
  staff: 'v2.plates.catStaff', visitor: 'v2.plates.catVisitor',
  vip: 'v2.plates.catVip', blacklist: 'v2.plates.catBlack',
} as const;

const CATEGORY_CHIP: Record<string, string> = {
  staff: 'ok', vip: 'am', blacklist: 'rd', visitor: 'mute',
};

const EMPTY_FORM: W.VehicleRegistration = {
  plate: '', category: 'visitor', owner: '', phone: '', unit: '',
  carMake: '', carColour: '', validUntil: '', notes: '',
};

/** Somebody acting on a car elsewhere on the page: an alert's Add or Renew, or
 *  a read's Add to blacklist. The form opens with the plate filled in.
 *
 *  `passId` is the alert to clear **after the form has saved**, never before.
 *  `renew` focuses the expiry date. `category` pre-selects a category. */
export interface RegisterPrefill {
  plate: string;
  category?: string;
  passId?: string;
  renew?: boolean;
}

/** A plate shown as "ب ج د ١٢٣٤" back into its two halves for the two inputs.
 *  The number comes out in Western digits, which is what the engine keeps. */
function splitPlate(text: string): { letters: string; number: string } {
  const number = foldDigits(text).replace(/[^0-9]/g, '');
  const letters = text.replace(/[0-9٠-٩۰-۹]/g, '').replace(/\s+/g, ' ').trim();
  return { letters, number };
}

export function VehicleRegisterTab({ isAdmin, prefill, onPrefillUsed, onSaved }: {
  isAdmin: boolean;
  prefill: RegisterPrefill | null;
  /** Called once the prefill has been read, so it is not read again. */
  onPrefillUsed: () => void;
  /** The register saved. `passId` is the alert that sent the guard here. */
  onSaved: (passId: string | undefined) => void;
}) {
  const { language } = useLanguage();
  const t = useT();
  const toast = useToast();
  const [query, setQuery] = useState('');
  const [category, setCategory] = useState<Category>('all');
  const [form, setForm] = useState<W.VehicleRegistration | null>(null);
  const [editing, setEditing] = useState<string | null>(null);
  const [confirming, setConfirming] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  // The plate is two inputs, joined with a space on save: letters and number
  // are separate halves of a plate and one box invites the wrong order.
  const [letters, setLetters] = useState('');
  const [number, setNumber] = useState('');
  // The alert waiting on this form, and what to say about how it opened.
  const [alertPass, setAlertPass] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);
  const [focusDate, setFocusDate] = useState(false);
  const [imported, setImported] = useState<W.VehicleImportResult | null>(null);
  // The last import that actually ran, from the database. The design
  // draws "Last import: 2,140 rows · 6 skipped · 12 Aug" — that line is
  // either a fact or it is absent, and on a fresh register it is absent.
  const { data: lastImport, reload: reloadLastImport } =
    useAsync(() => getVehicleLastImport(), [], null);

  const {
    data: vehicles, error, loading, reload: reloadShown,
  } = useAsync(() => getVehicleRegister(query, category), [query, category],
    NO_VEHICLES);
  // Every vehicle, for "N of M" under a search. Only read when the list is
  // narrowed: unnarrowed, the two are the same list.
  const narrowed = Boolean(query.trim()) || category !== 'all';
  const { data: everyone, reload: reloadEveryone } = useAsync(
    () => (narrowed ? getVehicleRegister() : Promise.resolve(NO_VEHICLES)),
    [narrowed], NO_VEHICLES);
  const reload = () => { reloadShown(); reloadEveryone(); };

  const alive = useRef(true);
  useEffect(() => {
    alive.current = true;
    return () => { alive.current = false; };
  }, []);

  function openForm(vehicle: W.RegisteredVehicle | null, plate: string) {
    const halves = splitPlate(vehicle ? vehicle.plateDisplay : plate);
    setLetters(halves.letters);
    setNumber(halves.number);
    setEditing(vehicle?.id ?? null);
    setProblem(null);
    setForm(vehicle ? {
      plate: vehicle.plateDisplay,
      category: vehicle.category,
      owner: vehicle.owner ?? '',
      phone: vehicle.phone ?? '',
      unit: vehicle.unit ?? '',
      carMake: vehicle.carMake ?? '',
      carColour: vehicle.carColour ?? '',
      validUntil: vehicle.validUntil ?? '',
      notes: vehicle.notes ?? '',
    } : { ...EMPTY_FORM, plate });
  }

  /** The plate on the register, looked up by its exact canonical form. */
  async function findOnRegister(plate: string): Promise<W.RegisteredVehicle | null> {
    const wanted = canonicalPlate(plate);
    const found = await getVehicleRegister(wanted);
    return found.find((v) => canonicalPlate(v.plate) === wanted) ?? null;
  }

  // A car carried over from the Live tab. Read once and handed back, so
  // switching tabs again does not reopen the form. A plate already on the
  // register opens its EDIT form: adding it again would only be refused.
  useEffect(() => {
    if (!prefill) return;
    const next = prefill;
    onPrefillUsed();
    setAlertPass(next.passId ?? null);
    setFocusDate(Boolean(next.renew));
    setNote(null);
    void (async () => {
      let existing: W.RegisteredVehicle | null = null;
      let lookupFailed = false;
      try {
        existing = await findOnRegister(next.plate);
      } catch {
        lookupFailed = true;
      }
      if (!alive.current) return;
      openForm(existing, next.plate);
      if (next.category) {
        setForm((now) => (now ? { ...now, category: next.category } : now));
      }
      setNote(lookupFailed ? t('v2.plates.prefillLookupFailed')
        : existing ? t('v2.plates.prefillExists')
          : t('v2.plates.prefillNew'));
    })();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [prefill]);

  function close() {
    // Closing without saving leaves the alert where it was, and says so.
    if (alertPass) setNote(t('v2.plates.alertKept'));
    else setNote(null);
    setAlertPass(null);
    setForm(null);
    setEditing(null);
    setProblem(null);
    setFocusDate(false);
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
      if (editing) await editVehicle(editing, body);
      else await addVehicle(body);
      const waiting = alertPass ?? undefined;
      setForm(null);
      setEditing(null);
      setAlertPass(null);
      setNote(null);
      setFocusDate(false);
      onSaved(waiting);
      // Re-read rather than patching in place: the canonical plate and the
      // expiry come from the engine, and inventing them here is how a page
      // shows a save that did not happen the way it thinks it did.
      reload();
    } catch (err) {
      setProblem(err instanceof Error ? err.message : t('v2.plates.notSaved'));
    } finally {
      setBusy(false);
    }
  }

  async function drop(id: string) {
    setBusy(true);
    setProblem(null);
    try {
      await removeVehicle(id);
      toast.show(t('v2.plates.regRemoved'));
      setConfirming(null);
      reload();
    } catch (err) {
      setProblem(err instanceof Error ? err.message : t('v2.plates.notRemoved'));
    } finally {
      setBusy(false);
    }
  }

  async function upload(file: File) {
    setBusy(true);
    setProblem(null);
    setImported(null);
    try {
      setImported(await importVehicles(file));
      reloadLastImport();
      reload();
    } catch (err) {
      setProblem(err instanceof Error ? err.message : t('v2.plates.fileNotLoaded'));
    } finally {
      setBusy(false);
    }
  }

  const field = (key: keyof W.VehicleRegistration, label: string, placeholder = '',
                 hint = '', opts: { type?: string; ltr?: boolean; autoFocus?: boolean } = {}) => (
    <label className="v2-pl__field">
      {label}
      <input
        className="v2-pl__input"
        type={opts.type}
        dir={opts.ltr ? 'ltr' : undefined}
        value={(form?.[key] as string) ?? ''}
        placeholder={placeholder}
        autoFocus={opts.autoFocus}
        onChange={(e) => setForm({ ...form!, [key]: e.target.value })}
      />
      {hint && <span className="v2-pl__hint">{hint}</span>}
    </label>
  );

  const total = narrowed ? everyone.length : vehicles.length;

  return (
    <>
      <div className="v2-pl__card v2-pl__import">
        <div className="v2-pl__import-text">
          <div className="v2-pl__h">{t('v2.plates.importT')}</div>
          <div className="v2-pl__import-lead">{t('v2.plates.importLead')}</div>
          {/* A fact or nothing. "0 rows imported" reads as a failed import
              rather than as an import that never happened, so a register
              nobody has ever imported into shows no line at all. */}
          {lastImport && (
            <div className="v2-pl__import-last">
              {t('v2.plates.lastImport', {
                added: formatCount(lastImport.added, language),
              })}
              {lastImport.skipped > 0
                && ` · ${t('v2.plates.lastImportSkipped', {
                  count: formatCount(lastImport.skipped, language),
                })}`}
              {lastImport.rejected > 0
                && ` · ${t('v2.plates.lastImportRejected', {
                  count: formatCount(lastImport.rejected, language),
                })}`}
              {' · '}{formatEventTime(lastImport.at, language)}
            </div>
          )}
        </div>
        {isAdmin ? (
          <div className="v2-pl__import-btns">
            <a href={`${apiBase}/vehicles/template`} className="v2-pl__btn">
              {t('v2.plates.regTemplate')}
            </a>
            <label className={`v2-pl__btn v2-pl__btn--fill${busy ? ' v2-pl__btn--busy' : ''}`}>
              {t(busy ? 'v2.plates.uploading' : 'v2.plates.upload')}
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
        ) : (
          <span className="v2-pl__readonly">{t('v2.plates.regReadOnly')}</span>
        )}

        {/* Never a bare count. Every rejected row is named, because an
            office that believes a list is loaded finds out at the gate. */}
        {imported && (
          <div style={{ flexBasis: '100%', fontSize: 13, lineHeight: 1.5 }}>
            <div style={{ color: 'var(--tx2)' }}>
              {t('v2.plates.importResult', {
                added: formatCount(imported.added, language),
                updated: formatCount(imported.skippedDuplicates, language),
                problems: formatCount(imported.problems.length, language),
              })}
            </div>
            {imported.problems.length > 0 && (
              <ul className="v2-pl__rejected">
                {imported.problems.map((p) => <li key={p}>{p}</li>)}
              </ul>
            )}
          </div>
        )}
      </div>

      <div className="v2-pl__toolbar">
        <label className="v2-pl__search">
          <svg aria-hidden="true" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="var(--tx3)" strokeWidth="2">
            <circle cx="11" cy="11" r="7" />
            <path d="m20 20-3.5-3.5" />
          </svg>
          <input
            value={query}
            placeholder={t('v2.plates.regSearch')}
            aria-label={t('v2.plates.regSearch')}
            onChange={(e) => setQuery(e.target.value)}
          />
        </label>
        {CATEGORIES.map((chip) => (
          <button
            key={chip}
            type="button"
            className={`v2-pl__cat${category === chip ? ' v2-pl__cat--on' : ''}`}
            aria-pressed={category === chip}
            onClick={() => setCategory(chip)}
          >
            {t(CHIP_LABEL[chip])}
          </button>
        ))}
        {isAdmin && (
          <button
            type="button"
            className="v2-pl__btn v2-pl__btn--fill"
            onClick={() => { setNote(null); setAlertPass(null); openForm(null, ''); }}
          >
            + {t('v2.plates.addVehicle')}
          </button>
        )}
      </div>

      {note && !form && (
        <div role="status" className="v2-pl__notice">{note}</div>
      )}
      {problem && !form && <div role="alert" className="v2-pl__problem">{problem}</div>}

      {/* One form for add and edit. A second form for editing is a second
          thing to keep in step, and they drift. */}
      {form && (
        <div className="v2-pl__card v2-pl__card--form">
          <div>
            <div style={{ fontWeight: 700, fontSize: 16 }}>
              {t(editing ? 'v2.plates.editingV' : 'v2.plates.addVehicle')}
            </div>
            <div style={{ fontSize: 12.5, color: 'var(--tx2)' }}>
              {t(editing ? 'v2.plates.editLead' : 'v2.plates.addLead')}
            </div>
          </div>

          <div className="v2-pl__formgrid">
            <div className="v2-pl__field">
              {t('v2.plates.plateL')}
              <div className="v2-pl__halves">
                <input
                  className="v2-pl__input"
                  value={letters}
                  dir="rtl"
                  aria-label={t('v2.plates.letters')}
                  placeholder="ب ج د"
                  onChange={(e) => setLetters(e.target.value)}
                />
                <input
                  className="v2-pl__input"
                  value={number}
                  dir="rtl"
                  inputMode="numeric"
                  aria-label={t('v2.plates.digits')}
                  placeholder="١٢٣٤"
                  onChange={(e) => setNumber(e.target.value)}
                />
              </div>
              <span className="v2-pl__hint">{t('v2.plates.plateHint')}</span>
            </div>
            {field('owner', t('v2.plates.ownerL'), t('v2.plates.ownerPh'))}
            {field('phone', t('v2.plates.phone'), '01x xxx xxxx', '', { ltr: true })}
            {field('unit', t('v2.plates.unit'), t('v2.plates.unitPh'))}
            <label className="v2-pl__field">
              {t('v2.plates.category')}
              {/* The option values are the engine's own categories. They once
                  were the English labels, mapped back by comparing strings —
                  which meant an Arabic label could never have matched. */}
              <select
                className="v2-pl__input"
                value={form.category ?? 'visitor'}
                onChange={(e) => setForm({ ...form, category: e.target.value })}
              >
                {(['staff', 'visitor', 'vip', 'blacklist'] as const).map((c) => (
                  <option key={c} value={c}>{t(CATEGORY_LABEL[c])}</option>
                ))}
              </select>
            </label>
            {field('validUntil', t('v2.plates.validUntil'), '', t('v2.plates.validHint'),
              { type: 'date', autoFocus: focusDate })}
            {field('carMake', t('v2.plates.carMake'), t('v2.plates.carMakePh'))}
            {field('carColour', t('v2.plates.colour'))}
          </div>

          {note && (
            <div role="status" style={{ fontSize: 13, color: 'var(--tx2)' }}>
              {note}
              {focusDate && ` ${t('v2.plates.renewHint')}`}
              {form.category === 'blacklist' && ` ${t('v2.plates.blacklistHint')}`}
            </div>
          )}

          {field('notes', t('v2.plates.notes'), t('v2.plates.notesPh'))}

          {problem && <div role="alert" className="v2-pl__problem">{problem}</div>}

          <div className="v2-pl__formfoot">
            <button
              type="button"
              className={`v2-pl__btn v2-pl__btn--fill v2-pl__save${busy ? ' v2-pl__btn--busy' : ''}`}
              disabled={busy}
              onClick={() => void save()}
            >
              {t(editing ? 'v2.plates.saveChanges' : 'v2.plates.addToReg')}
            </button>
            <button type="button" className="v2-pl__linkbtn v2-pl__linkbtn--grey" onClick={close}>
              {t('v2.plates.cancel')}
            </button>
          </div>
        </div>
      )}

      <LoadError error={error} onRetry={reload} />

      <div className="v2-pl__card v2-pl__card--clip">
        <div className="v2-pl__cols v2-pl__cols--reg">
          <span>{t('v2.plates.colPlate')}</span>
          <span>{t('v2.plates.colRegOwner')}</span>
          <span>{t('v2.plates.unit')}</span>
          <span>{t('v2.plates.category')}</span>
          <span>{t('v2.plates.validUntil')}</span>
          <span />
        </div>

        {vehicles.map((vehicle) => {
          const sub = [
            vehicle.phone, carLine(vehicle, language),
          ].filter(Boolean).join(' · ');
          const chip = CATEGORY_CHIP[vehicle.category] ?? 'mute';
          const categoryWords = vehicle.category in CATEGORY_LABEL
            ? t(CATEGORY_LABEL[vehicle.category as keyof typeof CATEGORY_LABEL])
            : vehicle.category;
          return (
            <div key={vehicle.id} style={{ borderBottom: '1px solid var(--line)' }}>
              <div className="v2-pl__row v2-pl__row--reg" style={{ borderBottom: 'none' }}>
                <Plate display={vehicle.plateDisplay} compact latin />
                <span className="v2-pl__two">
                  <span>{vehicle.owner ?? t('v2.plates.noOwnerR')}</span>
                  <small>{sub}</small>
                </span>
                <span className="v2-pl__small">{vehicle.unit ?? '—'}</span>
                <span>
                  <span className={`v2-pl__chip v2-pl__chip--${chip}`}>{categoryWords}</span>
                </span>
                <span className={`v2-pl__valid${vehicle.expired ? ' v2-pl__valid--expired' : ''}`}>
                  {vehicle.validUntil
                    ? t(vehicle.expired ? 'v2.plates.expiredOn' : 'v2.plates.validTo', {
                      date: formatShortDate(vehicle.validUntil, language),
                    })
                    : t('v2.plates.noExpiry')}
                </span>
                <span className="v2-pl__ra">
                  {isAdmin && (
                    <>
                      <button
                        type="button"
                        className="v2-pl__linkbtn"
                        onClick={() => {
                          setNote(null);
                          setAlertPass(null);
                          setFocusDate(false);
                          openForm(vehicle, vehicle.plateDisplay);
                        }}
                      >
                        {t('v2.plates.edit')}
                      </button>
                      <button
                        type="button"
                        className="v2-pl__linkbtn v2-pl__linkbtn--grey"
                        onClick={() => setConfirming(vehicle.id)}
                      >
                        {t('v2.plates.remove')}
                      </button>
                    </>
                  )}
                </span>
              </div>

              {/* States what will actually happen, in full, before it happens.
                  "Are you sure?" tells somebody nothing they did not know. */}
              {confirming === vehicle.id && (
                <div className="v2-pl__askrow">
                  <span>
                    {t('v2.plates.removeRegQ', { plate: plateLatin(vehicle.plateDisplay) })}
                  </span>
                  <button
                    type="button"
                    className="v2-pl__rdbtn"
                    disabled={busy}
                    onClick={() => void drop(vehicle.id)}
                  >
                    {t('v2.plates.removeReg')}
                  </button>
                  <button
                    type="button"
                    className="v2-pl__linkbtn v2-pl__linkbtn--grey"
                    onClick={() => setConfirming(null)}
                  >
                    {t('v2.plates.cancel')}
                  </button>
                </div>
              )}
            </div>
          );
        })}

        {!error && !loading && vehicles.length === 0 && (
          <div className="v2-pl__empty v2-pl__empty--pad">
            {narrowed ? t('v2.plates.regNoMatch') : t('v2.plates.regEmpty')}
          </div>
        )}

        {!error && !loading && (
          <div className="v2-pl__foot">
            {narrowed
              ? t('v2.plates.regFoot', {
                n: formatCount(vehicles.length, language),
                m: formatCount(total, language),
              })
              : t('v2.plates.regFootAll', { n: formatCount(vehicles.length, language) })}
          </div>
        )}
      </div>
    </>
  );
}
