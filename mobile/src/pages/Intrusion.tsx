import '@/styles/zones.css';
import { useEffect, useRef, useState } from 'react';
import { useLocation, useNavigate, useSearchParams } from 'react-router-dom';
import { AreaEditor, ZoneAlertField, type AreaBase } from '@/components/AreaEditor';
import { ZoneScene } from '@/components/ZoneScene';
import { DataNotice, Empty, LoadError } from '@/components/ui';
import { Segmented } from '@/components/v2/Segmented';
import { StatTile, StatTiles } from '@/components/v2/StatTiles';
import {
  createZone, deleteZone, getAlertSettings, getBreaches, getCameras, getSchoolProfile,
  getZoneCards, setZoneEnabled, updateZone,
} from '@/services/api';
import type { Breach, Camera, ZoneCard, ZoneDraft } from '@/types';
import { useCapability } from '@/app/CapabilityContext';
import { useAccount } from '@/app/AuthContext';
import { useAsync } from '@/app/useAsync';
import { useLinkedItem } from '@/app/useLinkedItem';
import { useLanguage, useT } from '@/app/LanguageContext';
import { usePageTitle } from '@/app/PageChrome';
import { useToast } from '@/app/ToastContext';
import {
  chipOf, countText, eventClipNote, eventIsInside, periodFromWindow, scheduleText, shortDuration,
  statusText, zoneTotals, type Period,
} from '@/app/zonesView';
import { formatCount } from '@/services/format';
import type { MessageKey } from '@/i18n';

/*  Restricted zones on a phone (spec 030, slice 4): the console's page
 *  (`web/src/pages/Intrusion.tsx`) in one column. What is true and how it is
 *  worded comes from `app/zonesView.ts`; the words are `v2.zones.*`.
 *
 *  A zone opens full screen through `?zone=` pushed on open, and the editor
 *  through `?edit=` (a zone id, or `new`), so the shell's Back closes them.
 *  An alert lands here with `?scene=`: the zone that owns the scene opens.
 *  Ask links with `?window=`. The page says WHERE somebody is, never who. */

/** A scene becomes watchable the moment the person leaves frame. */
const LOG_REFRESH_MS = 3_000;
const ZONE_REFRESH_MS = 5_000;

const NO_ZONES: ZoneCard[] = [];
const NO_BREACHES: Breach[] = [];
const NO_CAMERAS: Camera[] = [];

export function Intrusion() {
  const { language } = useLanguage();
  const capability = useCapability('breaches');
  const t = useT();
  const toast = useToast();
  const navigate = useNavigate();
  const location = useLocation();
  const isAdmin = useAccount().role === 'admin';   // a hint; the server decides
  const [params, setParams] = useSearchParams();
  const [period, setPeriod] = useState<Period>(() => periodFromWindow(params.get('window')));
  const linked = useLinkedItem('scene');

  const {
    data: zones, error: zonesError, loading: zonesLoading, reload: reloadZones,
  } = useAsync(() => getZoneCards(language), [language], NO_ZONES, ZONE_REFRESH_MS);
  const { data: cameras } = useAsync(() => getCameras(language), [language], NO_CAMERAS, 15_000);
  const { data: alertRows } = useAsync(
    () => getAlertSettings().then((s) => s.rules), [], null as null | { kind: string; inApp: boolean | null; email: boolean }[]);
  const { data: school } = useAsync(() => getSchoolProfile(), [], null);

  // An unknown `?zone=` opens nothing, as in the console.
  const selectedId = params.get('zone');
  const selected = zones.find((z) => z.id === selectedId) ?? null;
  const editParam = isAdmin ? params.get('edit') : null;
  // `?edit=<id>` opens the editor only once that zone is in the list: until
  // then the page waits, and if the zone is not there it drops `edit`.
  const editWaiting = editParam !== null && editParam !== 'new' && !zones.some((z) => z.id === editParam);
  const editing = editParam !== null && !editWaiting ? editParam : null;
  const editingZone = editing && editing !== 'new' ? zones.find((z) => z.id === editing) : undefined;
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
    const next = new URLSearchParams(params);
    next.set('zone', hit.zoneId);
    setParams(next, { replace: true });
    setPeriod('last7');
  }, [linked.id, linkedPool]); // eslint-disable-line react-hooks/exhaustive-deps

  // A zone id in the link that the engine has not got (old phone links used
  // the zone's id) opens nothing; the list stays.
  const [openClip, setOpenClip] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [delaySeconds, setDelaySeconds] = useState(0);

  usePageTitle(editing ? undefined : selected?.name);

  // The alert delay starts from the zone's own, however the editor was
  // opened (button, reload or deep link); seeded once per zone, never
  // overwritten by the list's refresh while somebody types.
  useEffect(() => {
    if (editing === null) return;
    setFormError(null);   // a reason from an earlier try is not this one's
    setDelaySeconds(editing === 'new' ? 0 : zones.find((z) => z.id === editing)?.alertAfterSeconds ?? 0);
  }, [editing]); // eslint-disable-line react-hooks/exhaustive-deps

  // Loaded and the zone is not there: drop `edit`, the list stays.
  useEffect(() => {
    if (!editWaiting || zonesLoading || zonesError) return;
    const next = new URLSearchParams(params);
    next.delete('edit');
    setParams(next, { replace: true });
  }, [editWaiting, zonesLoading, zonesError]); // eslint-disable-line react-hooks/exhaustive-deps

  // A newly opened zone starts at the top.
  useEffect(() => {
    if (selected) document.querySelector('.app__content')?.scrollTo(0, 0);
  }, [selected?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  // The enlarged picture closes on Escape, and when the zone goes.
  useEffect(() => {
    if (!big) return undefined;
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') setBig(false); };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [big]);
  useEffect(() => { if (!selected) setBig(false); }, [selected]);

  const cameraOf = (id: string) => cameras.find((c) => c.id === id);
  const bigCamera = big && selected ? cameraOf(selected.cameraId) : undefined;
  const rule = alertRows?.find((r) => r.kind === 'intrusion');
  const hours = school?.hoursFrom ? { from: school.hoursFrom, to: school.hoursTo } : null;
  const totals = zoneTotals(zones);

  const counted = !breachLoading && !breachError;
  const linkedMissing = linked.id !== null && selected !== null && counted
    && opened.current === linked.id && !breaches.some((b) => b.id === linked.id);

  const push = (name: 'zone' | 'edit', value: string) => {
    const next = new URLSearchParams(params);
    next.set(name, value);
    setParams(next, { state: { pushedBy: name } }); // pushes, so Back closes it
  };
  /** Close the editor: step back when this page pushed it, else (opened from
   *  a link or a reload) drop `edit` so Back never leaves the page. Read from
   *  the live address: Back during a save may already have closed it, and a
   *  second step back would leave the zone too. */
  const closeEdit = () => {
    if (!new URLSearchParams(window.location.search).has('edit')) return;
    if ((location.state as { pushedBy?: string } | null)?.pushedBy === 'edit') {
      navigate(-1);
      return;
    }
    const next = new URLSearchParams(params);
    next.delete('edit');
    setParams(next, { replace: true });
  };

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
    if (ok) closeEdit();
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
      const next = new URLSearchParams(params);
      next.delete('edit');
      next.delete('zone');
      setParams(next, { replace: true });
    }
  }

  function startEdit(zone: ZoneCard | null) {
    setFormError(null);
    setDelaySeconds(zone?.alertAfterSeconds ?? 0);
    push('edit', zone ? zone.id : 'new');
  }

  if (editWaiting) {
    return (
      <div className="zn">
        <LoadError error={zonesError} onRetry={reloadZones} what="load.zoneList" />
        {zonesLoading && <Empty>{t('zones.loading')}</Empty>}
      </div>
    );
  }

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
        onCancel={() => { setFormError(null); closeEdit(); }}
        onDelete={editingZone ? () => void remove(editingZone) : undefined}
      >
        <ZoneAlertField value={delaySeconds} onChange={setDelaySeconds} />
      </AreaEditor>
    );
  }

  if (selected) {
    const camera = cameraOf(selected.cameraId);
    const alerting = selected.status === 'personInZone';
    const events = breaches;
    return (
      <div className="zn">
        <DataNotice capability={capability} />
        <LoadError error={formError} what="load.change" />

        <div className="zdet">
          <div className="zdet__media">
            <div className="zdet__head">
              <div className="zdet__sub">{camera?.name ?? '—'}</div>
              <span className="zdet__chip" style={chipOf(selected)}>{statusText(selected, language, t)}</span>
            </div>
            {camera ? (
              <div className="zdet__pic">
                {/* No status panel here: on a phone it covered half the picture, and
                    the same two counts sit right under it. The enlarged view keeps it. */}
                <ZoneScene camera={camera} variant="detail" zoneId={selected.id} fill panel={false} />
                <button type="button" className="zdet__enlarge"
                  aria-label={t('v2.zones.openLarge', { name: selected.name })}
                  title={t('v2.zones.openLarge', { name: selected.name })}
                  onClick={() => setBig(true)}>
                  <svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor"
                    strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                    <path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5" />
                  </svg>
                </button>
              </div>
            ) : (
              <div className="zdet__pic"><div className="zcard__nopic">{t('zones.cameraGone')}</div></div>
            )}
          </div>

          <div className="zdet__facts">
            <div className="zdet__counts">
              <div className="zdet__box">
                <span>{t('v2.zones.inNow')}</span>
                <b className={alerting ? 'is-hot' : undefined}
                  title={selected.inZoneNow === null ? t('v2.zones.cannotTellWhy') : undefined}>
                  {countText(selected, language)}
                </b>
              </div>
              <div className="zdet__box">
                <span>{t('v2.zones.entriesToday')}</span>
                <b>{formatCount(selected.detectionsToday, language)}</b>
              </div>
            </div>
            {selected.inZoneNow === null && <div className="zn__note">{t('v2.zones.cannotTellWhy')}</div>}

            <div className="zdet__kv">
              <div className="zdet__kvrow">
                <span>{t('v2.zones.watched')}</span>
                <span>{scheduleText(selected, hours, t)}</span>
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
              <div className="zn__note">
                {t('v2.zones.pausedBy', {
                  who: selected.pausedAt ? `${selected.pausedBy} · ${selected.pausedAt}` : selected.pausedBy,
                })}
              </div>
            )}
            {selected.importNote && <div className="zn__note">{selected.importNote}</div>}

            {isAdmin && (
              <div className="zdet__actions">
                <button type="button" className="zn__btn zn__btn--solid" disabled={busy}
                  onClick={() => startEdit(selected)}>
                  {t('v2.zones.editZone')}
                </button>
                <button type="button" className="zn__btn" disabled={busy}
                  onClick={() => void togglePause(selected)}>
                  {t(selected.enabled ? 'zones.pause' : 'zones.resume')}
                </button>
              </div>
            )}
          </div>
        </div>

        <div className="zlog">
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
              const inside = eventIsInside(breach, selected);
              const open = openClip === breach.id;
              const line = t(inside ? 'v2.zones.evInside' : 'v2.zones.evStayed', { d: shortDuration(breach, t) });
              const isLinked = breach.id === linked.id;
              return (
                <div
                  key={breach.id}
                  ref={isLinked ? linked.ref : undefined}
                  aria-current={isLinked || undefined}
                  className={`zev${isLinked ? ' zev--linked' : ''}`}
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
                      <span className="zev__noclip">{eventClipNote(breach, t)}</span>
                    )}
                  </div>
                  {open && breach.clipUrl && (
                    <>
                      <video key={breach.id} className="zev__video" src={breach.clipUrl} controls autoPlay playsInline />
                      <div className="zev__cap">
                        {t('v2.zones.clipFrom', { a: breach.time, d: shortDuration(breach, t) })}
                      </div>
                    </>
                  )}
                </div>
              );
            })}
            {counted && events.length === 0 && <div className="zn__state">{t('v2.zones.noEvents')}</div>}
            {breachLoading && events.length === 0 && (
              <div className="zn__state">{t('intrusion.loadingDetections')}</div>
            )}
          </div>
        </div>

        {bigCamera && (
          <div className="zbig" role="dialog" aria-modal="true" aria-label={selected.name}>
            <div className="zbig__bar">
              <div className="zbig__titles">
                <b>{selected.name}</b>
                <span>{bigCamera.name}</span>
              </div>
              <button type="button" className="zbig__close" autoFocus onClick={() => setBig(false)}>
                {t('v2.scene.close')}
              </button>
            </div>
            <div className="zbig__pic">
              <ZoneScene camera={bigCamera} variant="detail" zoneId={selected.id} fill />
            </div>
          </div>
        )}
      </div>
    );
  }

  return (
    <div className="zn">
      <DataNotice capability={capability} />
      <div className="plead">{t('v2.zones.lead')}</div>
      {isAdmin
        ? (
          <button type="button" className="zn__draw" onClick={() => startEdit(null)}>
            + {t('v2.zones.draw')}
          </button>
        )
        : <div className="zn__readonly">{t('v2.zones.readOnly')}</div>}

      <StatTiles columns={4}>
        <StatTile
          label={t('v2.zones.tileInNow')}
          value={totals.inNowUnknown ? '—' : formatCount(totals.inNow, language)}
          tone={totals.inNow > 0 ? 'bad' : 'neutral'}
          note={t('v2.zones.tileInNowNote')}
        />
        <StatTile
          label={t('v2.zones.tileEntries')}
          value={formatCount(totals.entriesToday, language)}
          note={t('v2.zones.tileEntriesNote')}
        />
        <StatTile
          label={t('v2.zones.tileWatching')}
          value={formatCount(totals.watching, language)}
          tone="good"
          note={t('v2.zones.tileWatchingNote', { m: formatCount(zones.length, language) })}
        />
        <StatTile
          label={t('v2.zones.tilePaused')}
          value={formatCount(totals.paused, language)}
          note={t('v2.zones.tilePausedNote')}
        />
      </StatTiles>
      {totals.unreadable > 0 && (
        <div className="zn__warn">
          {t('v2.zones.unreadable', { count: formatCount(totals.unreadable, language) })}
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
          const alerting = zone.status === 'personInZone';
          return (
            <div key={zone.id} className={`zcard${alerting ? ' zcard--alert' : ''}`}>
              <button
                type="button"
                className="zcard__open"
                aria-label={t('v2.zones.openZone', { name: zone.name })}
                onClick={() => { setOpenClip(null); push('zone', zone.id); }}
              >
                <div className="zcard__pic">
                  {camera
                    ? <ZoneScene camera={camera} variant="card" zoneId={zone.id} fill />
                    : <div className="zcard__nopic">{t('zones.cameraGone')}</div>}
                  <span className="zcard__cam">{camera?.name ?? '—'}</span>
                  <span className="zcard__chip" style={chipOf(zone)}>{statusText(zone, language, t)}</span>
                </div>
              </button>
              <div className="zcard__body">
                <div className="zcard__top">
                  <span className="zcard__name">{zone.name}</span>
                  {isAdmin && (
                    <button
                      type="button"
                      role="switch"
                      aria-checked={zone.enabled}
                      className="pswitch"
                      disabled={busy}
                      aria-label={t(zone.enabled ? 'v2.zones.pauseNamed' : 'v2.zones.resumeNamed', { name: zone.name })}
                      onClick={() => void togglePause(zone)}
                    >
                      <span />
                    </button>
                  )}
                </div>
                <div className="zcard__sched">{scheduleText(zone, hours, t)}</div>
                <div className="zcard__counts">
                  <span title={zone.inZoneNow === null ? t('v2.zones.cannotTellWhy') : undefined}>
                    {t('v2.zones.inNow')}{' '}
                    <b className={alerting ? 'is-hot' : undefined}>{countText(zone, language)}</b>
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
  );
}
