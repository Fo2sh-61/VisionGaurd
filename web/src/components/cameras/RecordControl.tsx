/** The single camera's Record button, in the design's look: a red pill with a
 *  white dot, and "Stop recording" while it runs.
 *
 *  It never appears to work when it did not. The engine's own answer is shown
 *  whatever it is (a refusal, a failure and its reason, the file path it
 *  really wrote), a camera with no signal cannot start one and says so, and
 *  the sentence under it says what a recording does and does not keep:
 *  nothing from before the press. Recording uses processor time on this
 *  machine (spec 027, P14-FR-626), so it only ever runs when asked for. */

import { useCallback, useEffect, useRef, useState } from 'react';
import { useCapability } from '@/app/CapabilityContext';
import { useLanguage } from '@/app/LanguageContext';
import { getRecording, pauseRecording, startRecording, stopRecording } from '@/services/api';
import type { Recording } from '@/types';

export function RecordControl({
  cameraId,
  noSignal,
  onRecording,
}: {
  cameraId: string;
  /** The camera has no current picture: recording cannot start. */
  noSignal: boolean;
  /** Tells the page whether a recording is running, so it can word its note. */
  onRecording?: (running: boolean) => void;
}) {
  const { t, language } = useLanguage();
  const capability = useCapability('recording');
  const [recording, setRecording] = useState<Recording | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const alive = useRef(true);

  const running = recording?.state === 'recording';

  useEffect(() => {
    onRecording?.(running);
  }, [running, onRecording]);

  // Another camera, another recording: forget the last one's answer.
  useEffect(() => {
    alive.current = true;
    setRecording(null);
    setMessage(null);
    void getRecording(cameraId, language)
      .then((result) => {
        if (!alive.current || !result.ok) return;
        if (result.recording?.state === 'recording') setRecording(result.recording);
      })
      .catch(() => {
        /* the capability notice covers an engine that cannot be reached */
      });
    return () => {
      alive.current = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [cameraId]);

  // While it runs, ask every second: the timer, and whether it paused or
  // ended by itself (ten minutes, storage almost full, camera dark).
  useEffect(() => {
    if (!running) return;
    const timer = window.setInterval(() => {
      void getRecording(cameraId, language).then((result) => {
        if (!alive.current || !result.recording) return;
        setRecording(result.recording);
        if (result.recording.state === 'saved' && result.recording.file) {
          setMessage(t('v2.cameras.recordSaved', { file: result.recording.file }));
        } else if (result.recording.reason && result.recording.state !== 'recording') {
          setMessage(t('v2.cameras.recordFailed', { reason: result.recording.reason }));
        }
      }).catch(() => undefined);
    }, 1000);
    return () => window.clearInterval(timer);
  }, [running, cameraId, language, t]);

  const togglePause = useCallback(async () => {
    if (!recording) return;
    setBusy(true);
    try {
      const result = await pauseRecording(cameraId, !recording.paused, language);
      if (!alive.current) return;
      if (result.recording) setRecording(result.recording);
      if (!result.ok) setMessage(t('v2.cameras.recordFailed', { reason: result.reason ?? '' }));
    } catch {
      if (alive.current) setMessage(t('v2.cameras.recordUnreachable'));
    } finally {
      if (alive.current) setBusy(false);
    }
  }, [cameraId, language, recording, t]);

  const press = useCallback(async () => {
    setBusy(true);
    setMessage(null);
    try {
      const result = running
        ? await stopRecording(cameraId, language)
        : await startRecording(cameraId, language);
      if (!alive.current) return;
      setRecording(result.recording);
      if (!result.ok) {
        setMessage(t('v2.cameras.recordFailed', { reason: result.reason ?? '' }));
      } else if (result.recording?.state === 'saved' && result.recording.file) {
        setMessage(t('v2.cameras.recordSaved', { file: result.recording.file }));
      } else if (result.recording?.state === 'failed') {
        setMessage(t('v2.cameras.recordFailed', { reason: result.recording.reason ?? '' }));
      }
    } catch {
      if (alive.current) setMessage(t('v2.cameras.recordUnreachable'));
    } finally {
      if (alive.current) setBusy(false);
    }
  }, [cameraId, language, running, t]);

  const unavailable = capability !== null && capability.state !== 'live';
  // A recording already running can always be stopped, even if the picture
  // has since dropped.
  const blocked = !running && (noSignal || unavailable);
  const why = noSignal
    ? t('v2.cameras.recordNoSignal')
    : unavailable
      ? (capability?.reason ?? t('v2.cameras.recordUnavailable'))
      : t('v2.cameras.recordCosts');

  return (
    <div className="cb-rec">
      <div className="cb-rec__row">
      {running && recording && (
        <span className={`cb-rec__clock${recording.paused ? ' cb-rec__clock--paused' : ''}`} dir="ltr">
          <i />
          {recording.paused ? t('v2.cameras.recPaused') : 'REC'}{' '}
          {clock(recording.seconds)} / {clock(recording.maxSeconds)}
        </span>
      )}
      {running && recording && (
        <button type="button" className="cb-view__close" onClick={() => void togglePause()} disabled={busy}>
          {recording.paused ? t('v2.cameras.resumeRecord') : t('v2.cameras.pauseRecord')}
        </button>
      )}
      <button
        type="button"
        className={`cb-rec__btn${running ? ' cb-rec__btn--on' : ''}`}
        onClick={() => void press()}
        disabled={blocked || busy}
        title={why}
      >
        <i />
        {running ? t('v2.cameras.stopRecord') : t('v2.cameras.record')}
      </button>
      </div>
      {(blocked || message) && (
        <span className="cb-rec__msg" role="status">
          {blocked ? why : message}
        </span>
      )}
    </div>
  );
}

/** 157 -> "02:37". Seconds only ever come from the engine. */
function clock(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds));
  return `${String(Math.floor(s / 60)).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`;
}
