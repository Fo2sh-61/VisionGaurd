import { useLanguage } from '@/app/LanguageContext';

/** ‹ n / m › : the camera before and after, in the list the camera was opened
 *  from. Always left to right, so the chevrons mean the same in Arabic. */
export function CameraStepper({ index, count, onStep }: {
  /** Counted from 0; -1 when the camera is not in the list. */
  index: number;
  count: number;
  onStep: (d: number) => void;
}) {
  const { t } = useLanguage();
  const off = count < 2 || index < 0;
  return (
    <div className="cx-step" dir="ltr">
      <button type="button" onClick={() => onStep(-1)} disabled={off}
        aria-label={t('v2.scene.prevCam')} title={t('v2.scene.prevCam')}>‹</button>
      <span>{t('v2.cameras.nOfM', { n: index + 1, m: count })}</span>
      <button type="button" onClick={() => onStep(1)} disabled={off}
        aria-label={t('v2.scene.nextCam')} title={t('v2.scene.nextCam')}>›</button>
    </div>
  );
}
