import { useEffect, useState } from 'react';
import { DetailPanel } from '@/components/v2/DetailPanel';
import { KindIcon } from '@/components/incidents/KindIcon';
import {
  acknowledgeIncident, getRollCall, setIncidentNote,
} from '@/services/api';
import { formatCount, formatEventTime, formatTime } from '@/services/format';
import type { Incident, RollCall } from '@/services/wire';
import { CHIP } from '@/app/zonesView';
import { useAsync } from '@/app/useAsync';
import { useLanguage, useT } from '@/app/LanguageContext';
import { useToast } from '@/app/ToastContext';
import {
  canAcknowledge, kindLabel, lengthSeconds, placeLabel, secondsText, statusText, statusTone, whenText,
} from '@/app/incidentsView';

/** One incident at the side: what it was, when, whether anyone has
 *  acknowledged it, the clip when one was really saved, and a Manager's note.
 *
 *  Acknowledging writes the same row Home's list writes (the engine takes the
 *  name from the session), so both pages agree. A Teacher may acknowledge and
 *  read the note; only a Manager writes it. There is no Resolve button: the
 *  engine marks an incident resolved when it is acknowledged and over. No clip
 *  is drawn unless the incident carries one; otherwise the reason is said. */
export function IncidentPanel({ incident, isAdmin, onClose, onChanged, onOpenPickup, openClip = false }: {
  incident: Incident;
  isAdmin: boolean;
  onClose: () => void;
  /** The engine's answer after a write: the page reads the list again. */
  onChanged: (updated: Incident) => void;
  onOpenPickup: (pickupId: string) => void;
  /** Ctrl K's "play clip": the clip is open when the panel is. */
  openClip?: boolean;
}) {
  const t = useT();
  const { language } = useLanguage();
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [clipOpen, setClipOpen] = useState(openClip && !!incident.clip);
  const [draft, setDraft] = useState(incident.note?.text ?? '');
  const [saving, setSaving] = useState(false);
  const [noteError, setNoteError] = useState<string | null>(null);

  // A different incident is a different note, clip and error. The note is read
  // again only when the saved one changes, so a refresh never eats typing.
  const savedText = incident.note?.text ?? '';
  const savedAt = incident.note?.at.utc ?? '';
  const hasClip = !!incident.clip;
  useEffect(() => { setClipOpen(openClip && hasClip); setError(null); setNoteError(null); }, [incident.id, openClip, hasClip]);
  useEffect(() => { setDraft(savedText); }, [incident.id, savedText, savedAt]);

  const title = `${kindLabel(t, incident.kind)} · ${placeLabel(t, incident)}`;
  const tone = CHIP[statusTone(incident.status)];
  const length = lengthSeconds(incident);
  const ack = incident.acknowledged;

  async function acknowledge() {
    setBusy(true);
    setError(null);
    try {
      const updated = await acknowledgeIncident(incident.id);
      toast.show(t('v2.incidents.acked'), 'good');
      onChanged(updated);
    } catch (e) {
      setError(t('v2.incidents.ackFailed', {
        reason: e instanceof Error ? e.message : t('v2.rooms.engineRefused'),
      }));
    } finally {
      setBusy(false);
    }
  }

  async function saveNote() {
    setSaving(true);
    setNoteError(null);
    try {
      const updated = await setIncidentNote(incident.id, draft.trim());
      toast.show(t('v2.incidents.noteSaved'), 'good');
      onChanged(updated);
    } catch (e) {
      setNoteError(t('v2.incidents.noteFailed', {
        reason: e instanceof Error ? e.message : t('v2.rooms.engineRefused'),
      }));
    } finally {
      setSaving(false);
    }
  }

  return (
    <DetailPanel
      label={t('v2.incidents.panelLabel')}
      onClose={onClose}
      gap={16}
      head={(
        <div className="incp__head">
          <KindIcon kind={incident.kind} large />
          <div>
            <div className="incp__title">{title}</div>
            <div className="incp__when">{whenText(t, language, incident)}</div>
          </div>
        </div>
      )}
    >
      <div>
        <span className="inc__chip" style={tone}>{statusText(t, language, incident, true)}</span>
      </div>

      {incident.kind === 'alone' && (
        <div className="incp__notice" role="status">{t('v2.rooms.untested')}</div>
      )}

      <div className="incp__block">
        <div className="incp__h">{t('v2.incidents.clipTitle')}</div>
        {incident.clip ? (
          <>
            {clipOpen ? (
              <>
                <video key={incident.clip.id} className="incp__video" src={incident.clip.url}
                  poster={incident.clip.thumbnailUrl ?? undefined} controls autoPlay />
                <div className="incp__cap">
                  {t('v2.incidents.clipFrom', {
                    t: formatTime(incident.clip.startsAt, language),
                    len: secondsText(t, language, incident.clip.durationSeconds),
                  })}
                </div>
              </>
            ) : null}
            <button type="button" className="incp__link" onClick={() => setClipOpen(!clipOpen)}>
              {t(clipOpen ? 'v2.incidents.hideClip' : 'v2.incidents.watchClip')}
            </button>
          </>
        ) : (
          <div className="incp__muted">{t('v2.incidents.noClip')}</div>
        )}
      </div>

      <div className="incp__card">
        <div className="incp__line">
          <span>{t('v2.incidents.rowPlace')}</span><span>{placeLabel(t, incident)}</span>
        </div>
        <div className="incp__line">
          <span>{t('v2.incidents.rowStarted')}</span>
          <span>{formatEventTime(incident.raisedAt, language)}</span>
        </div>
        <div className="incp__line">
          <span>{t('v2.incidents.rowEnded')}</span>
          <span>
            {incident.endedAt ? formatEventTime(incident.endedAt, language) : t('v2.incidents.stillGoing')}
          </span>
        </div>
        {length !== null && (
          <div className="incp__line">
            <span>{t('v2.incidents.rowLength')}</span><span>{secondsText(t, language, length)}</span>
          </div>
        )}
        <div className="incp__line">
          <span>{t(incident.kind === 'rollCall' ? 'v2.incidents.rowEndedBy' : 'v2.incidents.rowAck')}</span>
          <span>
            {ack && incident.kind === 'rollCall'
              ? t('v2.incidents.endedByLine', { who: ack.by, at: formatTime(ack.at, language) })
              : ack
              ? t('v2.incidents.ackLine', {
                who: ack.by, time: secondsText(t, language, ack.seconds), at: formatTime(ack.at, language),
              })
              : t(incident.kind === 'rollCall' ? 'v2.incidents.rollRunning' : 'v2.incidents.ackNone')}
          </span>
        </div>
      </div>

      {incident.pickupId && (
        <>
          <div className="incp__muted">{t('v2.incidents.ackPickup')}</div>
          <button type="button" className="incp__link" onClick={() => onOpenPickup(incident.pickupId ?? '')}>
            {t('v2.incidents.pickupLink')}
          </button>
        </>
      )}

      {incident.kind === 'rollCall' && incident.rollcallId && (
        <RollSummary incident={incident} isAdmin={isAdmin} />
      )}

      <div className="incp__block">
        <div className="incp__h">{t('v2.incidents.noteTitle')}</div>
        {isAdmin ? (
          <>
            <textarea className="incp__text" value={draft} maxLength={1000}
              placeholder={t('v2.incidents.notePlaceholder')}
              aria-label={t('v2.incidents.noteTitle')}
              onChange={(e) => setDraft(e.target.value)} />
            <button type="button" className="incp__btn"
              disabled={saving || draft.trim() === savedText.trim()}
              onClick={() => void saveNote()}>
              {t(saving ? 'v2.incidents.noteSaving' : 'v2.incidents.noteSave')}
            </button>
          </>
        ) : (
          <div className="incp__readnote">{savedText || t('v2.incidents.noteNone')}</div>
        )}
        {incident.note && (
          <div className="incp__muted">
            {t('v2.incidents.noteBy', {
              who: incident.note.by, at: formatEventTime(incident.note.at, language),
            })}
          </div>
        )}
        {noteError && <div className="incp__error" role="alert">{noteError}</div>}
      </div>

      {error && <div className="incp__error" role="alert">{error}</div>}
      {canAcknowledge(incident) && (
        <button type="button" className="incp__ack" disabled={busy} onClick={() => void acknowledge()}>
          {t(busy ? 'v2.incidents.acking' : 'v2.incidents.ack')}
        </button>
      )}
    </DetailPanel>
  );
}

const NO_CALL: RollCall | null = null;

/** The roll call behind an incident: when it started and ended, and how many
 *  were marked out. The final list is the Manager's (the engine refuses a
 *  Teacher); a Teacher is only told whether it still runs. "Not out" means not
 *  seen at a door, never "inside". */
function RollSummary({ incident, isAdmin }: { incident: Incident; isAdmin: boolean }) {
  const t = useT();
  const { language } = useLanguage();
  const running = !incident.endedAt;
  const id = incident.rollcallId;
  const { data: call, error, loading } = useAsync(
    () => (isAdmin && id && !running ? getRollCall(id) : Promise.resolve(NO_CALL)),
    [isAdmin, id, running], NO_CALL);

  const members = call?.members ?? [];
  const out = members.filter((m) => m.out);
  const how = (h: string) => out.filter((m) => m.outHow === h).length;

  return (
    <div className="incp__block">
      <div className="incp__h">{t('v2.incidents.rollTitle')}</div>
      {running && <div className="incp__muted">{t('v2.incidents.rollRunning')}</div>}
      {!isAdmin && !running && <div className="incp__muted">{t('v2.incidents.rollManagerOnly')}</div>}
      {isAdmin && !running && loading && !call && (
        <div className="incp__muted">{t('v2.incidents.rollLoading')}</div>
      )}
      {error && <div className="incp__error" role="alert">{t('v2.incidents.rollFailed', { reason: error })}</div>}
      {call && (
        <>
          <div className="incp__muted">
            {t('v2.incidents.rollStarted', { who: call.startedBy, t: formatTime(call.startedAt, language) })}
          </div>
          {call.endedAt && (
            <div className="incp__muted">
              {t('v2.incidents.rollEnded', {
                who: call.endedBy ?? '—', t: formatTime(call.endedAt, language),
              })}
            </div>
          )}
          <div className="incp__readnote">
            {t('v2.incidents.rollSummary', { out: formatCount(out.length, language), total: formatCount(members.length, language) })}
          </div>
          <div className="incp__muted">
            {t('v2.incidents.rollHow', {
              face: formatCount(how('face'), language), hand: formatCount(how('hand'), language),
              picked: formatCount(how('pickedUp'), language),
            })}
          </div>
          {members.length > out.length && (
            <div className="incp__muted">{t('v2.incidents.rollNotOut', { n: formatCount(members.length - out.length, language) })}</div>
          )}
        </>
      )}
    </div>
  );
}
