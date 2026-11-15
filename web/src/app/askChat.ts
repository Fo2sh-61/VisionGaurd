/** The Ask conversation on Home, kept while the console is open.
 *
 *  Module state rather than component state, because the design keeps the
 *  conversation when somebody leaves Home and comes back. It is not saved
 *  anywhere: a reload starts a new chat, and nothing about a question outlives
 *  the tab except the engine's own audit row.
 *
 *  Only what the engine answered is kept, unworded. The sentences are built at
 *  render, so switching language rewords the whole conversation at once. */

import { useSyncExternalStore } from 'react';
import { ask as askEngine, getAskUsage } from '@/services/api';
import type * as W from '@/services/wire';

export type ChatMessage =
  | { id: number; who: 'me'; text: string }
  /** The engine's answer, as it came. */
  | { id: number; who: 'bot'; kind: 'answer'; answer: W.AskAnswer }
  /** What Premium changes. Static wording, no engine call. */
  | { id: number; who: 'bot'; kind: 'upsell' }
  /** The request itself failed: the console cannot reach the engine. */
  | { id: number; who: 'bot'; kind: 'unreachable' };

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

/** Ask one question. `shown` is what the user's bubble says, when a brief row
 *  asks on their behalf in other words. */
export async function send(question: string, shown?: string): Promise<void> {
  const text = question.trim();
  if (!text || state.busy) return;
  set({
    busy: true,
    messages: [...state.messages, { id: nextId++, who: 'me', text: shown ?? text }],
  });
  try {
    const answer = await askEngine(text);
    set({
      messages: [...state.messages, { id: nextId++, who: 'bot', kind: 'answer', answer }],
      usage: answer.usage ?? state.usage,
    });
  } catch {
    set({ messages: [...state.messages, { id: nextId++, who: 'bot', kind: 'unreachable' }] });
  } finally {
    set({ busy: false });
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
