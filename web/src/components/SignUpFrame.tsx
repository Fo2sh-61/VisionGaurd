import { useEffect, useRef, useState } from 'react';
import { useLanguage } from '@/app/LanguageContext';
import { SITE, signUpFormUrl } from '@/app/siteLinks';
import { useTheme } from '@/app/ThemeContext';

/** vision-guard.org's own sign-up form, shown inside this page (spec 044).
 *
 *  A frame and not a form of ours: the bot check works only on the website's
 *  address, the account must be the same one, and the password then never
 *  passes through the box. `onMissing` is called when the form did not come:
 *  no internet, or a website without it. */
export function SignUpFrame({ onDone, onMissing }: { onDone: () => void; onMissing: () => void }) {
  const { t, language } = useLanguage();
  const { dark } = useTheme();
  // Once: a new address would reload the frame and empty a half-filled form.
  const [src] = useState(() => signUpFormUrl(language, dark));
  const frame = useRef<HTMLIFrameElement>(null);
  const [ready, setReady] = useState(false);
  const [height, setHeight] = useState(420);

  useEffect(() => {
    function heard(event: MessageEvent) {
      if (event.origin !== SITE || event.source !== frame.current?.contentWindow) return;
      const said = event.data as { source?: string; type?: string; height?: number } | null;
      if (said?.source !== 'vg-signup') return;
      if (said.type === 'ready') setReady(true);
      if (said.type === 'height' && typeof said.height === 'number') {
        setHeight(Math.min(Math.max(said.height, 200), 1200));
      }
      if (said.type === 'done') onDone();
    }
    window.addEventListener('message', heard);
    return () => window.removeEventListener('message', heard);
  }, [onDone]);

  useEffect(() => {
    if (ready) return;
    const timer = setTimeout(onMissing, 15_000);
    return () => clearTimeout(timer);
  }, [ready, onMissing]);

  return (
    <>
      {!ready && <div role="status">{t('signup.loading')}</div>}
      <iframe
        ref={frame}
        title={t('signup.title')}
        src={src}
        style={{
          display: 'block', width: '100%', border: 0, background: 'transparent',
          colorScheme: dark ? 'dark' : 'light',
          height: ready ? height : 0,
        }}
      />
    </>
  );
}
