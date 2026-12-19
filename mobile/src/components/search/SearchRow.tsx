import type { Translate } from '@/app/LanguageContext';
import type { Language } from '@/i18n';
import { kindTone } from '@/app/incidentsView';
import { dayMonth, type SearchResult } from '@/app/searchView';
import { iconFor } from '@/app/navigation';
import { CAMERA_GLYPH, Glyph, KindGlyph, initials, pageIcon } from './parts';

/** One typed row of the phone's search: a visual for its kind, the title (and a
 *  small kind chip for people), a subtitle and, for a setting, the value it
 *  holds now. The whole row is the button; it does the result's main thing. */
export function SearchRow({ result: r, t, language, onPick }: {
  result: SearchResult;
  t: Translate;
  language: Language;
  onPick: () => void;
}) {
  const chip = r.kind === 'staff' ? t('v2.search.kindStaff')
    : r.kind === 'child' ? t('v2.search.kindChild')
      : r.kind === 'adult' ? t('v2.search.kindAdult') : null;
  return (
    <button type="button" className="srp__row" onClick={onPick}>
      <Visual r={r} language={language} />
      <span className="srp__text">
        <span className="srp__line">
          <span className="srp__title" dir="auto">{r.title}</span>
          {chip && <span className="srp__kind">{chip}</span>}
        </span>
        {r.subtitle && <span className="srp__ctx" dir="auto">{r.subtitle}</span>}
      </span>
      {r.chip && <span className="srp__value" dir="auto">{r.chip}</span>}
    </button>
  );
}

function Visual({ r, language }: { r: SearchResult; language: Language }) {
  switch (r.kind) {
    case 'camera': {
      const up = !r.camera.offline && !r.camera.switchedOff;
      return (
        <span className="srp__tile srp__tile--flat">
          <Glyph d={CAMERA_GLYPH} />
          <i className={`srp__dot${up ? '' : ' srp__dot--off'}`} />
        </span>
      );
    }
    case 'room':
      return <span className="srp__tile srp__tile--room"><Glyph d={iconFor('rooms')} /></span>;
    case 'staff': case 'child': case 'adult':
      return <span className="srp__avatar" aria-hidden="true">{initials(r.title, language)}</span>;
    case 'incident': {
      const tone = kindTone(r.incident.kind);
      return (
        <span className={`srp__tile srp__tile--${tone === 'bad' ? 'bad' : tone === 'warn' ? 'warn' : 'flat'}`}>
          <KindGlyph kind={r.incident.kind} />
        </span>
      );
    }
    case 'report':
      return <span className="srp__tile srp__tile--flat"><Glyph d={iconFor('insights')} /></span>;
    case 'day': {
      const month = dayMonth(r.from, language).split(' ').slice(1).join(' ');
      const num = r.from === r.to ? String(Number(r.from.slice(8)))
        : `${Number(r.from.slice(8))}–${Number(r.to.slice(8))}`;
      return (
        <span className="srp__date" aria-hidden="true">
          <span className="srp__date-m">{month}</span>
          <span className="srp__date-n" dir="ltr">{num}</span>
        </span>
      );
    }
    case 'setting':
      return <span className="srp__tile srp__tile--flat"><Glyph d={iconFor('settings')} /></span>;
    case 'action':
      return (
        <span className="srp__tile srp__tile--green">
          <Glyph d={r.action === 'add-camera' ? CAMERA_GLYPH
            : r.action === 'add-child' ? iconFor('people') : iconFor('rooms')} />
        </span>
      );
    case 'page':
      return <span className="srp__tile srp__tile--flat"><Glyph d={pageIcon(r.page)} /></span>;
  }
}
