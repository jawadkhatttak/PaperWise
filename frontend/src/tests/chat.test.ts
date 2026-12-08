import { describe, expect, it } from 'vitest'
import type { QAResponse } from '../api/types'
import { chatHistory, type Turn } from '../storage/chat'
import { parseProgressFile } from '../storage/transfer'

const reply = (answer: string, notices: string[] = []) => ({ answer, notices }) as unknown as QAResponse

describe('conversation history', () => {
  it('sends answered turns as alternating messages and skips failed ones', () => {
    const turns: Turn[] = [
      { id: '1', text: 'What is molarity?', response: reply('Moles per dm3.') },
      { id: '2', text: 'Explain more', error: 'offline' },
      { id: '3', text: 'Who won?', response: reply('', ['Only study questions.']) },
    ]
    expect(chatHistory(turns)).toEqual([
      { role: 'user', content: 'What is molarity?' }, { role: 'assistant', content: 'Moles per dm3.' },
      { role: 'user', content: 'Who won?' }, { role: 'assistant', content: 'Only study questions.' },
    ])
  })

  it('keeps only the most recent messages', () => {
    const turns = Array.from({ length: 25 }, (_, i) => ({ id: String(i), text: `q${i}`, response: reply(`a${i}`) }))
    const history = chatHistory(turns)
    expect(history).toHaveLength(20)
    expect(history[19].content).toBe('a24')
  })
})

describe('saved conversations in an imported file', () => {
  const file = (chat: unknown) => JSON.stringify({
    app: 'paperwise', version: 1, data: { history: [{ uid: 'h', at: 1, kind: 'ask', text: 'q', chat }] },
  })
  const whole = { answer: 'a', status: 'answered', mode: 'ai', notices: [], citations: [], other_passages: [], calculation: [], past_questions: [] }

  it('accepts a complete answer and history saved before answers were kept', () => {
    expect(parseProgressFile(file([{ id: 't', text: 'q', response: whole }])).data.history).toHaveLength(1)
    expect(parseProgressFile(file(undefined)).data.history).toHaveLength(1)
  })

  it('rejects an answer that could not be displayed', () => {
    expect(() => parseProgressFile(file([{ id: 't', text: 'q', response: { answer: 'a' } }]))).toThrow(/damaged/)
    expect(() => parseProgressFile(file('not a list'))).toThrow(/damaged/)
  })
})
