/** Car plates, console v2 — one page: one list, one search, one car profile.
 *
 *  It replaces v1's Live / Movements / Registered vehicles tabs and keeps every
 *  function they had. Top to bottom: the header (Import list, + Add a vehicle),
 *  Needs action (only while something waits), the five counts that are also
 *  filters with the day's traffic, the gate cameras, and the list — today's
 *  visits or the register. Anything picked opens the car profile beside the
 *  page; the same side panel holds the register form and the import.
 *
 *  Every figure is the engine's. The page joins reads it already has — the
 *  day's passes, the visits, the register and the gate reader — so a row, a
 *  camera tile and the profile always describe a car the same way. */

import { useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { useAccount } from '@/app/AuthContext';
import { useCapability } from '@/app/CapabilityContext';
import { useLanguage, useT } from '@/app/LanguageContext';
import { useToday } from '@/app/SiteContext';
import { useToast } from '@/app/ToastContext';
import { useAsync } from '@/app/useAsync';
import { carLine } from '@/components/VehiclePasses';
import { CarProfile } from '@/components/plates/CarProfile';
import { FULL_ICON, type GateCam, GateCamCover, GateCamTiles } from '@/components/plates/GateCams';
import { haystack, isExit, kindOf, matches, needle } from '@/components/plates/kit';
import { NeedsAction } from '@/components/plates/NeedsAction';
import {
  type Category, PlateList, type RegisterRow, type View, type VisitRow,
} from '@/components/plates/PlateList';
import { ImportPanel, type RegisterPrefill, RegisterForm } from '@/components/plates/RegisterPanel';
import { type Chip, type Counts, Summary } from '@/components/plates/Summary';
import { DataNotice, LoadError } from '@/components/ui';
import { PageHead } from '@/components/v2/PageHead';
import {
  dismissVehicleAlert, getVehicleAlerts, getVehicleCameras, getVehicleGates, getVehiclePasses,
  getVehicleReader, getVehicleRegister, getVehicleSummary, getVehicleTraffic, getVehicleVisits,
  getVehiclesInside,
} from '@/services/api';
import { canonicalPlate } from '@/services/format';
import type * as W from '@/services/wire';
import type { Camera } from '@/types';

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

type Panel =
  | { kind: 'profile'; plate: string; display: string }
  | { kind: 'form'; prefill: RegisterPrefill }
  | { kind: 'import' };

/** Enter enlarges the selected camera only when nothing else would take it:
 *  focus on the page itself or on a camera tile, never on another button. */
const onTile = (target: EventTarget | null) => {
  const el = target as HTMLElement | null;
  return !el || el === document.body || el.classList.contains('pl1__cam');
};

const typing = (target: EventTarget | null) => {
  const tag = (target as HTMLElement | null)?.tagName ?? '';
  return tag === 'INPUT' || tag === 'SELECT' || tag === 'TEXTAREA';
};

/** A read and the day it answered for. */
interface ForDay<T> { day: string | null; rows: T }
const NONE_YET: ForDay<never[]> = { day: null, rows: [] };
const keyed = async <T,>(day: string, load: Promise<T>): Promise<ForDay<T>> =>
  ({ day, rows: await load });
/** The rows when they answer the day on screen; otherwise none yet. */
const forDay = <T,>(read: ForDay<T | never[]>, day: string, none: T): T =>
  (read.day === day ? read.rows as T : none);

/** The newest instant of a visit: its exit when it has one. */
const lastOf = (v: VisitRow) => Date.parse((v.outAt ?? v.inAt).utc);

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
  const [params] = useSearchParams();
  const askedTab = params.get('tab');
  const askedPlate = params.get('plate');
  const [view, setView] = useState<View>(askedTab === 'register' ? 'register' : 'visits');
  const [q, setQ] = useState(askedPlate ?? '');
  const [pickedDay, setPickedDay] = useState<string | null>(params.get('date'));
  const day = pickedDay ?? today;
  const isToday = day === today;
  const [gate, setGate] = useState(params.get('gate') ?? '');
  const [chip, setChip] = useState<Chip>('all');
  const [category, setCategory] = useState<Category>('all');
  const [panel, setPanel] = useState<Panel | null>(
    askedPlate && askedTab === 'register'
      ? { kind: 'profile', plate: canonicalPlate(askedPlate), display: askedPlate } : null);
  const [camSel, setCamSel] = useState<string | null>(null);
  const [camOpen, setCamOpen] = useState<string | null>(null);
  // The enlarged camera's own full-screen overlay is up: it has the keys.
  const [camFull, setCamFull] = useState(false);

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
  const counts: Counts = isToday
    ? {
      entered: s?.entered ?? null, left: s?.left ?? null, inside: s?.inside ?? null,
      unknown: s?.unknown ?? null, blacklist: s?.blacklist ?? null,
      pairing: s?.pairingAvailable ?? false,
    }
    : {
      // A past day: the gates' own totals, and the day's entries by status.
      // "Inside" is only ever now, so a past day has none to show.
      entered: pastLoading ? null : gateRows.reduce((a, g) => a + g.entered, 0),
      left: pastLoading || gateRows.some((g) => g.left === null) ? null
        : gateRows.reduce((a, g) => a + (g.left ?? 0), 0),
      inside: null,
      unknown: dayPasses.data.day !== day ? null
        : dayPassRows.filter((p) => !isExit(p.direction) && p.status === 'unknown').length,
      blacklist: dayPasses.data.day !== day ? null
        : dayPassRows.filter((p) => !isExit(p.direction) && p.status === 'blacklist').length,
      pairing: gateRows.some((g) => g.pairingAvailable),
    };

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

  function openProfile(plate: string, display: string) {
    setPanel({ kind: 'profile', plate, display });
  }

  function selectCam(cam: GateCam) {
    setCamSel(cam.camera.id);
    if (!cam.camera.offline && cam.reading) openProfile(cam.reading.plate, cam.reading.display);
  }

  function enlarge(cam: GateCam) {
    selectCam(cam);
    setCamOpen(cam.camera.id);
  }

  // The outline only shows while the profile is about that camera's car. A
  // camera with no car (or no picture) has nothing to disagree with, so it
  // keeps its outline: the arrow keys move from it.
  const profilePlate = panel?.kind === 'profile' ? panel.plate : null;
  const selCam = cams.find((c) => c.camera.id === camSel);
  const tileSelected = selCam && (selCam.camera.offline || !selCam.reading
    || selCam.reading.plate === profilePlate)
    ? selCam.camera.id : null;

  // Arrows move between gate cameras, Enter enlarges, Escape clears; never
  // while somebody is typing.
  const keyState = useRef({ cams, camSel, camOpen, camFull });
  keyState.current = { cams, camSel, camOpen, camFull };
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (typing(e.target)) return;
      const { cams: list, camSel: sel, camOpen: open, camFull: full } = keyState.current;
      if (full) return;
      const current = open ?? sel;
      if (!current || list.length === 0) return;
      const i = list.findIndex((c) => c.camera.id === current);
      if (i < 0) return;
      if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') {
        e.preventDefault();
        const next = list[(i + (e.key === 'ArrowRight' ? 1 : -1) + list.length) % list.length];
        selectCam(next);
        if (open) setCamOpen(next.camera.id);
      } else if (e.key === 'Enter' && !open && onTile(e.target)) {
        setCamOpen(current);
      } else if (e.key === 'Escape' && !open) {
        setCamSel(null);
      }
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  /* ---------- a pass named in the URL (the bell, Home) ---------- */

  const linkedPass = params.get('pass');
  const linkedDone = useRef(false);
  useEffect(() => {
    if (!linkedPass || linkedDone.current || todayPasses.loading) return;
    const found = todayPasses.data.find((p) => p.id === linkedPass);
    if (found) {
      linkedDone.current = true;
      openProfile(found.plate, found.plateDisplay);
      return;
    }
    linkedDone.current = true;
    void getVehiclePasses({ days: 31, limit: DAY_LIMIT }).then((older) => {
      const p = older.find((x) => x.id === linkedPass);
      if (p) openProfile(p.plate, p.plateDisplay);
    }).catch(() => { /* the alerts strip says what is still waiting */ });
  }, [linkedPass, todayPasses.loading, todayPasses.data]);

  /* ---------- the side panel ---------- */

  async function saved(plate: string, passId: string | undefined) {
    toast.show(t('v2.plates.regSaved'));
    if (passId) {
      try {
        await dismissVehicleAlert(passId, true);
      } catch {
        // Already cleared elsewhere: the strip shows what is still waiting.
      }
    }
    reloadAll();
    const reg = register.data.find((v) => v.plate === plate);
    openProfile(plate, reg?.plateDisplay ?? plate);
  }

  let side = null;
  if (panel?.kind === 'profile') {
    const insideVisit = inside.data.find((v) => v.plate === panel.plate) ?? null;
    const doneVisit = visitsToday.data
      .filter((v) => v.plate === panel.plate)
      .sort((a, b) => Date.parse((b.leftAt ?? b.entered).utc) - Date.parse((a.leftAt ?? a.entered).utc))[0] ?? null;
    side = (
      <CarProfile
        key={panel.plate}
        plate={panel.plate}
        display={panel.display}
        todayPasses={todayPasses.data}
        vehicle={regByPlate.get(panel.plate) ?? null}
        registerFailed={register.error !== null}
        insideVisit={insideVisit}
        doneVisit={doneVisit}
        votesNeeded={reader.data?.votesNeeded ?? 0}
        cams={cams}
        isAdmin={isAdmin}
        onEnlarge={(id) => { setCamSel(id); setCamOpen(id); }}
        onRegister={(prefill) => setPanel({ kind: 'form', prefill })}
        onChanged={reloadAll}
        onPlateChanged={(plate, display) => openProfile(plate, display)}
        onClose={() => setPanel(null)}
      />
    );
  } else if (panel?.kind === 'form') {
    const back = panel.prefill.plate;
    side = (
      <RegisterForm
        prefill={panel.prefill}
        onSaved={(plate, passId) => void saved(plate, passId)}
        onClose={(removed) => {
          if (removed) reloadAll();
          setPanel(back && !removed
            ? { kind: 'profile', plate: canonicalPlate(back), display: back } : null);
        }}
      />
    );
  } else if (panel?.kind === 'import') {
    side = <ImportPanel onImported={() => register.reload()} onClose={() => setPanel(null)} />;
  }

  const openIndex = camOpen ? cams.findIndex((c) => c.camera.id === camOpen) : -1;

  return (
    <div className="v2-pl pl1">
      <PageHead
        title={t('v2.plates.title')}
        lead={t('v2.plates.leadShort')}
        actions={isAdmin ? (
          <>
            <button type="button" className="pl1__hbtn" onClick={() => setPanel({ kind: 'import' })}>
              {t('v2.plates.importBtn')}
            </button>
            <button type="button" className="pl1__hbtn pl1__hbtn--fill" onClick={() => setPanel({ kind: 'form', prefill: { plate: '' } })}>
              + {t('v2.plates.addVehicle')}
            </button>
          </>
        ) : undefined}
      />

      {/* Why plates are not being read, in the engine's own words. */}
      <DataNotice capability={capability} />
      <LoadError error={summary.error} />
      <LoadError error={alerts.error} onRetry={alerts.reload} />

      <NeedsAction
        alerts={alerts.data}
        isAdmin={isAdmin}
        onOpen={(a) => openProfile(a.plate, a.plateDisplay)}
        onRegister={(a) => setPanel({
          kind: 'form', prefill: { plate: a.plate, passId: a.passId, renew: a.kind === 'expired' },
        })}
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
        <div className="v2-pl__notice" role="status">{s.reason}</div>
      )}
      {isToday && s?.camerasNote && (
        <div className="v2-pl__notice" role="status">{s.camerasNote}</div>
      )}

      <div className="pl1__camsec">
        <div className="pl1__camhead">
          <span className="pl1__camline">
            <i aria-hidden="true" />
            {cams.length > 0
              ? t('v2.plates.camsReading', { a: up, b: cams.length })
              : t('v2.plates.camsNone')}
            {cams.length > 0 && <small>· {t('v2.plates.camHint')}</small>}
          </span>
          {cams.length > 0 && (
            <button
              type="button"
              className="pl1__wallbtn"
              title={t('v2.plates.gateCamsT')}
              onClick={() => {
                // Real full screen, asked for from the click itself; refused,
                // the wall still opens full-window.
                document.documentElement.requestFullscreen?.().catch(() => {});
                navigate('/cameras/wall?filter=vehicles');
              }}
            >
              {FULL_ICON}{t('v2.cameras.wallBtn')}
            </button>
          )}
        </div>
        <LoadError error={cameras.error} />
        {cams.length > 0 && (
          <GateCamTiles cams={cams} selected={tileSelected} onSelect={selectCam} onEnlarge={enlarge} />
        )}
      </div>

      <LoadError error={gates.error ?? traffic.error} onRetry={() => { gates.reload(); traffic.reload(); }} />
      <LoadError
        error={view === 'visits' ? (isToday ? inside.error ?? visitsToday.error : pastError) : register.error}
        onRetry={reloadAll}
      />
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
        selected={profilePlate}
        onPick={(plate) => {
          const v = allVisits.find((x) => x.plate === plate);
          openProfile(plate, v?.display ?? regByPlate.get(plate)?.plateDisplay ?? plate);
        }}
        isAdmin={isAdmin}
        loading={view === 'visits'
          ? (isToday ? inside.loading || visitsToday.loading : pastLoading) : register.loading}
        error={view === 'visits'
          ? (isToday ? inside.error ?? visitsToday.error : pastError) : register.error}
      />
      <div className="pl1__never">{t('v2.plates.neverBlocked')}</div>

      {side}
      {openIndex >= 0 && (
        <GateCamCover
          cams={cams}
          index={openIndex}
          onClose={() => { setCamOpen(null); setCamFull(false); }}
          onFull={setCamFull}
          onStep={(d) => {
            const next = cams[(openIndex + d + cams.length) % cams.length];
            selectCam(next);
            setCamOpen(next.camera.id);
          }}
          onPick={(c) => { selectCam(c); setCamOpen(c.camera.id); }}
        />
      )}
    </div>
  );
}
