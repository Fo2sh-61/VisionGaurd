import { Link } from 'react-router-dom';
import { useAccount } from '@/app/AuthContext';
import { useCameras } from '@/app/CameraContext';
import { useT } from '@/app/LanguageContext';

/** True only when the engine answered and the roster is truly empty: still
 *  loading, or an engine that cannot be reached, is not "no cameras". */
export function useNoCameras(): boolean {
  const { cameras, loading, error, degraded } = useCameras();
  return !loading && !error && !degraded && cameras.length === 0;
}

/** "No cameras yet", with the one place cameras are added (spec 038, empty
 *  start). A Manager gets the link; a Teacher is told to ask a manager. Says
 *  nothing else: no number, no "all clear". */
export function NoCamerasYet({ className }: { className?: string }) {
  const t = useT();
  const manager = useAccount().role === 'admin';
  return (
    <div
      className={className}
      role="status"
      style={{
        display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 8,
        padding: '28px 20px', textAlign: 'center', borderRadius: 12,
        background: 'var(--card)', color: 'var(--tx2)', fontSize: 14, lineHeight: 1.5,
      }}
    >
      <div style={{ fontSize: 17, fontWeight: 700, color: 'var(--tx)' }}>{t('v2.setup.noCamTitle')}</div>
      <div style={{ maxWidth: 460 }}>{t(manager ? 'v2.setup.noCamManager' : 'v2.setup.noCamTeacher')}</div>
      {manager && (
        <Link to="/system?focus=section-cameras" className="chip-btn chip-btn--on" style={{ marginTop: 6 }}>
          {t('v2.setup.noCamGo')}
        </Link>
      )}
    </div>
  );
}
