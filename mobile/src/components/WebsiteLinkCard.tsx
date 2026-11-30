import { useState } from 'react';
import { useLanguage } from '@/app/LanguageContext';
import { useToast } from '@/app/ToastContext';
import { useAsync } from '@/app/useAsync';
import { Badge, LoadError } from '@/components/ui';
import { getWebsiteLink, removeWebsiteLink, saveWebsiteLink } from '@/services/api';
import { looksLikeLinkCode, websiteLinkView } from '@/services/format';
import type { WebsiteLink } from '@/services/wire';

/** Settings > Remote access > Website link (administrators, spec 033).
 *
 *  The box's link to vision-guard.org: what state it is in and why, a place to
 *  paste the link code the owner made, and a way to remove it. The state is
 *  exactly what the engine says (`GET /remote/website`); nothing here guesses
 *  one when the answer has not come. A rejected code shows the engine's own
 *  reason. */
export function WebsiteLinkCard() {
  const { t, language } = useLanguage();
  const toast = useToast();
  const link = useAsync<WebsiteLink | null>(() => getWebsiteLink(), [], null, 30_000);
  const [code, setCode] = useState('');
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  const data = link.data;
  const view = data ? websiteLinkView(data, language) : null;

  async function save() {
    if (busy || !code.trim()) return;
    if (!looksLikeLinkCode(code)) {
      setProblem(t('v2.website.badShape'));
      return;
    }
    setBusy(true);
    setProblem(null);
    try {
      await saveWebsiteLink(code.trim());
      setCode('');
      toast.show(t('v2.website.saved'));
      link.reload();
    } catch (error) {
      setProblem(error instanceof Error && error.message ? error.message : t('v2.website.failed'));
    } finally {
      setBusy(false);
    }
  }

  async function remove() {
    if (busy || !window.confirm(t('v2.website.removeConfirm'))) return;
    setBusy(true);
    setProblem(null);
    try {
      await removeWebsiteLink();
      toast.show(t('v2.website.removed'));
      link.reload();
    } catch (error) {
      setProblem(error instanceof Error && error.message ? error.message : t('v2.website.failed'));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="pcard set-card">
      <div className="set-title">{t('v2.website.cardTitle')}</div>
      <div className="set-lead">{t('v2.website.cardLead')}</div>
      <LoadError error={link.error} onRetry={link.reload} />
      {link.loading && !data && !link.error && (
        <div className="set-sub">{t('v2.remote.loading')}</div>
      )}
      {view && data && (
        <div className="set-line">
          <div className="set-line__text">
            <div>
              <Badge
                tone={view.tone}
                glyph={view.tone === 'good' ? '✓' : view.tone === 'bad' ? '✕' : view.tone === 'warn' ? '!' : '·'}
              >
                {view.headline}
              </Badge>
            </div>
            {view.reason && <div className="set-sub" style={{ marginBlockStart: 6 }}>{view.reason}</div>}
            {data.directory && <div className="set-sub" dir="ltr">{data.directory}</div>}
          </div>
          {data.state !== 'not_set' && (
            <button type="button" className="chip-btn chip-btn--off" disabled={busy} onClick={() => void remove()}>
              {t('v2.website.remove')}
            </button>
          )}
        </div>
      )}
      {data && (
        <div className="set-line set-line--stack">
          <div className="set-line__text">
            <label className="set-name" htmlFor="website-code">{t('v2.website.codeLabel')}</label>
            <input
              id="website-code"
              className="input set-input"
              dir="ltr"
              value={code}
              placeholder={t('v2.website.codePlaceholder')}
              autoComplete="off"
              spellCheck={false}
              onChange={(e) => { setCode(e.target.value); setProblem(null); }}
              onKeyDown={(e) => { if (e.key === 'Enter') void save(); }}
            />
            {problem && <div className="set-sub" role="alert" style={{ color: 'var(--rd)' }}>{problem}</div>}
          </div>
          <button
            type="button"
            className="chip-btn chip-btn--on"
            disabled={busy || !code.trim()}
            onClick={() => void save()}
          >
            {busy ? t('v2.website.saving') : t('v2.website.save')}
          </button>
        </div>
      )}
    </section>
  );
}
