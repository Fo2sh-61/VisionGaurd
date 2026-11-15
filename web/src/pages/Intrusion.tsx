import { useEffect, useRef, useState } from 'react';
import { AreaEditor, ZoneAlertField, type AreaBase } from '@/components/AreaEditor';
import { ZoneScene } from '@/components/ZoneScene';
import { DataNotice, Empty, LoadError } from '@/components/ui';
import { DetailPanel } from '@/components/v2/DetailPanel';
import { PageCover } from '@/components/v2/PageCover';
import { PageHead } from '@/components/v2/PageHead';
import { Segmented } from '@/components/v2/Segmented';
import { StatTile, StatTiles } from '@/components/v2/StatTiles';
import {
  createZone, deleteZone, getAlertSettings, getBreaches, getCameras, getSchoolProfile,
  getZoneCards, setZoneEnabled, updateZone,
} from '@/services/api';
import type { Breach, Camera, Tone, ZoneCard, ZoneDraft } from '@/types';
import { useCapability } from '@/app/CapabilityContext';
import { useAccount } from '@/app/AuthContext';
import { useAsync } from '@/app/useAsync';
import { useLinkedItem } from '@/app/useLinkedItem';
import { useLanguage, useT } from '@/app/LanguageContext';
import { useToast } from '@/app/ToastContext';
import { useSearchParams } from 'react-router-dom';
import { formatCount, zoneStatusLabel, zoneStatusTone } from '@/services/format';
import type { MessageKey } from '@/i18n';

type Period = 'today' | 'last7';

/** A scene becomes watchable the moment the person leaves frame, which is a
 *  thing that happens while somebody is looking at this page rather than
 *  because they did anything. Without a poll the only way to see a new clip
 *  was to navigate away and come back. */
const LOG_REFRESH_MS = 3_000;

/** The zone cards and their counts. Slower: these change when a person presses
 *  something, or when somebody walks in. */
const ZONE_REFRESH_MS = 5_000;

const NO_ZONES: ZoneCard[] = [];
const NO_BREACHES: Breach[] = [];
const NO_CAMERAS: Camera[] = [];

/** The design's chip colours for a tone: the colour and its soft background. */
const CHIP: Record<Tone, { color: string; background: string }> = {
  good: { color: 'var(--ac)', background: 'var(--chip)' },
  warn: { color: 'var(--am)', background: 'var(--am-bg)' },
  bad: { color: 'var(--rd)', background: 'var(--rd-bg)' },
  neutral: { color: 'var(--tx2)', background: 'var(--line)' },
};

/** Restricted zones: drawn areas on a camera where nobody should be.
 *
 *  Inside means feet inside. This page says WHERE somebody is, never who: the
 *  pictures are `ZoneScene`, which draws bodies and zones and no name. */
export function Intrusion() {
  const { language } = useLanguage();
  const capability = useCapability('breaches');
  const t = useT();
  const toast = useToast();
  const isAdmin = useAccount().role === 'admin';   // a hint; the server decides
  const [params] = useSearchParams();
  const asked = params.get('window');
  const [period, setPeriod] = useState<Period>(asked === 'last7' || asked === 'last30' ? 'last7' : 'today');
  // An alert lands here on one scene: `?scene=` is the one the engine named.
  const linked = useLinkedItem('scene');

  const {
    data: zones, error: zonesError, loading: zonesLoading, reload: reloadZones,
  } = useAsync(() => getZoneCards(language), [language], NO_ZONES, ZONE_REFRESH_MS);
  const { data: cameras } = useAsync(() => getCameras(language), [language], NO_CAMERAS, 15_000);
  const { data: alertRows } = useAsync(
    () => getAlertSettings().then((s) => s.rules), [], null as null | { kind: string; inApp: boolean | null; email: boolean }[]);
  const { data: school } = useAsync(() => getSchoolProfile(), [], null);

  const [selectedId, setSelectedId] = useState<string | null>(null);
  const selected = zones.find((z) => z.id === selectedId) ?? null;
  // The camera of the selected zone, opened over the page (the panel stays).
  const [big, setBig] = useState(false);

  const {
    data: breaches, error: breachError, loading: breachLoading, reload: reloadBreaches,
  } = useAsync(
    () => (selected ? getBreaches(period, language, selected.id) : Promise.resolve(NO_BREACHES)),
    [period, language, selected?.id], NO_BREACHES, LOG_REFRESH_MS);

  // An alert names a scene, not a zone: find which zone it belongs to, once,
  // and open that zone so the scene is on screen.
  const { data: linkedPool } = useAsync(
    () => (linked.id ? getBreaches('last7', language) : Promise.resolve(NO_BREACHES)),
    [linked.id, language], NO_BREACHES);
  const opened = useRef<string | null>(null);
  useEffect(() => {
    if (!linked.id || opened.current === linked.id) return;
    const hit = linkedPool.find((b) => b.id === linked.id);
    if (!hit) return;
    opened.current = linked.id;
    setSelectedId(hit.zoneId);
    setPeriod('last7');
  }, [linked.id, linkedPool]);

  // Which event's clip is open inside its row.
  const [openClip, setOpenClip] = useState<string | null>(null);
  // Drawing, editing, removing. `editing` is a zone id, or 'new'.
  const [editing, setEditing] = useState<string | 'new' | null>(null);
  const [busy, setBusy] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [delaySeconds, setDelaySeconds] = useState(0);

  const cameraOf = (id: string) => cameras.find((c) => c.id === id);
  const bigCamera = big && selected ? cameraOf(selected.cameraId) : undefined;
  const rule = alertRows?.find((r) => r.kind === 'intrusion');
  const editingZone = editing && editing !== 'new' ? zones.find((z) => z.id === editing) : undefined;
  const hours = school?.hoursFrom ? { from: school.hoursFrom, to: school.hoursTo } : null;

  const watching = zones.filter((z) => z.status === 'personInZone' || z.status === 'clear').length;
  const paused = zones.filter((z) => z.status === 'paused').length;
  const unreadable = zones.filter((z) => z.status === 'cameraOffline' || z.status === 'detectorStopped').length;
  const inNow = zones.reduce((n, z) => n + (z.inZoneNow ?? 0), 0);
  const entriesToday = zones.reduce((n, z) => n + z.detectionsToday, 0);

  const counted = !breachLoading && !breachError;
  const linkedMissing = linked.id !== null && selected !== null && counted
    && opened.current === linked.id && !breaches.some((b) => b.id === linked.id);

  async function run(action: () => Promise<void>, done: string, failure: string) {
    setBusy(true);
    setFormError(null);
    try {
      await action();
      toast.show(done, 'good');
      reloadZones();
      return true;
    } catch (error) {
      const reason = error instanceof Error ? error.message : t('zones.engineRefused');
      setFormError(t('zones.notChanged', { what: failure, reason }));
      return false;
    } finally {
      setBusy(false);
    }
  }

  async function save(base: AreaBase) {
    const draft: ZoneDraft = { ...base, alertAfterSeconds: delaySeconds };
    const ok = await run(
      () => (editingZone ? updateZone(editingZone.id, draft) : createZone(draft)),
      t(editingZone ? 'zones.saved' : 'zones.created', { name: draft.name }),
      draft.name,
    );
    if (ok) setEditing(null);
  }

  async function togglePause(zone: ZoneCard) {
    // Confirmed from the engine, not assumed: this state is a safety claim.
    await run(
      () => setZoneEnabled(zone.id, !zone.enabled),
      t(zone.enabled ? 'zones.pausedToast' : 'zones.resumedToast', { name: zone.name }),
      zone.name,
    );
  }

  async function remove(zone: ZoneCard) {
    const ok = await run(() => deleteZone(zone.id), t('zones.deletedToast', { name: zone.name }), zone.name);
    if (ok) {
      setEditing(null);
      setSelectedId(null);
    }
  }

  function startEdit(zone: ZoneCard | null) {
    setEditing(zone ? zone.id : 'new');
    setFormError(null);
    setDelaySeconds(zone?.alertAfterSeconds ?? 0);
  }

  function statusText(zone: ZoneCard): string {
    switch (zone.status) {
      case 'personInZone': return t('v2.zones.inside');
      case 'clear': return t('v2.zones.clear');
      case 'paused': return t('v2.zones.paused');
      default: return zoneStatusLabel(zone.status, language);
    }
  }

  /** The design's short form: "40 s", "3 min", "1 h 05 min". */
  function shortDuration(b: Breach): string {
    const s = b.dwellSeconds;
    if (s === undefined) return b.duration;
    if (s < 60) return t('v2.zones.durSec', { n: Math.round(s) });
    if (s < 3600) return t('v2.zones.durMin', { n: Math.round(s / 60) });
    return t('v2.zones.durHour', { h: Math.floor(s / 3600), m: String(Math.round((s % 3600) / 60)).padStart(2, '0') });
  }

  function scheduleText(zone: ZoneCard): string {
    const w = zone.watched;
    if (w.mode === 'always') return t('v2.zones.schedAlways');
    if (w.mode === 'custom') {
      return t('v2.zones.schedCustom', { a: w.from ?? '--:--', b: w.to ?? '--:--' });
    }
    if (w.mode === 'working') return t('v2.zones.schedWorking');
    // Outside working hours runs from the end of the day to its start.
    return hours
      ? t('v2.zones.schedAfter', { a: hours.to, b: hours.from })
      : t('v2.zones.schedAfterNoHours');
  }

  /** The count, or a dash when the engine cannot say - never a made-up 0. */
  const countText = (zone: ZoneCard) =>
    zone.inZoneNow === null ? '—' : formatCount(zone.inZoneNow, language);

  if (editing !== null) {
    const initial = editingZone
      ? {
        name: editingZone.name, cameraId: editingZone.cameraId, polygon: editingZone.polygon,
        watched: editingZone.watched, notifyInApp: editingZone.notifyInApp,
        notifyEmail: editingZone.notifyEmail,
      }
      : { notifyInApp: rule?.inApp ?? true, notifyEmail: rule?.email ?? false };
    return (
      <AreaEditor
        kind="zone"
        cameras={cameras}
        initial={initial}
        editing={!!editingZone}
        hasHoursSettings={!!school?.hoursFrom}
        workingHours={hours}
        busy={busy}
        error={formError}
        onSave={(base) => void save(base)}
        onCancel={() => { setEditing(null); setFormError(null); }}
        onDelete={editingZone ? () => void remove(editingZone) : undefined}
      >
        <ZoneAlertField value={delaySeconds} onChange={setDelaySeconds} />
      </AreaEditor>
    );
  }

  const events = (selected ? breaches : NO_BREACHES);

  return (
    <>
      <div className="zn">
        <DataNotice capability={capability} />
        <PageHead
          title={t('zones.title')}
          lead={t('v2.zones.lead')}
          actions={isAdmin
            ? (
              <button type="button" className="zn__draw" onClick={() => startEdit(null)}>
                + {t('v2.zones.draw')}
              </button>
            )
            : <span className="zn__readonly">{t('v2.zones.readOnly')}</span>}
        />

        <StatTiles columns={4}>
          <StatTile
            label={t('v2.zones.tileInNow')}
            value={unreadable > 0 && inNow === 0 ? '—' : formatCount(inNow, language)}
            tone={inNow > 0 ? 'bad' : 'neutral'}
            note={t('v2.zones.tileInNowNote')}
          />
          <StatTile
            label={t('v2.zones.tileEntries')}
            value={formatCount(entriesToday, language)}
            note={t('v2.zones.tileEntriesNote')}
          />
          <StatTile
            label={t('v2.zones.tileWatching')}
            value={formatCount(watching, language)}
            tone="good"
            note={t('v2.zones.tileWatchingNote', { m: formatCount(zones.length, language) })}
          />
          <StatTile
            label={t('v2.zones.tilePaused')}
            value={formatCount(paused, language)}
            note={t('v2.zones.tilePausedNote')}
          />
        </StatTiles>
        {unreadable > 0 && (
          <div className="zn__warn">
            {t('v2.zones.unreadable', { count: formatCount(unreadable, language) })}
          </div>
        )}

        <LoadError error={zonesError} onRetry={reloadZones} what="load.zoneList" />
        <LoadError error={formError} what="load.change" />
        {zonesLoading && <Empty>{t('zones.loading')}</Empty>}
        {!zonesLoading && !zonesError && zones.length === 0 && (
          // Never demo zones. No zone drawn is an empty list.
          <Empty>{t(isAdmin ? 'zones.none' : 'zones.noneAsk')}</Empty>
        )}

        <div className="zn__grid">
          {zones.map((zone) => {
            const camera = cameraOf(zone.cameraId);
            const tone = zoneStatusTone(zone.status);
            const chip = CHIP[tone];
            const isSelected = selectedId === zone.id;
            const alerting = zone.status === 'personInZone';
            return (
              <div
                key={zone.id}
                className={`zcard${isSelected ? ' zcard--selected' : alerting ? ' zcard--alert' : ''}`}
              >
                <button
                  type="button"
                  className="zcard__open"
                  aria-label={t('v2.zones.openZone', { name: zone.name })}
                  aria-pressed={isSelected}
                  onClick={() => { setSelectedId(zone.id); setOpenClip(null); setBig(!!camera); }}
                >
                  <div className="zcard__pic">
                    {camera
                      ? <ZoneScene camera={camera} variant="card" zoneId={zone.id} fill />
                      : <div className="zcard__nopic">{t('zones.cameraGone')}</div>}
                    <span className="zcard__cam">{camera?.name ?? '—'}</span>
                    <span className="zcard__chip" style={chip}>{statusText(zone)}</span>
                  </div>
                </button>
                <div className="zcard__body">
                  <div className="zcard__top">
                    <span className="zcard__name" title={zone.name}>{zone.name}</span>
                    {isAdmin && (
                      <button
                        type="button"
                        role="switch"
                        aria-checked={zone.enabled}
                        className={`zsw${zone.enabled ? ' zsw--on' : ''}`}
                        disabled={busy}
                        aria-label={t(zone.enabled ? 'v2.zones.pauseNamed' : 'v2.zones.resumeNamed', { name: zone.name })}
                        title={t(zone.enabled ? 'v2.zones.pauseNamed' : 'v2.zones.resumeNamed', { name: zone.name })}
                        onClick={() => void togglePause(zone)}
                      />
                    )}
                  </div>
                  <div className="zcard__sched">{scheduleText(zone)}</div>
                  <div className="zcard__counts">
                    <span title={zone.inZoneNow === null ? t('v2.zones.cannotTellWhy') : undefined}>
                      {t('v2.zones.inNow')}{' '}
                      <b className={alerting ? 'is-hot' : undefined}>{countText(zone)}</b>
                    </span>
                    <span>
                      {t('v2.zones.entriesToday')} <b>{formatCount(zone.detectionsToday, language)}</b>
                    </span>
                  </div>
                </div>
              </div>
            );
          })}
        </div>

        <div className="zn__foot">{t('v2.zones.feetNote')} {t('v2.zones.clipsNote')}</div>
      </div>

      {selected && bigCamera && (
        <PageCover
          title={selected.name}
          sub={bigCamera.name}
          onClose={() => setBig(false)}
        >
          <ZoneScene camera={bigCamera} variant="detail" zoneId={selected.id} fill />
        </PageCover>
      )}

      {selected && (
        <DetailPanel
          gap={16}
          label={selected.name}
          onClose={() => { setSelectedId(null); setOpenClip(null); setBig(false); }}
          head={(
            <div>
              <div className="zdet__title">{selected.name}</div>
              <div className="zdet__sub">{cameraOf(selected.cameraId)?.name ?? '—'}</div>
            </div>
          )}
        >
          <span className="zdet__chip" style={CHIP[zoneStatusTone(selected.status)]}>
            {statusText(selected)}
          </span>

          {cameraOf(selected.cameraId) ? (
            <button type="button" className="zdet__pic zdet__pic--open"
              aria-label={t('v2.zones.openLarge', { name: selected.name })}
              title={t('v2.zones.openLarge', { name: selected.name })}
              onClick={() => setBig(true)}>
              <ZoneScene camera={cameraOf(selected.cameraId)!} variant="detail" zoneId={selected.id} fill />
            </button>
          ) : (
            <div className="zdet__pic">
              <div className="zcard__nopic">{t('zones.cameraGone')}</div>
            </div>
          )}

          <div className="zdet__counts">
            <div className="zdet__box">
              <span>{t('v2.zones.inNow')}</span>
              <b style={{ color: selected.status === 'personInZone' ? 'var(--rd)' : undefined }}
                title={selected.inZoneNow === null ? t('v2.zones.cannotTellWhy') : undefined}>
                {countText(selected)}
              </b>
            </div>
            <div className="zdet__box">
              <span>{t('v2.zones.entriesToday')}</span>
              <b>{formatCount(selected.detectionsToday, language)}</b>
            </div>
          </div>

          <div className="zdet__kv">
            <div className="zdet__kvrow">
              <span>{t('v2.zones.watched')}</span>
              <span>{scheduleText(selected)}</span>
            </div>
            <div className="zdet__kvrow">
              <span>{t('v2.zones.alertRule')}</span>
              <span>
                {selected.alertAfterSeconds > 0
                  ? t('v2.zones.alertAfterN', { n: selected.alertAfterSeconds })
                  : t('v2.zones.alertNow')}
              </span>
            </div>
          </div>

          {selected.status === 'paused' && selected.pausedBy && (
            // Visible to everyone, not only the person who paused it.
            <div className="zdet__paused">
              {t('v2.zones.pausedBy', {
                who: selected.pausedAt ? `${selected.pausedBy} · ${selected.pausedAt}` : selected.pausedBy,
              })}
            </div>
          )}
          {selected.importNote && <div className="zdet__note">{selected.importNote}</div>}

          <div>
            <div className="zlog__head">
              <span className="zlog__title">{t('v2.zones.eventLog')}</span>
              <Segmented<Period>
                size="sm"
                value={period}
                onChange={(p) => { setPeriod(p); setOpenClip(null); }}
                label={t('v2.zones.eventLog')}
                options={[
                  { value: 'today', label: t('v2.zones.periodToday') },
                  { value: 'last7', label: t('v2.zones.periodWeek') },
                ]}
              />
            </div>
            <LoadError error={breachError} onRetry={reloadBreaches} what="load.detectionLog" />
            {linkedMissing && (
              <div className="linked-missing" role="status">
                {t('v2.zones.linkedNotListed', { window: t(`window.${period}` as MessageKey) })}
              </div>
            )}
            <div className="zlog__list">
              {events.map((breach) => {
                const inside = breach.open === true && selected.enabled;
                const open = openClip === breach.id;
                const line = inside
                  ? t('v2.zones.evInside', { d: shortDuration(breach) })
                  : t('v2.zones.evStayed', { d: shortDuration(breach) });
                return (
                  <div
                    key={breach.id}
                    ref={breach.id === linked.id ? linked.ref : undefined}
                    aria-current={breach.id === linked.id || undefined}
                    className={`zev${breach.id === linked.id ? ' zev--linked' : ''}`}
                  >
                    <div className="zev__row">
                      <span className="zev__what">
                        <span className={`zev__dot${inside ? ' zev__dot--hot' : ''}`} />
                        <span className="zev__at">{breach.time}</span>
                        <span className="zev__line">{line}</span>
                      </span>
                      {/* No dead buttons. A clip either plays or says why not. */}
                      {breach.clipUrl ? (
                        <button type="button" className="zev__clip"
                          onClick={() => setOpenClip(open ? null : breach.id)}>
                          {t(open ? 'v2.zones.hideClip' : 'v2.zones.watchClip')}
                        </button>
                      ) : (
                        <span className="zev__noclip">
                          {breach.clipState === 'replaced' || !breach.clipReason
                            ? t('v2.zones.noClip') : breach.clipReason}
                        </span>
                      )}
                    </div>
                    {open && breach.clipUrl && (
                      <>
                        <video key={breach.id} className="zev__video" src={breach.clipUrl} controls autoPlay />
                        <div className="zev__cap">
                          {t('v2.zones.clipFrom', { a: breach.time, d: shortDuration(breach) })}
                        </div>
                      </>
                    )}
                  </div>
                );
              })}
              {counted && events.length === 0 && (
                <div className="zn__state">{t('v2.zones.noEvents')}</div>
              )}
              {breachLoading && events.length === 0 && (
                <div className="zn__state">{t('intrusion.loadingDetections')}</div>
              )}
            </div>
          </div>

          {isAdmin && (
            <div className="zdet__actions">
              <button type="button" className="zdet__edit" disabled={busy}
                onClick={() => startEdit(selected)}>
                {t('v2.zones.editZone')}
              </button>
              <button type="button" className="zdet__toggle" disabled={busy}
                onClick={() => void togglePause(selected)}>
                {t(selected.enabled ? 'zones.pause' : 'zones.resume')}
              </button>
            </div>
          )}
        </DetailPanel>
      )}
    </>
  );
}
