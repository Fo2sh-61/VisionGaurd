/** The Ask conversation on Home, kept while the console is open.
 *
 *  Module state rather than component state, because the design keeps the
 *  conversation when somebody leaves Home and comes back. It is not saved
 *  anywhere: a reload starts a new chat, and nothing about a question outlives
 *  the tab except the engine's own audit row.
 *
 *  Only what the engine answered is kept, unworded. The sentences are built at
 *  render, so switching language rewords the whole conversation at once.
 *
 *  **Two replies are read in context** (Mohamed, 16 Nov 2026), because every
 *  answer now ends with a question and a guard answers questions briefly:
 *  - a reply to a CLARIFYING question ("cars, or people?" — "cars") is joined
 *    to the question it clarifies and asked again as one;
 *  - "yes" to a CLOSING question ("Would you like to see where he went?")
 *    asks that question.
 *  Anything else is a new question, exactly as typed. */

import { useSyncExternalStore } from 'react';
import { ask as askEngine, getAskUsage } from '@/services/api';
import { ApiError } from '@/services/http';
import type * as W from '@/services/wire';

export type ChatMessage =
  /** `asked` is what went to the engine when it differs from what the
   *  bubble shows — a joined clarification, or an accepted closing question. */
  | { id: number; who: 'me'; text: string; asked?: string }
  /** The engine's answer, as it came. */
  | { id: number; who: 'bot'; kind: 'answer'; answer: W.AskAnswer }
  /** What Premium changes. Static wording, no engine call. */
  | { id: number; who: 'bot'; kind: 'upsell' }
  /** The request itself failed: the console cannot reach the engine. */
  | { id: number; who: 'bot'; kind: 'unreachable' }
  /** The engine was reached but no answer came inside the client's time limit. */
  | { id: number; who: 'bot'; kind: 'slow' }
  /** The engine answered with an error status. `detail` is its own message,
   *  if it gave one; nothing is made up. */
  | { id: number; who: 'bot'; kind: 'refused'; status: number; detail?: string };

interface ChatState {
  messages: ChatMessage[];
  busy: boolean;
  /** The plan and today's use: from `/ask/usage`, then from each answer. */
  usage: W.AskUsage | null;
  /** `/ask/usage` could not be read, so the plan is not known. */
  usageFailed: boolean;
}

let state: ChatState = { messages: [], busy: false, usage: null, usageFailed: false };
let nextId = 1;
/** Bumped by `clearChat`: an answer that lands after it belongs to nobody on
 *  this screen any more, so it is dropped. */
let generation = 0;
const listeners = new Set<() => void>();

function set(patch: Partial<ChatState>) {
  state = { ...state, ...patch };
  listeners.forEach((l) => l());
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => { listeners.delete(listener); };
}

export function useAskChat(): ChatState {
  return useSyncExternalStore(subscribe, () => state);
}

/** Read the plan and today's use. Called when the panel opens. */
export async function refreshUsage(): Promise<void> {
  try {
    set({ usage: await getAskUsage(), usageFailed: false });
  } catch {
    set({ usageFailed: true });
  }
}

/** "yes" in the ways a guard types it: English, Egyptian, Franco. */
const YES = new Set([
  'yes', 'yeah', 'yep', 'ok', 'okay', 'sure', 'please', 'go on', 'yes please',
  'أيوه', 'ايوه', 'ايوة', 'أيوة', 'اه', 'آه', 'نعم', 'أكيد', 'اكيد', 'تمام',
  'ماشي', 'اوكي', 'يلا', 'ياريت',
  'aywa', 'aiwa', 'aywah', 'ah', 'tamam', 'mashy', 'mashi', 'akeed', 'na3am', 'yalla',
]);

export function isYes(text: string): boolean {
  const plain = text.trim().toLowerCase().replace(/[!.,؟?،]+/g, '').replace(/\s+/g, ' ');
  return YES.has(plain);
}

/** The last answer, and the question that produced it, if the last thing in
 *  the chat is an answer. */
function lastExchange(): { answer: W.AskAnswer; asked: string } | null {
  const msgs = state.messages;
  const bot = msgs[msgs.length - 1];
  const me = msgs[msgs.length - 2];
  if (!bot || bot.who !== 'bot' || bot.kind !== 'answer') return null;
  if (!me || me.who !== 'me') return null;
  return { answer: bot.answer, asked: me.asked ?? me.text };
}

/** A reply short enough to be an answer to "which one?" rather than a new
 *  question in its own right. */
const SHORT_REPLY_WORDS = 6;

/** An accepted closing question, carrying the question it followed. Sent
 *  alone, "the cars that came in at the same time?" lost the time it meant
 *  and Ask asked it back (16 Nov 2026); the engine's prompt reads
 *  `[after: …]` as "take the gate, place, time or person from here". */
function followUp(say: string, asked: string): string {
  return `${say} [after: ${asked}]`;
}

/** What to send for what was typed, given the question the chat just asked. */
export function inContext(typed: string): string {
  const last = lastExchange();
  if (!last) return typed;
  const { answer, asked } = last;
  if (answer.outcome === 'needs_detail'
      && typed.split(/\s+/).length <= SHORT_REPLY_WORDS) {
    return `${asked} — ${typed}`;
  }
  // A greeting's reply is not an offer: "yes" after "hello" is a new question.
  if (answer.say && answer.outcome !== 'needs_detail' && answer.outcome !== 'chat'
      && isYes(typed)) {
    return followUp(answer.say, asked);
  }
  return typed;
}

/** The "Yes" chip under the newest answer: ask its closing question, in
 *  context. `label` is what the asker's bubble says. */
export function acceptClosing(label: string): void {
  const last = lastExchange();
  if (!last?.answer.say) return;
  void send(followUp(last.answer.say, last.asked), label);
}

/** What a failed request means. Only a real network failure is "unreachable":
 *  http.ts reports a time-out as status 0 too, but its message ends "timed
 *  out", and an error status means the engine was reached. */
function failure(error: unknown):
  | { kind: 'unreachable' } | { kind: 'slow' }
  | { kind: 'refused'; status: number; detail?: string } {
  if (error instanceof ApiError) {
    if (error.status === 0) {
      return error.message.endsWith('timed out') ? { kind: 'slow' } : { kind: 'unreachable' };
    }
    // A validation error's detail is a list, not a sentence: show the status alone.
    const detail = typeof error.detail === 'string' && error.detail ? error.detail : undefined;
    return { kind: 'refused', status: error.status, ...(detail ? { detail } : {}) };
  }
  return { kind: 'unreachable' };
}

/** Ask one question. `shown` is what the user's bubble says, when a brief row
 *  or the "Yes" chip asks on their behalf in other words. */
export async function send(question: string, shown?: string): Promise<void> {
  const typed = question.trim();
  if (!typed || state.busy) return;
  const text = shown === undefined ? inContext(typed) : typed;
  const bubble = shown ?? typed;
  const mine = generation;
  set({
    busy: true,
    messages: [
      ...state.messages,
      { id: nextId++, who: 'me', text: bubble, ...(text !== bubble ? { asked: text } : {}) },
    ],
  });
  try {
    const answer = await askEngine(text);
    if (mine !== generation) return;
    set({
      messages: [...state.messages, { id: nextId++, who: 'bot', kind: 'answer', answer }],
      usage: answer.usage ?? state.usage,
    });
  } catch (error) {
    if (mine !== generation) return;
    set({ messages: [...state.messages, { id: nextId++, who: 'bot', ...failure(error) }] });
  } finally {
    if (mine === generation) set({ busy: false });
  }
}

/** Say what Premium changes, once in a row. */
export function upsell(): void {
  const last = state.messages[state.messages.length - 1];
  if (last && last.who === 'bot' && last.kind === 'upsell') return;
  set({ messages: [...state.messages, { id: nextId++, who: 'bot', kind: 'upsell' }] });
}

export function newChat(): void {
  if (state.busy) return;
  set({ messages: [] });
}

/** Forget everything: the conversation, an answer still on its way, and the
 *  plan read for this account. Called when nobody is signed in any more, so
 *  the next person on a shared screen (a gate tablet, a guard's phone) never
 *  reads the last person's questions (spec 030 review, 16 Nov 2026). */
export function clearChat(): void {
  generation += 1;
  set({ messages: [], busy: false, usage: null, usageFailed: false });
}
