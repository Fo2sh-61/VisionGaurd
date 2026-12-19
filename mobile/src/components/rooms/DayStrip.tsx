import '@/styles/nursery/rooms.css';
import { useLanguage, useT } from '@/app/LanguageContext';
import { dayBars, daySpan, segmentOffset, type BarKind } from '@/app/roomsView';
import { formatTime } from '@/services/format';
import type { Room } from '@/types';
import type { MessageKey } from '@/i18n';

const WORD: Record<BarKind, MessageKey> = {
  withTeacher: 'v2.rooms.legWith',
  alone: 'v2.rooms.legAlone',
  cantConfirm: 'v2.rooms.legCant',
  noOneSeen: 'v2.rooms.legNoOne',
  notWatched: 'v2.rooms.legNotWatched',
  later: 'v2.rooms.tipLater',
  none: 'v2.rooms.tipNone',
};

/** "07:30" - a clock, Latin digits, at the site's offset. */
const clock = (ms: number, offset: number): string => {
  const d = new Date(ms + offset * 60_000);
  return `${String(d.getUTCHours()).padStart(2, '0')}:${String(d.getUTCMinutes()).padStart(2, '0')}`;
};

/** Today inside the room's watched hours, drawn left to right whatever the
 *  language. Not watched is hatched; no one seen is plain grey; time after now
 *  is empty. Hover says what each stretch was and when. */
export function DayStrip({ room, hours, nowMs, tall, ticks, hint }: {
  room: Room;
  hours: { from: string; to: string } | null;
  nowMs: number;
  tall?: boolean;
  /** Draw the hour labels above the strip (the panel). */
  ticks?: boolean;
  /** A last line on the hover text, e.g. what a click does. */
  hint?: string;
}) {
  const t = useT();
  const { language } = useLanguage();
  const span = daySpan(room, hours, nowMs);
  const bars = dayBars(room, span, nowMs);
  const offset = span?.offset ?? segmentOffset(room);
  const at = (ms: number) => formatTime({ utc: new Date(ms).toISOString(), tzOffsetMinutes: offset }, language);

  // Labels: both ends, and the even hours between them that are not crowded.
  const labels: { at: number; text: string }[] = [];
  if (ticks && span) {
    const total = span.end - span.start;
    labels.push({ at: 0, text: clock(span.start, offset) });
    const firstHour = Math.ceil((span.start + offset * 60_000) / 3_600_000);
    for (let h = firstHour; h * 3_600_000 - offset * 60_000 < span.end; h += 1) {
      const ms = h * 3_600_000 - offset * 60_000;
      const f = (ms - span.start) / total;
      if (h % 2 === 0 && f > 0.1 && f < 0.9) labels.push({ at: f, text: clock(ms, offset) });
    }
    labels.push({ at: 1, text: clock(span.end, offset) });
  }

  return (
    <div dir="ltr">
      {labels.length > 0 && (
        <div className="rm__ticks" aria-hidden="true">
          {labels.map((l) => <span key={l.at} style={{ left: `${l.at * 100}%` }}>{l.text}</span>)}
        </div>
      )}
      <div className={`rm__strip${tall ? ' rm__strip--tall' : ''}`} role="img"
        aria-label={t('v2.rooms.todayFor', { name: room.name })}>
        {bars.map((b) => (
          <span key={`${b.kind}-${b.fromMs}`} className={`rm__bar rm__bar--${b.kind}`}
            style={{ left: `${b.left * 100}%`, width: `${Math.max(b.width * 100, b.kind === 'alone' ? 0.6 : 0)}%` }}
            title={(b.kind === 'later' || b.kind === 'none'
              ? t(WORD[b.kind])
              : `${t(WORD[b.kind])} · ${at(b.fromMs)}–${at(b.toMs)}`) + (hint ? `\n${hint}` : '')} />
        ))}
      </div>
    </div>
  );
}

/** The colours of the strip, named: the legend under it. */
export function DayLegend() {
  const t = useT();
  const kinds: BarKind[] = ['withTeacher', 'alone', 'cantConfirm', 'noOneSeen', 'notWatched'];
  return (
    <div className="rm__legend rm__legend--panel">
      {kinds.map((k) => (
        <span key={k}><i className={`rm__sw rm__sw--${k}`} />{t(WORD[k])}</span>
      ))}
    </div>
  );
}
