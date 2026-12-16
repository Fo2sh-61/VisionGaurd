import { useEffect, useRef, useState, type KeyboardEvent } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { useAccount } from '@/app/AuthContext';
import { useLanguage, type Translate } from '@/app/LanguageContext';
import { useLicence } from '@/app/LicenceContext';
import { useSite } from '@/app/SiteContext';
import { useAlertFeed } from '@/app/useAlertFeed';
import {
  type ChatMessage, acceptClosing, refreshUsage, send, upsell, useAskChat,
} from '@/app/askChat';
import {
  BRIEF_QUESTION, askFootNote, askMeter, askStarters, briefKey, clipWindow, pageName, useClip, wordMessage,
} from '@/app/askWords';
import { AskBlocks, LiveLine, useLiveAnswer } from '@/components/AskBlocks';
import { ChatsButton, ChatsSidebar, MemoryNote, MemoryRing } from '@/components/AskChats';
import { useNoCameras } from '@/components/NoCamerasYet';
import { Plate } from '@/components/Plate';
import type { Language } from '@/i18n';
import { formatCount, formatDuration, formatTime } from '@/services/format';
import type * as W from '@/services/wire';

/** Ask VisionGuard, full screen on the phone (spec 030, P14-FR-920..926).
 *
 *  The console docks Ask beside Home; the phone gives it the whole screen,
 *  with the tab bar hidden and Back to wherever it was opened from. What it
 *  says is the console's, from the shared `askChat` (the conversation, kept
 *  while the app is open, never saved) and `askWords` (how every answer is
 *  worded, the starters, the allowance meter). This file only draws.
 *
 *  Every sentence is built from what the engine sent; the plan badge and the
 *  meter come from `/ask/usage` and each answer, and are left out when they
 *  could not be read. Small talk is never charged and never mentioned. */
export function Ask() {
  const { language, t } = useLanguage();
  const account = useAccount();
  const navigate = useNavigate();
  const { state } = useLocation() as { state: { focus?: boolean } | null };
  const chat = useAskChat();
  const { site } = useSite();
  const { runs } = useLicence();
  const alerts = useAlertFeed(false);
  const [question, setQuestion] = useState('');
  const [chatsOpen, setChatsOpen] = useState(false);
  const [briefAt, setBriefAt] = useState(() => new Date());
  const input = useRef<HTMLInputElement>(null);
  const isAdmin = account.role === 'admin';
  const firstName = account.name.split(' ')[0];

  useEffect(() => { void refreshUsage(); }, []);
  // Opened from Home's card, which looks like a text box: the keyboard comes up.
  useEffect(() => { if (state?.focus) input.current?.focus(); }, [state]);
  const briefIds = alerts.items.map((b) => b.id).join('|');
  useEffect(() => { setBriefAt(new Date()); }, [briefIds]);

  const meter = askMeter(chat.usage);
  const { limited, allowance, left, spent, plan } = meter;
  const fmt = (n: number) => formatCount(n, language);
  const leftLine = t('v2.home.askLeft', { n: fmt(left), m: fmt(allowance) });

  function ask(text: string, shown?: string) {
    // While an answer is on its way the question waits in the box.
    if (chat.busy || !text.trim()) return;
    setQuestion('');
    void send(text, shown);
  }

  function onKey(e: KeyboardEvent<HTMLInputElement>) {
    if (e.key === 'Enter') ask(question);
  }

  const briefReady = alerts.feed === 'ready';
  const shownBrief = alerts.items.slice(0, 3);
  // No camera, no all-clear: an empty brief then only means nothing is watched.
  const noCameras = useNoCameras();
  const starters = askStarters(shownBrief, isAdmin, runs('vehicles'));
  const empty = chat.messages.length === 0 && !chat.busy;
  const lastBotId = [...chat.messages].reverse().find((m) => m.who === 'bot')?.id;
  // Only the newest live answer keeps updating; older ones say they stopped.
  const lastLiveId = [...chat.messages].reverse().find((m) => m.who === 'bot'
    && m.kind === 'answer' && (m.answer.blocks ?? []).some((b) => b.kind === 'live'))?.id;
  const footNote = askFootNote(plan, allowance, t, language);

  return (
    <div className="pask">
      {/* Past chats (spec 031 part 3): a drawer over the chat. */}
      <div className="pask__top">
        <ChatsButton open={chatsOpen} onToggle={() => setChatsOpen((o) => !o)} t={t} cls="pask" />
      </div>
      <ChatsSidebar open={chatsOpen} onClose={() => setChatsOpen(false)}
        t={t} lang={language} cls="pask" />
      {/* column-reverse keeps the newest message in view */}
      <div className={`pask__log${empty ? ' pask__log--empty' : ''}`} role="log" aria-live="polite">
        <div className="pask__thread">
          {empty && (
            <>
              <div className="pask__hero">
                <span aria-hidden="true" className="vg-orb vg-orb-lg vg-orb-live" style={{ width: 46, height: 46 }} />
                <div className="pask__hello vg-grad">{t('v2.home.askHeroT', { name: firstName })}</div>
                <div className="pask__heroq">{t('v2.home.askHeroQ')}</div>
                <div className="pask__heros">{t('v2.home.askHeroS')}</div>
              </div>

              <div className="pask__brief">
                <div className="pask__briefhead">
                  <span>{t(briefKey(briefAt.getHours()))}</span>
                  <span>
                    {formatTime({
                      utc: briefAt.toISOString(),
                      tzOffsetMinutes: site?.tzOffsetMinutes ?? -briefAt.getTimezoneOffset(),
                    }, language)}
                  </span>
                </div>
                {!briefReady ? (
                  <div className="pask__briefrow pask__briefrow--static">{alerts.line.title}</div>
                ) : shownBrief.length === 0 && noCameras ? (
                  <div className="pask__briefrow pask__briefrow--static">{t('v2.setup.noCamTitle')}</div>
                ) : shownBrief.length === 0 ? (
                  <div className="pask__briefrow pask__briefrow--static">
                    <span className="pask__dot" style={{ background: 'var(--ac)' }} />
                    {t('v2.home.askBriefCalm')}
                  </div>
                ) : shownBrief.map((item) => {
                  const q = BRIEF_QUESTION[item.to];
                  const dot = item.tone === 'bad' ? 'var(--rd)' : item.tone === 'warn' ? 'var(--am)' : 'var(--ac)';
                  return (
                    <button
                      type="button"
                      key={item.id}
                      className="pask__briefrow vg-brief"
                      disabled={chat.busy || (Boolean(q) && spent)}
                      onClick={() => (q ? ask(t(q)) : navigate(item.link, { state: { autoRun: true } }))}
                    >
                      <span className="pask__dot" style={{ background: dot }} />
                      <span className="pask__brieftext">
                        {item.said ? `${item.title}: ${item.said}` : item.title}
                        {item.time ? ` · ${item.time}` : ''}
                      </span>
                      <Chevron />
                    </button>
                  );
                })}
              </div>

              <div className="pask__starters">
                {starters.map((q) => (
                  <button
                    type="button"
                    key={q}
                    className="pask__starter"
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
            <div className="pask__typing" aria-label={t('v2.home.askThinking')}>
              <span aria-hidden="true" className="vg-orb vg-orb-busy vg-orb-live" style={{ width: 22, height: 22 }} />
              <span className="vg-shimmer">{t('v2.home.askThinking')}…</span>
            </div>
          )}
        </div>
      </div>

      <div className="pask__foot">
        {limited && (
          <div className="pask__meter" title={footNote}>
            <span>{t('v2.home.askAllowance')}</span>
            <span
              className={meter.low ? 'pmeter__bar pmeter__bar--low' : 'pmeter__bar'}
              role="meter"
              aria-valuemin={0}
              aria-valuemax={allowance}
              aria-valuenow={left}
              aria-label={leftLine}
            >
              <i style={{ width: `${Math.round(meter.share * 100)}%` }} />
            </span>
            <span>{leftLine}</span>
          </div>
        )}
        {meter.countedInMemory && (
          <div className="pask__memory" role="status">{t('v2.home.askMemory')}</div>
        )}

        {spent ? (
          <div className="pask__out">
            <span>
              <b>{t('v2.home.askOutT', { m: fmt(allowance) })}</b>
              <small>{t('v2.home.askOutS')}</small>
            </span>
            {/* IT is never offered buying (spec 029, SC-003). */}
            {isAdmin && <button type="button" onClick={upsell}>{t('v2.home.askUpgrade')}</button>}
          </div>
        ) : (
          <>
          <MemoryNote messages={chat.messages} t={t} cls="pask" />
          <div className="pask__box">
            <MemoryRing messages={chat.messages} t={t} lang={language} cls="pask" />
            <input
              ref={input}
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              onKeyDown={onKey}
              placeholder={t('v2.home.askPh')}
              aria-label={t('v2.home.askTitle')}
              enterKeyHint="send"
            />
            <button
              type="button"
              className={`pask__send${question.trim() ? ' pask__send--on' : ''}`}
              title={t('v2.home.askSend')}
              aria-label={t('v2.home.askSend')}
              disabled={chat.busy}
              onClick={() => ask(question)}
            >
              <svg aria-hidden="true" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round">
                <path d="M12 19V5M5.5 11.5L12 5l6.5 6.5" />
              </svg>
            </button>
          </div>
          </>
        )}
        <div className="pask__note">{footNote}</div>
      </div>
    </div>
  );
}

function Chevron() {
  return (
    <svg className="vg-chev" aria-hidden="true" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" style={{ flex: 'none', color: 'var(--tx3)' }}>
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
    return <div className="pask__me vg-msg">{message.text}</div>;
  }
  const shown = message.kind === 'answer' && liveNow.answer
    ? { ...message, answer: liveNow.answer } : message;
  const w = wordMessage(shown, t, language, allowance);
  if (!w) return null;
  const page = w.open ? pageName(w.open, t) : null;

  return (
    <div className="pask__bot vg-msg">
      <span aria-hidden="true" className="vg-orb" style={{ width: 22, height: 22 }} />
      <div className="pask__body">
        <div>{w.text}</div>
        {w.plate && <div><Plate display={w.plate} compact latin /></div>}
        {w.stats.length > 0 && (
          <div className="pask__stats" style={{ gridTemplateColumns: `repeat(${Math.min(w.stats.length, 3)}, minmax(0, 1fr))` }}>
            {w.stats.map((s) => (
              <div className="vg-stat" key={`${s.l}${s.n}`}>
                <b style={{ color: s.tone }}>{s.n}</b>
                <span>{s.l}</span>
              </div>
            ))}
          </div>
        )}
        {w.rows.length > 0 && (
          <div className="pask__rows">
            {w.rows.map((r, i) => (
              // Two rows can share a label (one camera seen twice).
              // eslint-disable-next-line react/no-array-index-key
              <div className="vg-row pask__row" key={`${r.k}${i}`}>
                <span>{r.k}</span>
                <span>{r.v}</span>
                {r.clip && <RowClip clip={r.clip} t={t} />}
              </div>
            ))}
          </div>
        )}
        {w.more > 0 && <div className="pask__more">{t('v2.home.askMore', { n: formatCount(w.more, language) })}</div>}
        <AskBlocks blocks={w.blocks.filter((b) => b.kind === 'chart' || b.kind === 'table')}
          t={t} lang={language} cls="pask" onAsk={onAsk} />
        <LiveLine at={liveNow.at} stopped={liveNow.stopped} writtenAt={liveNow.writtenAt}
          t={t} lang={language} cls="pask" />
        {w.note && <div className="pask__more">{w.note}</div>}
        {w.spans.map((span) => (
          <FullVideo key={`${span.cameraId}${span.start.utc}`} span={span} t={t} language={language} />
        ))}
        {w.open && (
          <button type="button" className="pask__openbtn" onClick={() => onOpen(w.open!)}>
            {page ? t('v2.home.askOpenIn', { screen: page }) : t('v2.home.askOpen')}
          </button>
        )}
        {w.say && (
          <div className="pask__say">
            <span>{w.say}</span>
            {w.yes && onYes && (
              <button type="button" className="pask__yes" onClick={onYes}>{t('v2.home.askYes')}</button>
            )}
          </div>
        )}
        {/* The model's reply ends on its own question (spec 031): "Yes"
            answers that one. */}
        {!w.say && w.yes && onYes && (
          <div className="pask__say">
            <button type="button" className="pask__yes" onClick={onYes}>{t('v2.home.askYes')}</button>
          </div>
        )}
        {/* Choice buttons and next questions come last: they are what the
            guard does next. */}
        <AskBlocks blocks={w.blocks.filter((b) => b.kind === 'choices' || b.kind === 'suggestions')}
          t={t} lang={language} cls="pask" onAsk={onAsk} />
      </div>
    </div>
  );
}

/** Plays the pieces of a clip one after another, as they arrive. Muted and
 *  inline, so a phone plays it in the chat rather than going full screen. */
function Pieces({ urls }: { urls: string[] }) {
  const [index, setIndex] = useState(0);
  if (urls.length === 0) return null;
  const shown = Math.min(index, urls.length - 1);
  return (
    <video
      className="pask__video"
      src={urls[shown]}
      controls
      autoPlay
      muted
      playsInline
      onEnded={() => { if (shown + 1 < urls.length) setIndex(shown + 1); }}
    />
  );
}

/** The 10 seconds of recorded video around one row's moment, fetched only
 *  when tapped (owner, 16 Nov 2026: clips play in the phone chat too). */
function RowClip({ clip: { cameraId, at }, t }: {
  clip: { cameraId: string; at: W.Instant };
  t: Translate;
}) {
  const { clip, fetchSpan } = useClip();
  const { start, end } = clipWindow(at);

  if (clip.at === 'idle') {
    return (
      <button type="button" className="pask__clipbtn" title={t('v2.home.askClipT')}
        onClick={() => { void fetchSpan(cameraId, start, end); }}>
        ▶ {t('v2.home.askClip')}
      </button>
    );
  }
  if (clip.at === 'failed') {
    return <div className="pask__clipnote">{t('v2.home.askClipNone', { reason: clip.reason })}</div>;
  }
  const urls = clip.job?.chunkUrls ?? [];
  return urls.length > 0
    ? <Pieces urls={urls} />
    : <div className="pask__clipnote vg-shimmer">{t('v2.home.askClipWait')}</div>;
}

/** The whole asked range as one long video, offered - never fetched unasked. */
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
      <button type="button" className="pask__full"
        onClick={() => { void fetchSpan(span.cameraId, span.start.utc, span.end.utc); }}>
        <span>▶ {label}</span>
        <small>{eta}</small>
      </button>
    );
  }
  if (clip.at === 'failed') {
    return <div className="pask__clipnote">{t('v2.home.askClipNone', { reason: clip.reason })}</div>;
  }
  const job = clip.job;
  return (
    <div className="pask__fullbox">
      <div className="pask__clipnote">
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
        : <div className="pask__clipnote vg-shimmer">{t('v2.home.askClipWait')}</div>}
    </div>
  );
}
