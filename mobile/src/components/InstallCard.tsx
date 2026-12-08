import { useEffect, useState, type ReactNode } from 'react';
import { useT } from '@/app/LanguageContext';
import { askToInstall, markOffered, takeAskedFromWebsite, useInstallWay, wasOffered, type InstallWay } from '@/app/install';

/** The install card (spec 036, design "VisionGuard phone app — install card").
 *
 *  One card, three faces, chosen by how this phone installs:
 *  Android - Install asks the phone's own question (one tap, then the phone's OK);
 *  iPhone in Safari - the two taps Apple allows; iPhone elsewhere - open in Safari.
 *  It sits above the tab bar and leaves the screen usable (P36-FR-002). */
export function InstallCard({ way, onClose }: { way: InstallWay; onClose: () => void }) {
  const t = useT();
  const [copied, setCopied] = useState<'no' | 'yes' | 'failed'>('no');
  const address = `${window.location.origin}${import.meta.env.BASE_URL}`;

  const title = way === 'prompt' || way === 'android-menu' ? t('v2.phone.installTitle')
    : way === 'ios-safari' ? t('v2.phone.installIosTitle') : t('v2.phone.installOtherTitle');
  const body = way === 'prompt' ? t('v2.phone.installBody')
    : way === 'android-menu' ? t('v2.phone.installMenuBody')
    : way === 'ios-safari' ? t('v2.phone.installIosBody') : t('v2.phone.installOtherBody');

  async function install() {
    await askToInstall();
    // Accepted or cancelled, that was the one answer; the More row stays.
    onClose();
  }

  async function copy() {
    try {
      await navigator.clipboard.writeText(address);
      setCopied('yes');
    } catch {
      setCopied('failed');
    }
  }

  return (
    <section className="installcard" aria-labelledby="installcard-title" role="dialog" aria-modal="false">
      <div className="installcard__head">
        <img src={`${import.meta.env.BASE_URL}icon-192.png`} alt="" className="installcard__icon" />
        <div className="installcard__text">
          <div id="installcard-title" className="installcard__title">{title}</div>
          <div className="installcard__body">{body}</div>
        </div>
        <button type="button" className="installcard__close" aria-label={t('v2.phone.installClose')} onClick={onClose}>
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18" /></svg>
        </button>
      </div>

      {way === 'ios-safari' && (
        <>
          <ol className="installcard__steps">
            <Step n={1} icon={<ShareIcon />}>
              {withBold(t('v2.phone.installIosStep1'), t('v2.phone.installIosShare'))}
            </Step>
            <Step n={2} icon={<AddIcon />}>
              {withBold(t('v2.phone.installIosStep2'), t('v2.phone.installIosAdd'))}
            </Step>
          </ol>
          <button type="button" className="installcard__btn" onClick={onClose}>{t('v2.phone.installGotIt')}</button>
        </>
      )}

      {way === 'android-menu' && (
        <button type="button" className="installcard__btn" onClick={onClose}>{t('v2.phone.installGotIt')}</button>
      )}

      {way !== 'ios-safari' && way !== 'android-menu' && (
        <div className="installcard__btns">
          <button type="button" className="installcard__btn" onClick={onClose}>{t('v2.phone.installNotNow')}</button>
          {way === 'prompt' ? (
            <button type="button" className="installcard__btn installcard__btn--go" onClick={() => void install()}>
              {t('v2.phone.installButton')}
            </button>
          ) : (
            <button type="button" className="installcard__btn installcard__btn--go" onClick={() => void copy()}>
              {copied === 'yes' ? t('v2.phone.installCopied') : t('v2.phone.installCopy')}
            </button>
          )}
        </div>
      )}

      {copied === 'failed' && (
        <div className="installcard__note" role="alert">{t('v2.phone.installCopyFailed', { url: address })}</div>
      )}
      {way === 'prompt' && <div className="installcard__note">{t('v2.phone.installOnce')}</div>}
    </section>
  );
}

function Step({ n, icon, children }: { n: number; icon: ReactNode; children: ReactNode }) {
  return (
    <li className="installcard__step">
      <span className="installcard__num">{n}</span>
      <span className="installcard__steptext">{children}</span>
      {icon}
    </li>
  );
}

/** "Tap {word} in Safari's bar" with the word in bold, in either language. */
function withBold(sentence: string, word: string): ReactNode {
  const [before, after = ''] = sentence.split('{word}');
  return <>{before}<b>{word}</b>{after}</>;
}

function ShareIcon() {
  return (
    <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="var(--ac)" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M12 3v12M8 7l4-4 4 4" /><path d="M6 11H5v10h14V11h-1" />
    </svg>
  );
}

function AddIcon() {
  return (
    <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="var(--ac)" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <rect x="4" y="4" width="16" height="16" rx="4" /><path d="M12 8v8M8 12h8" />
    </svg>
  );
}

/** The one-time install offer (spec 036, P36-FR-001). The first time this phone
 *  can install the app, the card shows once. It is marked as offered the moment
 *  it shows, so closing it, ignoring it or leaving all count as the one answer.
 *  The website (its Download button, its Console page) can ask for it again on
 *  purpose. Used by the app's frame and by the sign-in page, so the Download
 *  button shows it whichever page the app opens on. */
export function useInstallOffer() {
  const way = useInstallWay();
  const [open, setOpen] = useState(false);
  useEffect(() => {
    if (!way || open) return;
    if (takeAskedFromWebsite() || !wasOffered()) {
      markOffered();
      setOpen(true);
    }
  }, [way, open]);
  return { way, open, close: () => setOpen(false) };
}
