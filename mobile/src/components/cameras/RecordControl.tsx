/** The single camera's Record button on a phone: the design's 48 px red button
 *  with a white dot, "Stop recording" while it runs (the console's
 *  RecordControl, same rules, phone markup).
 *
 *  It never appears to work when it did not. The engine's own answer is shown
 *  whatever it is (a refusal, a failure and its reason, the file path it
 *  really wrote); a camera with no signal cannot start one and says so;
 *  a recording already running can always be stopped. No timer and no
 *  "stops by itself" line: the engine gives neither. */

import { useCallback, useEffect, useRef, useState } from 'react';
import { useCapability } from '@/app/CapabilityContext';
import { useLanguage } from '@/app/LanguageContext';
import { getRecording, startRecording, stopRecording } from '@/services/api';
import type { Recording } from '@/types';

export function RecordControl({ cameraId, noSignal, onRecording }: {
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
      .catch(() => { /* the capability notice covers an engine that cannot be reached */ });
    return () => { alive.current = false; };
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
    <div className="cx-rec">
      <button
        type="button"
        className={`cx-rec__btn${running ? ' cx-rec__btn--on' : ''}`}
        onClick={() => void press()}
        disabled={blocked || busy}
      >
        <i aria-hidden="true" />
        {running ? t('v2.cameras.stopRecord') : t('v2.cameras.record')}
      </button>
      <span className="cx-rec__msg" role="status">
        {blocked ? why : message ?? (running ? '' : why)}
      </span>
    </div>
  );
}
