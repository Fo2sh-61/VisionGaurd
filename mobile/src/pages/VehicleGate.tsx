import '@/styles/plates.css';
import { useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { useAccount } from '@/app/AuthContext';
import { useCapability } from '@/app/CapabilityContext';
import { useLanguage, useT } from '@/app/LanguageContext';
import { usePageTitle } from '@/app/PageChrome';
import { useToday } from '@/app/SiteContext';
import { useToast } from '@/app/ToastContext';
import { useAsync } from '@/app/useAsync';
import { CarProfile } from '@/components/plates/CarProfile';
import { GateCamCover, GateCamTiles } from '@/components/plates/GateCams';
import {
  type Category, type Chip, type Counts, type GateCam, type RegisterRow, type View, type VisitRow,
  NONE_YET, carLine, forDay, haystack, isExit, keyed, kindOf, lastOf, matches, needle,
  visitCounts,
} from '@/components/plates/kit';
import { NeedsAction } from '@/components/plates/NeedsAction';
import { PlateList } from '@/components/plates/PlateList';
import { type RegisterPrefill, ImportPanel, RegisterForm } from '@/components/plates/RegisterPanel';
import { Summary } from '@/components/plates/Summary';
import { DataNotice, LoadError } from '@/components/ui';
import {
  dismissVehicleAlert, getVehicleAlerts, getVehicleCameras, getVehicleGates, getVehiclePasses,
  getVehicleReader, getVehicleRegister, getVehicleSummary, getVehicleTraffic, getVehicleVisits,
  getVehiclesInside,
} from '@/services/api';
import { canonicalPlate, plateLatin } from '@/services/format';
import type * as W from '@/services/wire';
import type { Camera } from '@/types';

/*  Car plates on a phone (spec 030, slice 4): the console's one page
 *  (`web/src/pages/VehicleGate.tsx`) in one column. What is true - the counts,
 *  the chips, the plate halves, what a day's answer is for - comes from
 *  `components/plates/kit.ts`, shared with the console.
 *
 *  Top to bottom: the lead (and, for an administrator, Import and + Add), Needs
 *  action while something waits, the five counts that are also filters with the
 *  day's traffic, the gate cameras, and the list - today's visits or the
 *  register.
 *
 *  Anything picked opens FULL SCREEN by pushing a query param, so the shell's
 *  Back closes it (as Population does with `?place=`):
 *    ?car=<plate>              the car profile
 *    ?reg=<plate>|new          the register form (+ category, renew, alert)
 *    ?import=1                 the import steps
 *    ?cam=<camera id>          one gate camera
 *  Links that already exist keep working: ?tab=register|movements, ?plate,
 *  ?date, ?gate and ?pass (the bell, Home, Ask). */

/** A car passes in seconds; the list is read by somebody at the gate. */
const FAST_MS = 3_000;
const READER_MS = 2_000;
const SLOW_MS = 15_000;
/** The most reads one day is asked for. */
const DAY_LIMIT = 1_000;

const NO_PASSES: W.VehiclePass[] = [];
const NO_VISITS: W.VehicleVisit[] = [];
const NO_ALERTS: W.GateAlert[] = [];
const NO_CAMERAS: Camera[] = [];
const NO_GATES: W.GateTotals[] = [];
const NO_TRAFFIC: W.TrafficHour[] = [];
const NO_VEHICLES: W.RegisteredVehicle[] = [];

export function VehicleGate() {
  const t = useT();
  const { language } = useLanguage();
  const toast = useToast();
  const navigate = useNavigate();
  const capability = useCapability('vehicles');
  // An interface hint only: the server refuses a write from a guard whatever
  // this page draws.
  const isAdmin = useAccount().role === 'admin';
  const today = useToday();

  // Ask, the alert bell and Home land here with the question resolved.
  const [params, setParams] = useSearchParams();
  const askedTab = params.get('tab');
  const askedPlate = params.get('plate');
  // `?tab=movements` was the old phone's list; the one list is Today now.
  const [view, setView] = useState<View>(askedTab === 'register' ? 'register' : 'visits');
  const [q, setQ] = useState(askedPlate ?? '');
  const [pickedDay, setPickedDay] = useState<string | null>(params.get('date'));
  const day = pickedDay ?? today;
  const isToday = day === today;
  const [gate, setGate] = useState(params.get('gate') ?? '');
  const [chip, setChip] = useState<Chip>('all');
  const [category, setCategory] = useState<Category>('all');
  const [camSel, setCamSel] = useState<string | null>(null);

  /** Change the query and push (Back undoes it) or replace. */
  const go = (changes: Record<string, string | null>, replace = false) => {
    const next = new URLSearchParams(params);
    for (const [k, v] of Object.entries(changes)) {
      if (v === null) next.delete(k); else next.set(k, v);
    }
    setParams(next, { replace });
  };

  const carParam = params.get('car');
  const regParam = params.get('reg');
  const importOpen = params.get('import') === '1';
  const camParam = params.get('cam');
  const regAlert = regParam ? params.get('alert') : null;

  /* ---------- what the engine says ---------- */

  const summary = useAsync(() => getVehicleSummary(), [], null, FAST_MS);
  const alerts = useAsync(() => getVehicleAlerts(), [], NO_ALERTS, 4_000);
  const cameras = useAsync(() => getVehicleCameras(language), [language], NO_CAMERAS, SLOW_MS);
  const reader = useAsync(() => getVehicleReader(), [], null as W.GateReaderNow | null, READER_MS);
  const todayPasses = useAsync(
    () => getVehiclePasses({ days: 1, limit: DAY_LIMIT }), [], NO_PASSES, FAST_MS);
  // Each day-bound read carries the day it answered for, so a slow answer
  // for the day picked before can never sit under the day picked now.
  const dayPasses = useAsync(
    () => keyed(day, isToday ? Promise.resolve(NO_PASSES)
      : getVehiclePasses({ day, days: 1, limit: DAY_LIMIT })), [day, isToday], NONE_YET);
  const inside = useAsync(() => getVehiclesInside(), [], NO_VISITS, 5_000);
  const visitsToday = useAsync(() => getVehicleVisits(), [], NO_VISITS, 5_000);
  const visitsPast = useAsync(
    () => keyed(day, isToday ? Promise.resolve(NO_VISITS) : getVehicleVisits(day)),
    [day, isToday], NONE_YET);
  const gates = useAsync(
    () => keyed(day, getVehicleGates(isToday ? '' : day)), [day, isToday], NONE_YET, 10_000);
  const traffic = useAsync(
    () => keyed(day, getVehicleTraffic(isToday ? '' : day)), [day, isToday], NONE_YET, SLOW_MS);
  const dayPassRows = forDay(dayPasses.data, day, NO_PASSES);
  const pastVisits = forDay(visitsPast.data, day, NO_VISITS);
  const gateRows = forDay(gates.data, day, NO_GATES);
  const trafficRows = forDay(traffic.data, day, NO_TRAFFIC);
  // A past day whose visits have not arrived yet is loading, not empty.
  const pastLoading = !isToday && visitsPast.data.day !== day;
  const pastError = isToday ? null : visitsPast.error ?? dayPasses.error;
  const register = useAsync(() => getVehicleRegister(), [], NO_VEHICLES, SLOW_MS);

  function reloadAll() {
    summary.reload(); alerts.reload(); todayPasses.reload(); dayPasses.reload();
    inside.reload(); visitsToday.reload(); visitsPast.reload(); register.reload(); gates.reload();
  }

  /* ---------- joins ---------- */

  const regByPlate = useMemo(
    () => new Map(register.data.map((v) => [v.plate, v])), [register.data]);
  const passes = isToday ? todayPasses.data : dayPassRows;
  const passById = useMemo(() => new Map(passes.map((p) => [p.id, p])), [passes]);
  const gateName = (n: number | null | undefined) => {
    if (n === null || n === undefined) return '';
    return gateRows.find((g) => g.gate === n)?.name
      ?? passes.find((p) => p.gate === n)?.gateName ?? String(n);
  };

  const toRow = (v: W.VehicleVisit, isInside: boolean): VisitRow => {
    const reg = regByPlate.get(v.plate) ?? null;
    const pass = v.entryPassId ? passById.get(v.entryPassId) ?? null : null;
    return {
      key: `${v.entryPassId ?? v.plate}-${v.entered.utc}`,
      plate: v.plate,
      display: v.plateDisplay,
      owner: v.owner ?? reg?.owner ?? null,
      car: carLine(reg, language),
      kind: kindOf(pass, reg),
      inAt: v.entered,
      inGate: gateName(v.entryGate),
      outAt: v.leftAt,
      minutes: v.minutes,
      inferred: v.inferred,
      inside: isInside,
    };
  };

  const allVisits = useMemo(() => {
    const rows = isToday
      ? [...inside.data.map((v) => toRow(v, true)), ...visitsToday.data.map((v) => toRow(v, false))]
      : pastVisits.map((v) => toRow(v, false));
    return rows.sort((a, b) => lastOf(b) - lastOf(a));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isToday, inside.data, visitsToday.data, pastVisits, regByPlate, passById, gateRows, language]);

  const wanted = needle(q);
  const visits = allVisits.filter((v) => {
    if (gate) {
      const n = Number(gate);
      const raw = (isToday ? [...inside.data, ...visitsToday.data] : pastVisits)
        .find((x) => `${x.entryPassId ?? x.plate}-${x.entered.utc}` === v.key);
      if (raw && raw.entryGate !== n && raw.exitGate !== n) return false;
    }
    const reg = regByPlate.get(v.plate);
    return matches(haystack(v.display, v.plate, v.owner, v.car, reg?.phone, reg?.unit), wanted);
  });

  const registerRows: RegisterRow[] = register.data
    .filter((v) => matches(haystack(v.plateDisplay, v.plate, v.owner, v.phone, v.unit,
      carLine(v, language)), wanted))
    .map((v) => {
      const isIn = inside.data.some((x) => x.plate === v.plate);
      const left = visitsToday.data
        .filter((x) => x.plate === v.plate && x.leftAt)
        .sort((a, b) => Date.parse(b.leftAt!.utc) - Date.parse(a.leftAt!.utc))[0];
      return {
        vehicle: v,
        sub: [v.phone, carLine(v, language)].filter(Boolean).join(' · '),
        today: isIn ? { inside: true, leftAt: null }
          : left ? { inside: false, leftAt: left.leftAt } : null,
      };
    });

  const s = summary.data;
  const counts: Counts = visitCounts({
    isToday, summary: s, gates: gateRows, pastLoading,
    dayPassesLoaded: dayPasses.data.day === day, dayPasses: dayPassRows,
  });

  /* ---------- gate cameras ---------- */

  const cams: GateCam[] = cameras.data.map((camera) => {
    const rc = reader.data?.cameras.find((c) => c.cameraId === camera.id) ?? null;
    const gateNo = rc?.gate ?? null;
    const exit = rc ? isExit(rc.direction) : null;
    let reading: GateCam['reading'] = null;
    let pass: W.VehiclePass | null = null;
    let now = false;
    if (rc?.readingDisplay) {
      reading = { display: rc.readingDisplay, plate: rc.readingPlate ?? canonicalPlate(rc.readingDisplay) };
      pass = rc.readingPassId ? todayPasses.data.find((p) => p.id === rc.readingPassId) ?? null : null;
      now = true;
    } else if (gateNo !== null) {
      // Nothing in front of it: the last car it read today, said as such.
      pass = todayPasses.data.find((p) => p.gate === gateNo && isExit(p.direction) === exit) ?? null;
      if (pass) reading = { display: pass.plateDisplay, plate: pass.plate };
    }
    return {
      camera, exit, gate: gateNo, gateName: gateNo === null ? null : gateName(gateNo),
      reading, now, pass,
      kind: reading ? kindOf(pass, regByPlate.get(reading.plate)) : null,
    };
  });
  const up = cams.filter((c) => !c.camera.offline).length;

  /* ---------- opening things (each push is one Back) ---------- */

  const openProfile = (plate: string) => go({ car: plate });
  const openCam = (id: string, replace = false) => go({ cam: id }, replace);

  function selectCam(cam: GateCam) {
    setCamSel(cam.camera.id);
    if (!cam.camera.offline && cam.reading) openProfile(cam.reading.plate);
  }

  // The outline only shows while the profile is about that camera's car. A
  // camera with no car (or no picture) has nothing to disagree with, so it
  // keeps its outline.
  const selCam = cams.find((c) => c.camera.id === camSel);
  const tileSelected = selCam && (selCam.camera.offline || !selCam.reading
    || selCam.reading.plate === carParam)
    ? selCam.camera.id : null;

  /* ---------- links that name a car (Ask, the bell, Home) ---------- */

  // `?plate=X&tab=register` opened X's profile in the console; here the
  // profile is a pushed screen, so Back lands on the list.
  const askedDone = useRef(false);
  useEffect(() => {
    if (askedDone.current) return;
    askedDone.current = true;
    if (askedPlate && askedTab === 'register' && !carParam) openProfile(canonicalPlate(askedPlate));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const linkedPass = params.get('pass');
  const linkedDone = useRef(false);
  useEffect(() => {
    if (!linkedPass || linkedDone.current || todayPasses.loading) return;
    linkedDone.current = true;
    const found = todayPasses.data.find((p) => p.id === linkedPass);
    if (found) {
      openProfile(found.plate);
      return;
    }
    void getVehiclePasses({ days: 31, limit: DAY_LIMIT }).then((older) => {
      const p = older.find((x) => x.id === linkedPass);
      if (p) openProfile(p.plate);
    }).catch(() => { /* the alerts strip says what is still waiting */ });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [linkedPass, todayPasses.loading, todayPasses.data]);

  /* ---------- the register form ---------- */

  // A steady object: the form reloads when this changes, not on every render.
  const prefill = useMemo<RegisterPrefill | null>(() => {
    if (regParam === null) return null;
    return {
      plate: regParam === 'new' ? '' : regParam,
      category: params.get('category') ?? undefined,
      passId: params.get('alert') ?? undefined,
      renew: params.get('renew') === '1' || undefined,
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [params.toString()]);

  const savedRef = useRef(false);
  const lastAlert = useRef<string | null>(null);
  useEffect(() => {
    // Leaving the form without saving leaves the alert where it was, and says so.
    if (lastAlert.current && !regAlert && !savedRef.current) toast.show(t('v2.plates.alertKept'));
    if (!regAlert) savedRef.current = false;
    lastAlert.current = regAlert;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [regAlert]);

  async function saved(plate: string, passId: string | undefined) {
    savedRef.current = true;
    toast.show(t('v2.plates.regSaved'));
    if (passId) {
      try {
        await dismissVehicleAlert(passId, true);
      } catch {
        // Already cleared elsewhere: the strip shows what is still waiting.
      }
    }
    reloadAll();
    // Replace, so Back from the profile goes to the list, not to the form.
    go({ car: plate, reg: null, category: null, renew: null, alert: null }, true);
  }

  const openForm = (p: RegisterPrefill) => go({
    reg: p.plate || 'new',
    category: p.category ?? null,
    renew: p.renew ? '1' : null,
    alert: p.passId ?? null,
  });

  /* ---------- which screen is up ---------- */

  const openIndex = camParam ? cams.findIndex((c) => c.camera.id === camParam) : -1;
  const camWaiting = camParam !== null && openIndex < 0 && cameras.loading;
  const shown: 'cam' | 'form' | 'import' | 'car' | 'list' =
    camParam !== null && (openIndex >= 0 || camWaiting) ? 'cam'
      : regParam !== null ? 'form'
        : importOpen ? 'import'
          : carParam ? 'car' : 'list';

  const displayOf = (plate: string) => allVisits.find((x) => x.plate === plate)?.display
    ?? regByPlate.get(plate)?.plateDisplay
    ?? todayPasses.data.find((p) => p.plate === plate)?.plateDisplay ?? plate;

  const title = shown === 'cam' ? cams[openIndex]?.camera.name
    : shown === 'form' ? t(prefill?.plate && regByPlate.has(canonicalPlate(prefill.plate))
      ? 'v2.plates.editingV' : 'v2.plates.addVehicle')
      : shown === 'import' ? t('v2.plates.importT')
        : shown === 'car' ? plateLatin(displayOf(carParam!)) : undefined;
  usePageTitle(title);

  // Every newly opened screen starts at the top.
  useEffect(() => {
    document.querySelector('.app__content')?.scrollTo(0, 0);
  }, [shown, carParam, regParam, camParam]);

  const listError = shown === 'list'
    ? (view === 'visits' ? (isToday ? inside.error ?? visitsToday.error : pastError) : register.error)
    : null;

  if (shown === 'cam') {
    if (openIndex < 0) return <div className="plp-muted">{t('v2.home.loading')}</div>;
    const step = (d: number) => {
      const next = cams[(openIndex + d + cams.length) % cams.length];
      setCamSel(next.camera.id);
      openCam(next.camera.id, true);
    };
    return (
      <GateCamCover
        cams={cams}
        index={openIndex}
        onStep={step}
        onPick={(c) => { setCamSel(c.camera.id); openCam(c.camera.id, true); }}
      />
    );
  }

  if (shown === 'form' && prefill) {
    return (
      <RegisterForm
        prefill={prefill}
        onSaved={(plate, passId) => void saved(plate, passId)}
        onClose={(removed) => {
          if (removed) reloadAll();
          // Opened from a profile: it sits one step further back, and the
          // list is where a removed car goes (as in the console).
          navigate(removed && carParam ? -2 : -1);
        }}
      />
    );
  }

  if (shown === 'import') {
    return <ImportPanel onImported={() => register.reload()} />;
  }

  if (shown === 'car' && carParam) {
    const insideVisit = inside.data.find((v) => v.plate === carParam) ?? null;
    const doneVisit = visitsToday.data
      .filter((v) => v.plate === carParam)
      .sort((a, b) => Date.parse((b.leftAt ?? b.entered).utc) - Date.parse((a.leftAt ?? a.entered).utc))[0] ?? null;
    return (
      <CarProfile
        key={carParam}
        plate={carParam}
        display={displayOf(carParam)}
        todayPasses={todayPasses.data}
        vehicle={regByPlate.get(carParam) ?? null}
        registerFailed={register.error !== null}
        insideVisit={insideVisit}
        doneVisit={doneVisit}
        votesNeeded={reader.data?.votesNeeded ?? 0}
        cams={cams}
        isAdmin={isAdmin}
        onEnlarge={(id) => { setCamSel(id); openCam(id); }}
        onRegister={openForm}
        onChanged={reloadAll}
        onPlateChanged={(plate) => go({ car: plate }, true)}
        onClose={() => navigate(-1)}
      />
    );
  }

  return (
    <div className="plp">
      <div className="plp-head">
        <p className="plead">{t('v2.plates.leadShort')}</p>
        {isAdmin && (
          <div className="plp-head__acts">
            <button type="button" className="btn btn--soft" onClick={() => go({ import: '1' })}>
              {t('v2.plates.importBtn')}
            </button>
            <button type="button" className="btn" onClick={() => openForm({ plate: '' })}>
              + {t('v2.plates.addVehicle')}
            </button>
          </div>
        )}
      </div>

      {/* Why plates are not being read, in the engine's own words. */}
      <DataNotice capability={capability} />
      <LoadError error={summary.error} />
      <LoadError error={alerts.error} onRetry={alerts.reload} />

      <NeedsAction
        alerts={alerts.data}
        isAdmin={isAdmin}
        onOpen={(a) => openProfile(a.plate)}
        onRegister={(a) => openForm({ plate: a.plate, passId: a.passId, renew: a.kind === 'expired' })}
        onChanged={alerts.reload}
      />

      <Summary
        counts={counts}
        gates={gateRows}
        traffic={trafficRows}
        chip={view === 'visits' ? chip : null}
        onChip={(k) => {
          setView('visits');
          setChip((now) => (now === k ? 'all' : k));
        }}
      />
      {isToday && s?.reason && capability?.reason !== s.reason && (
        <div className="plp-note" role="status">{s.reason}</div>
      )}
      {isToday && s?.camerasNote && (
        <div className="plp-note" role="status">{s.camerasNote}</div>
      )}

      <section className="plp-camsec">
        <div className="plp-camhead">
          <span className="plp-camline">
            <i aria-hidden="true" />
            {cams.length > 0
              ? t('v2.plates.camsReading', { a: up, b: cams.length })
              : t('v2.plates.camsNone')}
          </span>
          {cams.length > 0 && (
            <button type="button" className="btn btn--soft btn--sm"
              onClick={() => navigate('/cameras/wall?filter=vehicles')}>
              {t('v2.cameras.wallBtn')}
            </button>
          )}
        </div>
        <LoadError error={cameras.error} />
        {cams.length > 0 && (
          <GateCamTiles
            cams={cams}
            selected={tileSelected}
            onSelect={selectCam}
            onEnlarge={(cam) => { setCamSel(cam.camera.id); openCam(cam.camera.id); }}
          />
        )}
      </section>

      <LoadError error={gates.error ?? traffic.error} onRetry={() => { gates.reload(); traffic.reload(); }} />
      <LoadError error={listError} onRetry={reloadAll} />
      <PlateList
        view={view}
        onView={setView}
        q={q}
        onQ={setQ}
        day={day}
        today={today}
        onDay={(d) => setPickedDay(d === today ? null : d)}
        gate={gate}
        onGate={setGate}
        gates={gateRows}
        chip={chip}
        onChip={setChip}
        category={category}
        onCategory={setCategory}
        visits={visits}
        visitsTotal={allVisits.length}
        register={registerRows}
        registerTotal={register.data.length}
        onPick={openProfile}
        isAdmin={isAdmin}
        loading={view === 'visits'
          ? (isToday ? inside.loading || visitsToday.loading : pastLoading) : register.loading}
        error={listError}
      />
      <div className="plp-never">{t('v2.plates.neverBlocked')}</div>
    </div>
  );
}
