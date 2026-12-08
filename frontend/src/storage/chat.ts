/**
 * Ask AI conversations. The one on screen is kept for this browser tab; answered ones are
 * also saved in the revision history so they can be reopened without asking again.
 */
import type { QAResponse } from '../api/types'

export interface Turn {
  id: string
  text: string
  response?: QAResponse
  error?: string
}

export interface Chat {
  id: string
  startedAt: number
  turns: Turn[]
}

export interface ChatMessage {
  role: 'user' | 'assistant'
  content: string
}

const key = (scope: string) => `paperwise.chat.${scope}`

export const newChat = (): Chat => ({ id: crypto.randomUUID(), startedAt: Date.now(), turns: [] })

export function loadChat(scope: string): Chat | null {
  try {
    const stored = JSON.parse(sessionStorage.getItem(key(scope)) ?? 'null')
    if (!stored || typeof stored.id !== 'string' || !Array.isArray(stored.turns)) return null
    // A request still waiting when the page was left will never finish.
    const turns = (stored.turns as Turn[]).map((t) => (t.response || t.error ? t : { ...t, error: 'This answer was interrupted.' }))
    return { id: stored.id, startedAt: Number(stored.startedAt) || Date.now(), turns }
  } catch {
    return null
  }
}

export function saveChat(scope: string, chat: Chat): void {
  try {
    if (chat.turns.length) sessionStorage.setItem(key(scope), JSON.stringify({ ...chat, turns: chat.turns.slice(-30) }))
    else sessionStorage.removeItem(key(scope))
  } catch {
    /* storage can be full or blocked; the conversation still works on screen */
  }
}

/** The earlier exchange as the server expects it. Unanswered questions are left out. */
export function chatHistory(turns: Turn[]): ChatMessage[] {
  return turns.flatMap((turn): ChatMessage[] => {
    const reply = turn.response
    if (!reply) return []
    const content = reply.answer || reply.notices.join(' ') || 'No answer.'
    return [{ role: 'user', content: turn.text.slice(0, 6000) }, { role: 'assistant', content: content.slice(0, 6000) }]
  }).slice(-20)
}
