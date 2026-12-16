import type { ReactNode } from 'react';
import { useLanguage, useT } from '@/app/LanguageContext';
import { reasonText } from '@/app/insightsView';
import { formatCount } from '@/services/format';
import type { Block } from '@/services/wire';

/** The small parts both reports draw with. Plain HTML and SVG that print: a
 *  sheet is paper, so colours are fixed in `report.css`, never the theme's. */

export type ChipTone = 'good' | 'warn' | 'bad' | 'neutral';

export function RChip({ tone, children }: { tone: ChipTone; children: ReactNode }) {
  return <span className={`rp__chip rp__chip--${tone}`}>{children}</span>;
}

/** A numbered section heading with its lead. */
export function Sec({ n, title, lead, children }: {
  n?: number; title: string; lead?: string; children: ReactNode;
}) {
  return (
    <section className="rp__sec" aria-label={title}>
      <h3 className="rp__h">
        {n !== undefined && <span className="rp__num">{n}</span>}
        {title}
        {lead && <small>{lead}</small>}
      </h3>
      {children}
    </section>
  );
}

/** What a section says when its source is off or has no records: the reason,
 *  in words, never an empty table that would read as "none". */
export function Off({ block }: { block: Pick<Block, 'state' | 'reason' | 'reasonParams'> }) {
  const t = useT();
  const { language } = useLanguage();
  const why = reasonText(t, block.reason, block.reasonParams, language) ?? t('v2.report.noDataYet');
  return (
    <p className="rp__off" role="status">
      {block.state === 'unavailable' ? t('v2.report.unavailable', { why }) : why}
    </p>
  );
}

/** A small tile: a number and what it counts. */
export function Tile({ value, label, tone }: { value: string; label: string; tone?: ChipTone }) {
  return (
    <div className="rp__tile">
      <b className={tone ? `rp__tone--${tone}` : undefined}>{value}</b>
      <span>{label}</span>
    </div>
  );
}

/** A table of words. `head` and each row are already formatted. A cell may be
 *  a node (a chip); a row may carry a tone class for its total line. */
export function RTable({ head, rows, foot, widths }: {
  head: string[];
  rows: ReactNode[][];
  foot?: ReactNode[];
  widths?: string[];
}) {
  return (
    <table className="rp__table">
      {widths && (
        <colgroup>{widths.map((w, i) => <col key={i} style={{ width: w }} />)}</colgroup>
      )}
      <thead>
        <tr>{head.map((h, i) => <th key={i} scope="col">{h}</th>)}</tr>
      </thead>
      <tbody>
        {rows.map((r, i) => (
          <tr key={i}>{r.map((c, j) => <td key={j}>{c}</td>)}</tr>
        ))}
      </tbody>
      {foot && (
        <tfoot>
          <tr>{foot.map((c, j) => <td key={j}>{c}</td>)}</tr>
        </tfoot>
      )}
    </table>
  );
}

/** Tiny vertical bars, one per value. `null` is a hatched empty slot: not
 *  recorded is not zero. The last bar can be marked as "this one". */
export function MiniBars({ values, labels, tone = 'ac', height = 34, mark, format }: {
  values: (number | null)[];
  labels?: string[];
  tone?: 'ac' | 'rd' | 'am';
  height?: number;
  /** Index drawn darker (today). */
  mark?: number;
  /** Text for a tooltip value; the plain number when absent. */
  format?: (v: number) => string;
}) {
  const { language } = useLanguage();
  const present = values.filter((v): v is number => v !== null);
  const max = present.length ? Math.max(...present, 0.0001) : 1;
  return (
    <div className="rp__bars" style={{ height }} role="img"
      aria-label={values.map((v, i) => `${labels?.[i] ?? ''} ${v === null ? '' : formatCount(v, language)}`).join(', ')}>
      {values.map((v, i) => (
        <span key={i} className="rp__barcol" title={`${labels?.[i] ?? ''} ${v === null ? '' : (format ? format(v) : formatCount(v, language))}`.trim()}>
          {v === null
            ? <i className="rp__bar rp__bar--none" style={{ height: '100%' }} />
            : <i className={`rp__bar rp__bar--${tone}${mark === i ? ' rp__bar--mark' : ''}`}
              style={{ height: `${Math.max(4, (v / max) * 100)}%` }} />}
        </span>
      ))}
    </div>
  );
}

/** Bar labels, in the same columns as `MiniBars`. */
export function BarLabels({ labels }: { labels: string[] }) {
  return (
    <div className="rp__barlabels">
      {labels.map((l, i) => <span key={i}>{l}</span>)}
    </div>
  );
}

/** A bigger chart: columns with the value on top and a label below. */
export function ColumnChart({ values, labels, tone = 'ac' }: {
  values: (number | null)[]; labels: string[]; tone?: 'ac' | 'rd' | 'am';
}) {
  const { language } = useLanguage();
  const present = values.filter((v): v is number => v !== null);
  const max = present.length ? Math.max(...present, 1) : 1;
  return (
    <div className="rp__cols">
      {values.map((v, i) => (
        <div key={i} className="rp__col">
          <span className="rp__colval">{v === null ? '' : formatCount(v, language)}</span>
          <span className="rp__colbox">
            {v === null
              ? <i className="rp__bar rp__bar--none" style={{ height: '100%' }} />
              : <i className={`rp__bar rp__bar--${tone}`} style={{ height: `${Math.max(3, (v / max) * 100)}%` }} />}
          </span>
          <span className="rp__collabel">{labels[i]}</span>
        </div>
      ))}
    </div>
  );
}

/** A number or "No data"; a real 0 stays 0. */
export function numText(language: Parameters<typeof formatCount>[1], v: number | null, none: string): string {
  return v === null ? none : formatCount(v, language);
}
