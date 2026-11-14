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
import { getRecording, startRecording, stopRecording } from '@/services/api';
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
      {(blocked || message) && (
        <span className="cb-rec__msg" role="status">
          {blocked ? why : message}
        </span>
      )}
    </div>
  );
}
