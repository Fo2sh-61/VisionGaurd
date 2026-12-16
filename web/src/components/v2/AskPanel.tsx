/** Ask VisionGuard: the chat panel docked on the right of Home.
 *
 *  Answers stay in the chat. Each one can carry a button that opens the page
 *  behind it, with the question's filters already applied — the same deep link
 *  the engine returns, never one built here.
 *
 *  **Every sentence is built here from what the engine sent**: the query it
 *  ran, its parameters, its figures and its rows. The engine writes no prose
 *  and neither does the model that read the question. A question it could not
 *  place, or a subsystem that is off, comes back as a note code, worded from
 *  the catalogue like every other note.
 *
 *  The plan (Pro / Free) and the token meter come from the engine
 *  (`/ask/usage`, then from each answer). If the plan cannot be read, no plan
 *  is shown at all: a chip or a meter we cannot vouch for would be invented.
 *
 *  It draws into the shell's right-hand slot, like a DetailPanel, so the page
 *  keeps its own scroll beside it. */

import { useContext, useEffect, useState, type KeyboardEvent } from 'react';
import { createPortal } from 'react-dom';
import { useNavigate } from 'react-router-dom';
import { useAccount } from '@/app/AuthContext';
import { useLicence } from '@/app/LicenceContext';
import { useSite } from '@/app/SiteContext';
import { isConsolePath } from '@/app/navigation';
import { useLanguage, type Translate } from '@/app/LanguageContext';
import {
  type ChatMessage, acceptClosing, refreshUsage, send, upsell, useAskChat,
} from '@/app/askChat';
import {
  BRIEF_QUESTION, askFootNote, askMeter, askStarters, briefKey, clipWindow, pageName, useClip, wordMessage,
} from '@/app/askWords';
import { AskBlocks, LiveLine, useLiveAnswer } from '@/components/AskBlocks';
import { ChatsButton, ChatsSidebar, MemoryNote, MemoryRing } from '@/components/AskChats';
import { Plate } from '@/components/Plate';
import { useNoCameras } from '@/components/NoCamerasYet';
import { DetailSlotContext } from '@/components/v2/DetailPanel';
import type { Language } from '@/i18n';
import { formatCount, formatDuration, formatTime } from '@/services/format';
import type { AttentionItem } from '@/types';
import type * as W from '@/services/wire';

/** Whether the panel is folded to its rail, remembered per browser. Storage
 *  can be missing or throw (private window, blocked site data): then the panel
 *  simply starts open and forgets. */
const FOLD_KEY = 'vg.ask.folded';

function readFolded(): boolean {
  try {
    return window.localStorage.getItem(FOLD_KEY) === '1';
  } catch {
    return false;
  }
}

function saveFolded(folded: boolean) {
  try {
    window.localStorage.setItem(FOLD_KEY, folded ? '1' : '0');
  } catch {
    /* not remembered; the panel still folds */
  }
}


export function AskPanel({ brief, briefReady, briefLine }: {
  /** Home's "Needs your attention" items, newest first. */
  brief: AttentionItem[];
  /** The feed can be vouched for. Otherwise `briefLine` says why not. */
  briefReady: boolean;
  briefLine: string;
}) {
  const { language, t } = useLanguage();
  const account = useAccount();
  const navigate = useNavigate();
  const slot = useContext(DetailSlotContext);
  const chat = useAskChat();
  const { site } = useSite();
  const { runs, askOn } = useLicence();
  const [folded, setFolded] = useState(readFolded);
  const [question, setQuestion] = useState('');
  const [chatsOpen, setChatsOpen] = useState(false);
  const [briefAt, setBriefAt] = useState(() => new Date());
  const isAdmin = account.role === 'admin';
  const firstName = account.name.split(' ')[0];

  useEffect(() => { void refreshUsage(); }, []);
  const briefIds = brief.map((b) => b.id).join('|');
  useEffect(() => { setBriefAt(new Date()); }, [briefIds]);

  const usage = chat.usage;
  const meter = askMeter(usage);
  const { limited, allowance, left, spent, plan } = meter;
  const fmt = (n: number) => formatCount(n, language);

  function ask(text: string, shown?: string) {
    // While an answer is on its way the question waits in the box rather
    // than vanishing.
    if (chat.busy || !text.trim()) return;
    setQuestion('');
    void send(text, shown);
  }

  function onKey(e: KeyboardEvent<HTMLInputElement>) {
    if (e.key === 'Enter') ask(question);
  }

  function fold(next: boolean) {
    setFolded(next);
    saveFolded(next);
  }

  const shownBrief = brief.slice(0, 3);
  // No camera, no all-clear: an empty brief then only means nothing is watched.
  const noCameras = useNoCameras();
  // The suggestions the brief did not already ask, filtered by role and plan.
  const starters = askStarters(shownBrief, isAdmin, runs('vehicles'));

  const empty = chat.messages.length === 0 && !chat.busy;
  const lastBotId = [...chat.messages].reverse().find((m) => m.who === 'bot')?.id;
  // Only the newest live answer keeps updating; older ones say they stopped.
  const lastLiveId = [...chat.messages].reverse().find((m) => m.who === 'bot'
    && m.kind === 'answer' && (m.answer.blocks ?? []).some((b) => b.kind === 'live'))?.id;
  const footNote = askFootNote(plan, allowance, t, language);

  const panel = folded ? (
    <aside className="ask ask--rail" aria-label={t('v2.home.askTitle')}>
      <button
        type="button"
        className="ask__rail"
        title={t('v2.menu.askOpen')}
        aria-label={t('v2.menu.askOpen')}
        onClick={() => fold(false)}
      >
        <span aria-hidden="true" className="vg-orb vg-orb-live" style={{ width: 30, height: 30 }} />
        <span className="ask__raillabel">{t('v2.menu.askShort')}</span>
      </button>
    </aside>
  ) : (
    <aside className="ask" aria-label={t('v2.home.askTitle')}>
      <div className="ask__card">
        <ChatsSidebar open={chatsOpen} onClose={() => setChatsOpen(false)}
          t={t} lang={language} cls="ask" />
        <div className="ask__head">
          <span aria-hidden="true" className="vg-orb vg-orb-live" style={{ width: 24, height: 24 }} />
          <span className="ask__title">{t('v2.home.askTitle')}</span>
          {plan && (
            <span
              className={`ask__plan ask__plan--${plan}`}
              title={plan === 'limited'
                ? t('v2.home.askNoteL', { m: fmt(allowance) }) : t('v2.home.askPremiumT')}
            >
              {t(plan === 'limited' ? 'v2.home.askLimited' : 'v2.home.askPremium')}
            </span>
          )}
          <span style={{ flex: 1 }} />
          {/* Past chats (spec 031 part 3, 22 Nov 2026). New chat lives in the
              sidebar: on 17 Nov a bare New chat button only cleared the
              screen; now the chat before it is kept and can be reopened. */}
          <ChatsButton open={chatsOpen} onToggle={() => setChatsOpen((o) => !o)} t={t} cls="ask" />
          <button
            type="button"
            className="ask__new ask__fold"
            title={t('v2.menu.askHide')}
            aria-label={t('v2.menu.askHide')}
            onClick={() => fold(true)}
          >
            <svg className="vg-chev" aria-hidden="true" width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
              <rect x="3" y="4" width="18" height="16" rx="2" />
              <path d="M15 4v16M9 10l2 2-2 2" />
            </svg>
          </button>
        </div>

        {/* column-reverse keeps the newest message in view */}
        <div className="ask__log" role="log" aria-live="polite">
          <div className={`ask__thread${empty ? ' ask__thread--empty' : ''}`}>
            {empty && (
              <>
                <div className="ask__hero">
                  <span aria-hidden="true" className="vg-orb vg-orb-lg vg-orb-live" style={{ width: 46, height: 46 }} />
                  <div className="ask__hello vg-grad">{t('v2.home.askHeroT', { name: firstName })}</div>
                  <div className="ask__heroq">{t('v2.home.askHeroQ')}</div>
                  <div className="ask__heros">{t('v2.home.askHeroS')}</div>
                </div>

                <div className="ask__brief">
                  <div className="ask__briefhead">
                    <span>{t(briefKey(briefAt.getHours()))}</span>
                    <span>
                      {formatTime({
                        utc: briefAt.toISOString(),
                        tzOffsetMinutes: site?.tzOffsetMinutes ?? -briefAt.getTimezoneOffset(),
                      }, language)}
                    </span>
                  </div>
                  {!briefReady ? (
                    <div className="ask__briefrow ask__briefrow--static">{briefLine}</div>
                  ) : shownBrief.length === 0 && noCameras ? (
                    <div className="ask__briefrow ask__briefrow--static">{t('v2.setup.noCamTitle')}</div>
                  ) : shownBrief.length === 0 ? (
                    <div className="ask__briefrow ask__briefrow--static">
                      <span className="ask__dot" style={{ background: 'var(--ac)' }} />
                      {t('v2.home.askBriefCalm')}
                    </div>
                  ) : shownBrief.map((item) => {
                    const q = BRIEF_QUESTION[item.to];
                    const dot = item.tone === 'bad' ? 'var(--rd)'
                      : item.tone === 'warn' ? 'var(--am)' : 'var(--ac)';
                    return (
                      <button
                        type="button"
                        key={item.id}
                        className="ask__briefrow vg-brief"
                        disabled={chat.busy || (Boolean(q) && spent)}
                        onClick={() => (q ? ask(t(q)) : navigate(item.link, { state: { autoRun: true } }))}
                      >
                        <span className="ask__dot" style={{ background: dot }} />
                        <span className="ask__brieftext">
                          {item.said ? `${item.title}: ${item.said}` : item.title}
                          {item.time ? ` · ${item.time}` : ''}
                        </span>
                        <Chevron />
                      </button>
                    );
                  })}
                </div>

                <div className="ask__starters">
                  {starters.map((q) => (
                    <button
                      type="button"
                      key={q}
                      className="ask__starter"
                      disabled={chat.busy || spent}
                      onClick={() => ask(t(q))}
                    >
                      <span>{t(q)}</span>
                      <Chevron />
                    </button>
                  ))}
                </div>
              </>
            )}

            {chat.messages.map((m) => (
              <Message
                key={m.id}
                message={m}
                t={t}
                language={language}
                allowance={allowance}
                onOpen={(to) => navigate(to, { state: { autoRun: true } })}
                // Only the newest answer's closing question is still open.
                onYes={m.id === lastBotId && !chat.busy && !spent
                  ? () => acceptClosing(t('v2.home.askYes')) : null}
                // A tapped choice is the guard's next message.
                onAsk={m.id === lastBotId && !chat.busy && !spent
                  ? (text) => ask(text) : null}
                live={m.id === lastLiveId}
              />
            ))}

            {chat.busy && (
              <div className="ask__typing" aria-label={t('v2.home.askThinking')}>
                <span aria-hidden="true" className="vg-orb vg-orb-busy vg-orb-live" style={{ width: 22, height: 22 }} />
                <span className="vg-shimmer">{t('v2.home.askThinking')}…</span>
              </div>
            )}
          </div>
        </div>

        <div className="ask__foot">
          {limited && (
            <div className="ask__meter" title={footNote}>
              <span>{t('v2.home.askAllowance')}</span>
              <span
                className="ask__bar"
                role="meter"
                aria-valuemin={0}
                aria-valuemax={allowance}
                aria-valuenow={left}
                aria-label={t('v2.home.askLeft', { n: fmt(left), m: fmt(allowance) })}
              >
                <i
                  style={{
                    width: `${Math.round((left / allowance) * 100)}%`,
                    background: meter.low ? 'var(--am)' : 'var(--ac)',
                  }}
                />
              </span>
              <span className="ask__left">{t('v2.home.askLeft', { n: fmt(left), m: fmt(allowance) })}</span>
            </div>
          )}
          {meter.countedInMemory && (
            <div className="ask__memory" role="status">{t('v2.home.askMemory')}</div>
          )}

          {spent ? (
            <div className="ask__out">
              <span>
                <b>{t('v2.home.askOutT', { m: fmt(allowance) })}</b>
                <small>{t('v2.home.askOutS')}</small>
              </span>
              {/* IT is never offered buying (spec 029, SC-003). */}
              {isAdmin && (<button type="button" onClick={upsell}>{t('v2.home.askUpgrade')}</button>)}
            </div>
          ) : (
            <>
            <MemoryNote messages={chat.messages} t={t} cls="ask" />
            <div className="ask__box vg-ask-box">
              <MemoryRing messages={chat.messages} t={t} lang={language} cls="ask" />
              <input
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                onKeyDown={onKey}
                placeholder={t('v2.home.askPh')}
                aria-label={t('v2.home.askTitle')}
              />
              <button
                type="button"
                className={`ask__send${question.trim() ? ' ask__send--on' : ''}`}
                title={t('v2.home.askSend')}
                aria-label={t('v2.home.askSend')}
                disabled={chat.busy}
                onClick={() => ask(question)}
              >
                <svg aria-hidden="true" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round">
                  <path d="M12 19V5M5.5 11.5L12 5l6.5 6.5" />
                </svg>
              </button>
            </div>
            </>
          )}
          <div className="ask__note">{footNote}</div>
        </div>
      </div>
    </aside>
  );

  // The owner switched Ask off in the developer app: no entry point at all.
  if (!askOn) return null;
  return slot ? createPortal(panel, slot) : panel;
}

function Chevron() {
  return (
    <svg className="vg-chev" aria-hidden="true" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M9 6l6 6-6 6" />
    </svg>
  );
}

function Message({ message, t, language, allowance, onOpen, onYes, onAsk, live }: {
  message: ChatMessage;
  t: Translate;
  language: Language;
  allowance: number;
  onOpen: (to: string) => void;
  /** Accept the closing question. Null once a newer answer has replaced it. */
  onYes: (() => void) | null;
  /** Send a tapped choice. Null once a newer answer has replaced this one. */
  onAsk: ((text: string) => void) | null;
  /** This is the newest live answer: keep its figures updating. */
  live: boolean;
}) {
  // Before any early return: a hook must run on every render.
  const liveNow = useLiveAnswer(
    message.who === 'bot' && message.kind === 'answer' ? message.answer : null, live);

  if (message.who === 'me') {
    return <div className="ask__me vg-msg">{message.text}</div>;
  }

  const shown = message.kind === 'answer' && liveNow.answer
    ? { ...message, answer: liveNow.answer } : message;
  const w = wordMessage(shown, t, language, allowance);
  if (!w) return null;

  const page = w.open ? pageName(w.open, t) : null;

  return (
    <div className="ask__bot vg-msg">
      <span aria-hidden="true" className="vg-orb" style={{ width: 22, height: 22 }} />
      <div className="ask__body">
        <div>{w.text}</div>
        {w.plate && <div><Plate display={w.plate} compact latin /></div>}
        {w.stats.length > 0 && (
          <div className="ask__stats" style={{ gridTemplateColumns: `repeat(${w.stats.length}, minmax(0, 1fr))` }}>
            {w.stats.map((s) => (
              <div className="vg-stat" key={`${s.l}${s.n}`}>
                <b style={{ color: s.tone }}>{s.n}</b>
                <span>{s.l}</span>
              </div>
            ))}
          </div>
        )}
        {w.rows.length > 0 && (
          <div className="ask__rows">
            {w.rows.map((r, i) => (
              // Two rows can share a label (one camera seen twice); the index
              // keeps them apart.
              // eslint-disable-next-line react/no-array-index-key
              <div className="vg-row ask__row" key={`${r.k}${i}`}>
                <span>{r.k}</span>
                <span>{r.v}</span>
                {r.clip && <RowClip clip={r.clip} t={t} />}
              </div>
            ))}
          </div>
        )}
        {w.more > 0 && (
          <div className="ask__more">{t('v2.home.askMore', { n: formatCount(w.more, language) })}</div>
        )}
        <AskBlocks blocks={w.blocks.filter((b) => b.kind === 'chart' || b.kind === 'table')}
          t={t} lang={language} cls="ask" onAsk={onAsk} />
        <LiveLine at={liveNow.at} stopped={liveNow.stopped} writtenAt={liveNow.writtenAt}
          t={t} lang={language} cls="ask" />
        {w.note && <div className="ask__more">{w.note}</div>}
        {w.spans.map((span) => (
          <FullVideo key={`${span.cameraId}${span.start.utc}`} span={span} t={t} language={language} />
        ))}
        {/* No button for a page this console does not have. */}
        {w.open && isConsolePath(w.open) && (
          <button type="button" className="ask__openbtn" onClick={() => onOpen(w.open!)}>
            {page ? t('v2.home.askOpenIn', { screen: page }) : t('v2.home.askOpen')}
          </button>
        )}
        {w.say && (
          <div className="ask__say">
            <span>{w.say}</span>
            {w.yes && onYes && (
              <button type="button" className="ask__yes" onClick={onYes}>
                {t('v2.home.askYes')}
              </button>
            )}
          </div>
        )}
        {/* The model's reply ends on its own question (spec 031): "Yes"
            answers that one. */}
        {!w.say && w.yes && onYes && (
          <div className="ask__say">
            <button type="button" className="ask__yes" onClick={onYes}>
              {t('v2.home.askYes')}
            </button>
          </div>
        )}
        {/* Choice buttons and next questions come last: they are what the
            guard does next. */}
        <AskBlocks blocks={w.blocks.filter((b) => b.kind === 'choices' || b.kind === 'suggestions')}
          t={t} lang={language} cls="ask" onAsk={onAsk} />
      </div>
    </div>
  );
}


/** Plays the pieces of a clip one after another, as they arrive. */
function Pieces({ urls }: { urls: string[] }) {
  const [index, setIndex] = useState(0);
  if (urls.length === 0) return null;
  const shown = Math.min(index, urls.length - 1);
  return (
    <video
      className="ask__video"
      src={urls[shown]}
      controls
      autoPlay
      muted
      playsInline
      onEnded={() => { if (shown + 1 < urls.length) setIndex(shown + 1); }}
    />
  );
}

/** The 10 seconds of recorded video around one row's moment. */
function RowClip({ clip: { cameraId, at }, t }: {
  clip: { cameraId: string; at: W.Instant };
  t: Translate;
}) {
  const { clip, fetchSpan } = useClip();
  const { start, end } = clipWindow(at);

  if (clip.at === 'idle') {
    return (
      <button
        type="button"
        className="ask__clipbtn"
        title={t('v2.home.askClipT')}
        onClick={() => { void fetchSpan(cameraId, start, end); }}
      >
        ▶ {t('v2.home.askClip')}
      </button>
    );
  }
  if (clip.at === 'failed') {
    return <div className="ask__clipnote">{t('v2.home.askClipNone', { reason: clip.reason })}</div>;
  }
  const urls = clip.job?.chunkUrls ?? [];
  return urls.length > 0
    ? <Pieces urls={urls} />
    : <div className="ask__clipnote vg-shimmer">{t('v2.home.askClipWait')}</div>;
}

/** The whole asked range as one long video: what it is, how long preparing
 *  it takes (measured, or said to be unknown), and its pieces as they land. */
function FullVideo({ span, t, language }: { span: W.AskSpan; t: Translate; language: Language }) {
  const { clip, fetchSpan } = useClip();
  const label = t('v2.home.askFull', {
    camera: span.camera,
    from: formatTime(span.start, language),
    to: formatTime(span.end, language),
    length: formatDuration(span.seconds, language),
  });
  const eta = span.estimateSeconds === null || span.estimateSeconds === undefined
    ? t('v2.home.askFullEtaUnknown')
    : t('v2.home.askFullEta', { eta: formatDuration(Math.max(1, span.estimateSeconds), language) });

  if (clip.at === 'idle') {
    return (
      <button
        type="button"
        className="ask__full"
        onClick={() => { void fetchSpan(span.cameraId, span.start.utc, span.end.utc); }}
      >
        <span>▶ {label}</span>
        <small>{eta}</small>
      </button>
    );
  }
  if (clip.at === 'failed') {
    return <div className="ask__clipnote">{t('v2.home.askClipNone', { reason: clip.reason })}</div>;
  }
  const job = clip.job;
  return (
    <div className="ask__fullbox">
      <div className="ask__clipnote">
        {label}
        {job && ` · ${t('v2.home.askFullProgress', {
          done: formatCount(job.chunksReady, language),
          total: formatCount(job.chunksTotal, language),
        })}`}
        {job && job.chunksMissing > 0
          && ` · ${t('v2.home.askFullGaps', { n: formatCount(job.chunksMissing, language) })}`}
      </div>
      {job && job.chunkUrls.length > 0
        ? <Pieces urls={job.chunkUrls} />
        : <div className="ask__clipnote vg-shimmer">{t('v2.home.askClipWait')}</div>}
    </div>
  );
}
