import { useState } from 'react';
import type { Translate } from '@/app/LanguageContext';
import type { Language } from '@/i18n';
import { kindTone } from '@/app/incidentsView';
import { dayMonth, type SearchResult } from '@/app/searchView';
import { iconFor } from '@/app/navigation';
import type { Camera } from '@/types';
import { CAMERA_GLYPH, Glyph, KindGlyph, cameraUp, initials, pageIcon, stillUrl } from './parts';

/** One typed row of the Ctrl K list: a visual for its kind, the title (and a
 *  small kind chip for people), a subtitle and, for a setting, the value it
 *  holds now. */
export function SearchRow({ result: r, on, id, t, language, stamp, onPick, onHover }: {
  result: SearchResult;
  on: boolean;
  id: string;
  t: Translate;
  language: Language;
  stamp: number;
  onPick: () => void;
  onHover: () => void;
}) {
  const chip = r.kind === 'staff' ? t('v2.search.kindStaff')
    : r.kind === 'child' ? t('v2.search.kindChild')
      : r.kind === 'adult' ? t('v2.search.kindAdult') : null;
  return (
    <div
      id={id}
      role="option"
      aria-selected={on}
      className={`sr__row${on ? ' sr__row--on' : ''}`}
      onMouseMove={onHover}
      onClick={onPick}
    >
      <Visual r={r} language={language} stamp={stamp} />
      <span className="sr__text">
        <span className="sr__line">
          <span className="sr__title" dir="auto">{r.title}</span>
          {chip && <span className="sr__kind">{chip}</span>}
        </span>
        {r.subtitle && <span className="sr__ctx" dir="auto">{r.subtitle}</span>}
      </span>
      {r.chip && <span className="sr__value" dir="auto" title={r.chip}>{r.chip}</span>}
      {on && <span className="sr__enter" dir="ltr" aria-hidden="true">↵</span>}
    </div>
  );
}

function Visual({ r, language, stamp }: { r: SearchResult; language: Language; stamp: number }) {
  switch (r.kind) {
    case 'camera': return <CameraThumb camera={r.camera} stamp={stamp} />;
    case 'room':
      return <span className="sr__tile sr__tile--room"><Glyph d={iconFor('rooms')} /></span>;
    case 'staff': case 'child': case 'adult':
      return <span className="sr__avatar" aria-hidden="true">{initials(r.title, language)}</span>;
    case 'incident': {
      const tone = kindTone(r.incident.kind);
      return (
        <span className={`sr__tile sr__tile--${tone === 'bad' ? 'bad' : tone === 'warn' ? 'warn' : 'flat'}`}>
          <KindGlyph kind={r.incident.kind} />
        </span>
      );
    }
    case 'report':
      return (
        <span className="sr__doc" aria-hidden="true">
          <i className="sr__doc-bar" />
          {r.report === 'weekly'
            ? <span className="sr__doc-bars"><i /><i /><i /><i /><i /></span>
            : <><i className="sr__doc-line" /><i className="sr__doc-line" /><i className="sr__doc-line" /></>}
        </span>
      );
    case 'day': {
      const month = dayMonth(r.from, language).split(' ').slice(1).join(' ');
      const num = r.from === r.to ? String(Number(r.from.slice(8)))
        : `${Number(r.from.slice(8))}–${Number(r.to.slice(8))}`;
      return (
        <span className="sr__date" aria-hidden="true">
          <span className="sr__date-m">{month}</span>
          <span className={`sr__date-n${r.from === r.to ? '' : ' sr__date-n--range'}`} dir="ltr">{num}</span>
        </span>
      );
    }
    case 'setting':
      return <span className="sr__tile sr__tile--flat"><Glyph d={iconFor('settings')} /></span>;
    case 'action':
      return (
        <span className={`sr__tile sr__tile--${r.action === 'roll-call' ? 'red' : 'green'}`}>
          <Glyph d={r.action === 'roll-call' ? iconFor('pickup') : r.action === 'add-camera' ? CAMERA_GLYPH
            : r.action === 'add-child' ? iconFor('people') : iconFor('rooms')} />
        </span>
      );
    case 'page':
      return <span className="sr__tile sr__tile--flat"><Glyph d={pageIcon(r.page)} /></span>;
  }
}

function CameraThumb({ camera, stamp }: { camera: Camera; stamp: number }) {
  const [broken, setBroken] = useState(false);
  const url = stillUrl(camera, stamp, 160);
  const up = cameraUp(camera);
  return (
    <span className="sr__cam" aria-hidden="true">
      {url && up && !broken
        ? <img src={url} alt="" loading="lazy" onError={() => setBroken(true)} />
        : <Glyph d={CAMERA_GLYPH} size={18} />}
      <i className={`sr__dot${up ? '' : ' sr__dot--off'}`} />
    </span>
  );
}
