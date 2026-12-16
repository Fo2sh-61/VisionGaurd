import { alertSound, chime } from '@/app/devicePrefs';
import { useEffect, useRef, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { useLanguage, useT } from '@/app/LanguageContext';
import { useAlertFeed } from '@/app/useAlertFeed';
import { useReportNotice } from '@/app/useReportNotice';
import { dailyLink, hhmm, weeklyLink } from '@/app/reportView';
import { formatCount, formatShortDate } from '@/services/format';
import type { AttentionItem } from '@/types';
import { toneColors } from './ui';

/** The alert bell, top right of every console page: the design's popover.
 *
 *  A header with "Alerts" and a "Mark all read" button; each row a coloured
 *  dot, the title, the time, and one line of what happened. The whole row opens
 *  the thing itself - the zone scene, the gate pass, the dark camera.
 *
 *  **The red number is what is new since this person last looked** (owner's
 *  choice, 11 Sep 2026), and "Mark all read" is what clears it: opening the
 *  list does not. Nothing still open is hidden by that - the list keeps every
 *  open item. Acknowledging stays on Home and on the pages, where it is
 *  audited; the bell only lists and opens.
 *
 *  What the bell knows lives in `app/useAlertFeed.ts`, shared with the phone
 *  (spec 015) so both apps count the same things. This file is only the
 *  console's way of drawing it: a button and a popover. */

/** The design's bell, 24x24, stroked. */
const BELL = 'M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9 M10.3 21a1.94 1.94 0 0 0 3.4 0';

export function AlertBell() {
  const t = useT();
  const { language } = useLanguage();
  const navigate = useNavigate();
  const { key: visit } = useLocation();
  // The "report ready" row (Manager only): the newest final report, and whether
  // it has been opened on this browser.
  const report = useReportNotice();

  const [open, setOpen] = useState(false);
  // Opening does not count as having looked: `open` stays false for the feed so
  // that only "Mark all read" clears the number.
  const {
    feed, line, capability, items, unread, marker, label, rings, opened,
  } = useAlertFeed(false);
  const root = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);

  // A chime when the number of unread alerts goes UP, if this device has
  // sound on (Settings › Appearance). Not on the first reading, which is
  // what was already waiting when the page opened.
  const lastUnread = useRef<number | null>(null);
  useEffect(() => {
    if (lastUnread.current !== null && unread.length > lastUnread.current && alertSound()) chime();
    lastUnread.current = unread.length;
  }, [unread.length]);

  // Leaving the page closes the list: it opened over the page it was on.
  useEffect(() => setOpen(false), [visit]);

  useEffect(() => {
    if (!open) return;
    const onPointer = (event: PointerEvent) => {
      if (!root.current?.contains(event.target as Node)) setOpen(false);
    };
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== 'Escape') return;
      setOpen(false);
      button.current?.focus();
    };
    document.addEventListener('pointerdown', onPointer);
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('pointerdown', onPointer);
      document.removeEventListener('keydown', onKey);
    };
  }, [open]);

  function go(item: AttentionItem) {
    setOpen(false);
    navigate(item.link, { state: { autoRun: true } });
  }

  function openReport() {
    const item = report.item;
    if (!item) return;
    setOpen(false);
    navigate(item.kind === 'daily' ? dailyLink(item.dateFrom) : weeklyLink(item.dateFrom));
  }

  function seeAll() {
    setOpen(false);
    navigate('/incidents');
  }

  return (
    <div ref={root} className="bell vg-bell">
      <button
        ref={button}
        type="button"
        className="bell__button"
        aria-expanded={open}
        aria-haspopup="dialog"
        aria-label={label}
        title={line.title}
        onClick={() => setOpen((v) => !v)}
      >
        <svg
          key={rings}
          className={rings > 0 ? 'bell__icon bell__icon--ring' : 'bell__icon'}
          width="17"
          height="17"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="2"
          strokeLinecap="round"
          aria-hidden="true"
        >
          <path d={BELL} />
        </svg>
        {marker && (
          <span
            className="bell__marker"
            style={{ background: marker.text === '!' ? marker.color : 'var(--rd)' }}
          >
            {marker.text}
          </span>
        )}
        {!marker && feed === 'ready' && report.unseen && (
          <span className="bell__marker" style={{ background: 'var(--ac)' }}>
            {formatCount(1, language)}
          </span>
        )}
      </button>
      {/* Says a new arrival out loud; the number alone is silent. */}
      <span className="bell__live" role="status">
        {feed === 'ready' && unread.length > 0 ? label : ''}
      </span>

      {open && (
        <div className="bell__panel" role="dialog" aria-label={t('bell.title')}>
          <div className="bell__head">
            <span className="bell__title">{t('bell.title')}</span>
            <button
              type="button"
              className="bell__markread"
              onClick={opened}
              disabled={!(feed === 'ready' && unread.length > 0)}
            >
              {t('v2.shell.markRead')}
            </button>
          </div>

          {report.item && (
            <button type="button" className="bell__item bell__item--report" onClick={openReport}>
              <span className="bell__dot" style={{ background: report.unseen ? 'var(--ac)' : 'var(--tx3)' }} />
              <span className="bell__body">
                <span className="bell__row">
                  <span className="bell__item-title">
                    {report.item.kind === 'daily'
                      ? t('v2.report.bellDaily', { d: formatShortDate(report.item.dateFrom, language) })
                      : t('v2.report.bellWeekly', {
                        a: formatShortDate(report.item.dateFrom, language),
                        b: formatShortDate(report.item.dateTo, language),
                      })}
                  </span>
                  {report.item.readyAt && <span className="bell__time">{hhmm(report.item.readyAt)}</span>}
                </span>
                <span className="bell__item-sub">
                  {report.unseen ? `${t('v2.report.bellNew')} · ` : ''}{t('v2.report.bellOpen')}
                </span>
              </span>
            </button>
          )}

          {/* What the bell cannot know is said in words, never as an empty
              list that would read as an all-clear. */}
          {feed !== 'ready' && (
            <div className="bell__note">
              <div className="bell__status" style={{ color: line.color }}>
                {line.glyph && (
                  <span className="glyph" style={{ background: line.color }}>{line.glyph}</span>
                )}
                {line.title}
              </div>
              {feed === 'off' && (
                <>
                  <div className="bell__lead">{t('bell.offLead')}</div>
                  {/* The engine's own reason, in full: a list that is not
                      running must say why, not only on hover. */}
                  {capability?.reason && <div className="bell__reason">{capability.reason}</div>}
                </>
              )}
            </div>
          )}

          {feed === 'ready' && items.length === 0 && (
            <div className="bell__note">
              <div className="bell__status" style={{ color: line.color }}>
                {line.glyph && (
                  <span className="glyph" style={{ background: line.color }}>{line.glyph}</span>
                )}
                {line.title}
              </div>
            </div>
          )}

          {feed === 'ready' && capability?.state === 'demo' && (
            <div className="bell__note bell__lead">{t('state.demoData')}</div>
          )}

          {items.length > 0 && (
            <div className="bell__list">
              {items.map((item) => (
                <button
                  key={item.id}
                  type="button"
                  className="bell__item"
                  onClick={() => go(item)}
                >
                  <span className="bell__dot" style={{ background: toneColors[item.tone].fg }} />
                  <span className="bell__body">
                    <span className="bell__row">
                      <span className="bell__item-title">{item.title}</span>
                      {item.time && <span className="bell__time">{item.time}</span>}
                    </span>
                    {(item.said ?? item.sub) && (
                      <span className="bell__item-sub">{item.said ?? item.sub}</span>
                    )}
                  </span>
                </button>
              ))}
            </div>
          )}

          {/* The page lists everything the bell lists and more, so this is
              always offered, whatever state the feed is in. */}
          <button type="button" className="bell__all" onClick={seeAll}>
            {t('v2.incidents.bellAll')}
          </button>
        </div>
      )}
    </div>
  );
}
