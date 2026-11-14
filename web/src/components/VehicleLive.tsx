/** The Live tab, in the design's order: what is waiting, the gate cameras, the
 *  six tiles, the latest reads. One read opened docks on the right of the
 *  whole page.
 *
 *  Split out of `VehicleGate.tsx` so the page holds the tabs and the one
 *  thing they share (the summary), and each tab holds its own state.
 *
 *  Pressing a tile filters the reads table below it, in the browser, over
 *  rows already loaded: the tiles and the rows are the same day counted the
 *  same way, so there is no second request and no way for them to disagree.
 */

import { useMemo, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { VehicleAlerts } from '@/components/VehicleAlerts';
import {
  type PassFilter, ReadDetail, ReadsTable, passMatches,
} from '@/components/VehiclePasses';
import type { RegisterPrefill } from '@/components/VehicleRegister';
import { Empty, LoadError } from '@/components/ui';
import { LiveStrip } from '@/components/v2/LiveStrip';
import { StatTile, StatTiles } from '@/components/v2/StatTiles';
import {
  getVehicleCameras, getVehiclePasses, getVehicleReader, getVehicleRegister,
  getVehiclesInside,
} from '@/services/api';
import type { Camera } from '@/types';
import { useLanguage, useT } from '@/app/LanguageContext';
import { formatCount, formatTime } from '@/services/format';
import type * as W from '@/services/wire';
import { useAsync } from '@/app/useAsync';

/** The camera roster changes when somebody edits it, not on its own. */
const CAMERA_REFRESH_MS = 15_000;

/** A car passes in seconds. The table is read by somebody at the gate. */
const REFRESH_MS = 3_000;

/** The reader's own cadence. Polling it is also what keeps the reader awake
 *  and fast enough for three frames to agree while somebody is watching, the
 *  way a tile overlay poll does: stop polling and it goes idle within seconds. */
const READER_REFRESH_MS = 2_000;

const INSIDE_REFRESH_MS = 5_000;

/** The most reads one day is asked for. A table that silently stopped at the
 *  limit would disagree with the tiles above it, so reaching it is said. */
const DAY_LIMIT = 1_000;

const NO_CAMERAS: Camera[] = [];
const NO_PASSES: W.VehiclePass[] = [];
const NO_VEHICLES: W.RegisteredVehicle[] = [];
const NO_VISITS: W.VehicleVisit[] = [];

export function VehicleLive({ isAdmin, summary, onRegister }: {
  isAdmin: boolean;
  summary: W.GateSummary | null;
  onRegister: (prefill: RegisterPrefill) => void;
}) {
  const { language } = useLanguage();
  const t = useT();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const [filter, setFilter] = useState<PassFilter>(null);
  // The alert bell and Home land on one pass (`?pass=`), and an alert's
  // message opens its read. Both go through this one id.
  const [openId, setOpenId] = useState<string | null>(params.get('pass'));

  const { data: cameras, error: camerasError } = useAsync(
    () => getVehicleCameras(language), [language], NO_CAMERAS, CAMERA_REFRESH_MS);
  const { data: reader } = useAsync(
    () => getVehicleReader(), [], null as W.GateReaderNow | null, READER_REFRESH_MS);
  const {
    data: passes, error: passesError, loading: passesLoading, reload: reloadPasses,
  } = useAsync(
    () => getVehiclePasses({ days: 1, limit: DAY_LIMIT }), [], NO_PASSES, REFRESH_MS);
  const { data: inside } = useAsync(
    () => getVehiclesInside(), [], NO_VISITS, INSIDE_REFRESH_MS);
  // The register, once: it gives the car under each owner. A register that
  // could not be read leaves the car line empty rather than guessing.
  const { data: register, error: registerError } = useAsync(
    () => getVehicleRegister(), [], NO_VEHICLES);

  // Only where a gate has both an entry and an exit camera. Without one, an
  // exit can never be matched to an entry, so "inside now" is not a number
  // this engine can produce and must not be drawn as one.
  const paired = summary?.pairingAvailable ?? false;
  // The reader is not running (or every gate camera is failing): the counts
  // are null and `reason` says why. "No cars yet" would then be untrue.
  const stopped = summary !== null && summary.entered === null;

  const vehicles = useMemo(
    () => new Map(register.map((v) => [v.plate, v])), [register]);
  const vehicleOf = (plate: string) => vehicles.get(plate) ?? null;

  const insideIds = useMemo(
    () => new Set(inside.flatMap((v) => (v.entryPassId ? [v.entryPassId] : []))),
    [inside]);

  const shown = passes.filter((p) => passMatches(p, filter, insideIds));

  // A pass an alert named may be older than today, so it is not in the table.
  const inToday = openId === null || passes.some((p) => p.id === openId);
  const needOlder = openId !== null && !passesLoading && !inToday;
  const { data: older } = useAsync(
    () => (needOlder
      ? getVehiclePasses({ days: 31, limit: DAY_LIMIT }) : Promise.resolve(NO_PASSES)),
    [needOlder], NO_PASSES);
  const open = openId
    ? passes.find((p) => p.id === openId) ?? older.find((p) => p.id === openId) ?? null
    : null;

  const press = (key: Exclude<PassFilter, null>) => () =>
    setFilter((now) => (now === key ? null : key));

  /** What each gate camera reads right now: the car in front of it, or when
   *  it last read one. Nothing at all where neither is known. */
  const reading = (camera: Camera) => {
    const rc = reader?.cameras.find((c) => c.cameraId === camera.id);
    if (!rc) return undefined;
    if (rc.readingDisplay) return rc.readingDisplay;
    const last = passes.find((p) => p.gate === rc.gate);
    return last
      ? t('v2.plates.lastRead', { time: formatTime(last.at, language) })
      : undefined;
  };

  const count = (value: number | null | undefined) =>
    (value === null || value === undefined ? '—' : formatCount(value, language));

  return (
    <>
      {/* Above everything, because these are the only things on the page
          that are waiting for somebody to do something. */}
      <VehicleAlerts
        isAdmin={isAdmin}
        onOpen={(alert) => setOpenId(alert.passId)}
        onRegister={(alert) => onRegister({
          plate: alert.plate,
          passId: alert.passId,
          renew: alert.kind === 'expired',
        })}
      />

      <LoadError error={camerasError} />
      <LiveStrip
        cameras={cameras}
        filter="vehicles"
        reading={reading}
      />

      <StatTiles>
        <StatTile
          label={t('v2.plates.tEntered')}
          value={count(summary?.entered)}
          note={summary?.gates
            ? t(summary.gates === 1 ? 'v2.plates.nAcrossOne' : 'v2.plates.nAcross',
              { count: summary.gates })
            : t('v2.plates.nNoGate')}
          active={filter === 'entered'}
          onClick={summary?.entered == null ? undefined : press('entered')}
        />
        <StatTile
          label={t('v2.plates.tLeft')}
          value={count(summary?.left)}
          note={summary ? t(paired ? 'v2.plates.nMatched' : 'v2.plates.nNoExitCam') : undefined}
          // A dash is not a count of anything, so there is nothing to filter.
          active={filter === 'left'}
          onClick={summary?.left == null ? undefined : press('left')}
        />
        <StatTile
          label={t('v2.plates.tInside')}
          value={count(summary?.inside)}
          tone="good"
          note={summary ? t(paired ? 'v2.plates.nNoExit' : 'v2.plates.nNeedsExit') : undefined}
          active={filter === 'inside'}
          onClick={summary?.inside == null ? undefined : press('inside')}
        />
        <StatTile
          label={t('v2.plates.tNotReg')}
          value={count(summary?.unknown)}
          tone="warn"
          note={t('v2.plates.nLogged')}
          active={filter === 'unknown'}
          onClick={summary?.unknown == null ? undefined : press('unknown')}
        />
        <StatTile
          label={t('v2.plates.tBlack')}
          value={count(summary?.blacklist)}
          tone="bad"
          note={t('v2.plates.nHome')}
          active={filter === 'blacklist'}
          onClick={summary?.blacklist == null ? undefined : press('blacklist')}
        />
        {/* A gate camera that is down (or failing every frame) is not
            reading plates, and every other tile looks perfectly healthy
            while it happens. This is the one that says so. It opens the
            cameras that read plates: it is about them, not about the reads. */}
        <StatTile
          label={t('v2.plates.tReading')}
          value={count(summary?.camerasReading)}
          tone={summary && summary.camerasNote ? 'warn' : 'neutral'}
          note={summary?.camerasTotal
            ? t(summary.camerasTotal === 1 ? 'v2.plates.nOfOneCam' : 'v2.plates.nOfCams',
              { count: summary.camerasTotal })
            : t('v2.plates.nNoCams')}
          onClick={() => navigate('/cameras?filter=vehicles')}
        />
      </StatTiles>

      {/* The words the tiles cannot carry: which camera is down and what it
          costs, and why every tile is a dash. Said once, in full. */}
      {summary?.camerasNote && (
        <div className="v2-pl__notice" role="status">{summary.camerasNote}</div>
      )}
      {summary?.reason && (
        <div className="v2-pl__notice" role="status">{summary.reason}</div>
      )}

      <div className="v2-pl__tablehead">
        <span className="v2-pl__h">{t('v2.plates.latestReads')}</span>
        {filter && (
          <button type="button" className="v2-pl__linkbtn" onClick={() => setFilter(null)}>
            {t('v2.plates.showAll')}
          </button>
        )}
      </div>

      <LoadError error={passesError} onRetry={reloadPasses} />
      <ReadsTable
        passes={shown}
        total={passes.length}
        openId={openId}
        onOpen={(id) => setOpenId((now) => (now === id ? null : id))}
        vehicleOf={vehicleOf}
        loading={passesLoading}
        error={passesError}
        // "No cars yet" would be a claim about a gate nobody is watching, so a
        // reader that is not running says so instead.
        empty={(
          <Empty>
            {stopped
              ? t('v2.plates.readerStopped')
              : filter && passes.length > 0
                ? t('v2.plates.noneFilter') : t('v2.plates.noneToday')}
          </Empty>
        )}
        filtered={filter !== null}
        limitReached={passes.length >= DAY_LIMIT}
      />

      {open && (
        <ReadDetail
          key={open.id}
          pass={open}
          isAdmin={isAdmin}
          votesNeeded={reader?.votesNeeded ?? 0}
          vehicle={vehicleOf(open.plate)}
          lookupFailed={registerError !== null}
          onClose={() => setOpenId(null)}
          onChanged={reloadPasses}
          onRegister={onRegister}
        />
      )}
    </>
  );
}
