// @vitest-environment jsdom
import 'fake-indexeddb/auto'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ChatList } from '../components/ChatList'
import { clearAll, getAll, put, type HistoryEvent } from '../storage/db'

const entry = (uid: string, at: number, text: string, kind: HistoryEvent['kind'] = 'ask'): HistoryEvent =>
  ({ uid, at, kind, classLevel: 9, subject: 'chemistry', text, detail: 'answered', chat: [] })

beforeEach(async () => {
  await clearAll()
})
afterEach(cleanup)

describe('conversation list', () => {
  it('lists conversations newest first and leaves out revision sessions', async () => {
    await put('history', entry('a', 1000, 'What is molarity?'))
    await put('history', entry('b', 3000, 'Define Kc'))
    await put('history', entry('c', 2000, 'Weak-topic practice', 'revise'))
    render(<ChatList activeId="x" onOpen={() => {}} onNew={() => {}} />)
    await waitFor(() => expect(screen.getAllByRole('listitem')).toHaveLength(2))
    const titles = screen.getAllByRole('listitem').map((li) => li.textContent)
    expect(titles[0]).toContain('Define Kc')
    expect(titles[1]).toContain('What is molarity?')
  })

  it('opens a conversation and starts a new one', async () => {
    await put('history', entry('a', 1000, 'What is molarity?'))
    const onOpen = vi.fn()
    const onNew = vi.fn()
    render(<ChatList activeId="x" onOpen={onOpen} onNew={onNew} />)
    fireEvent.click(await screen.findByText('What is molarity?'))
    expect(onOpen).toHaveBeenCalledWith('a')
    fireEvent.click(screen.getByText('New chat'))
    expect(onNew).toHaveBeenCalled()
  })

  it('deletes a conversation after confirming, and starts afresh if it was the open one', async () => {
    await put('history', entry('a', 1000, 'What is molarity?'))
    vi.spyOn(window, 'confirm').mockReturnValue(true)
    const onNew = vi.fn()
    render(<ChatList activeId="a" onOpen={() => {}} onNew={onNew} />)
    fireEvent.click(await screen.findByLabelText(/Delete the conversation/))
    await waitFor(() => expect(onNew).toHaveBeenCalled())
    expect(await getAll('history')).toHaveLength(0)
  })

  it('shows a hint when there are no conversations yet', async () => {
    render(<ChatList activeId="x" onOpen={() => {}} onNew={() => {}} />)
    expect(await screen.findByText(/will be listed here/)).toBeTruthy()
  })
})
