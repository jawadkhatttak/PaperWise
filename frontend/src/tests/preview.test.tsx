// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'
import { dockClasses, isTextbookPageOpen, nextZoom, PreviewPanel, PreviewProvider, usePreview, type PreviewTarget } from '../components/preview'

const book: PreviewTarget = { kind: 'textbook', textbookId: 4, title: 'Chemistry IX (2023-24)', first: 161, last: 163, page: 161 }

function Opener({ target }: { target: PreviewTarget }) {
  const { open, target: current } = usePreview()
  return (
    <>
      <button onClick={() => open(target)}>open</button>
      <span data-testid="open-state">{isTextbookPageOpen(current, 4, 161) ? 'page 161 open' : 'closed'}</span>
    </>
  )
}

function setup() {
  render(<PreviewProvider><Opener target={book} /><PreviewPanel /></PreviewProvider>)
}

afterEach(cleanup)

describe('page preview panel', () => {
  it('is not shown until a page is opened, and shows the opened page', () => {
    setup()
    expect(screen.queryByRole('complementary')).toBeNull()
    fireEvent.click(screen.getByText('open'))
    expect(screen.getByRole('complementary', { name: 'Page preview' })).toBeTruthy()
    expect(screen.getByAltText('Textbook page 161')).toBeTruthy()
    expect(screen.getByTestId('open-state').textContent).toBe('page 161 open')
  })

  it('moves between the pages of a reference but never outside them', () => {
    setup()
    fireEvent.click(screen.getByText('open'))
    const previous = screen.getByText('Previous') as HTMLButtonElement
    const next = screen.getByText('Next') as HTMLButtonElement
    expect(previous.disabled).toBe(true)
    fireEvent.click(next)
    fireEvent.click(next)
    expect(screen.getByAltText('Textbook page 163')).toBeTruthy()
    expect(next.disabled).toBe(true)
    fireEvent.click(previous)
    expect(screen.getByAltText('Textbook page 162')).toBeTruthy()
  })

  it('closes with the close button and with Escape', () => {
    setup()
    fireEvent.click(screen.getByText('open'))
    fireEvent.click(screen.getByLabelText('Close the page preview'))
    expect(screen.queryByRole('complementary')).toBeNull()
    fireEvent.click(screen.getByText('open'))
    act(() => { window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' })) })
    expect(screen.queryByRole('complementary')).toBeNull()
  })

  it('says so when a page is not in the scan', () => {
    setup()
    fireEvent.click(screen.getByText('open'))
    fireEvent.error(screen.getByAltText('Textbook page 161'))
    expect(screen.getByText(/not in this scan of the book/)).toBeTruthy()
  })

  it('zooms with the buttons, the mouse wheel and a double click, keeps the zoom when turning the page, and fits again on request', () => {
    setup()
    fireEvent.click(screen.getByText('open'))
    const level = () => screen.getByLabelText('Fit the page to the panel').textContent
    expect(level()).toBe('100%')
    fireEvent.click(screen.getByLabelText('Zoom in'))
    fireEvent.click(screen.getByLabelText('Zoom in'))
    expect(level()).toBe('200%')
    fireEvent.click(screen.getByText('Next'))
    expect(level()).toBe('200%')
    fireEvent.click(screen.getByLabelText('Zoom out'))
    expect(level()).toBe('150%')
    fireEvent.click(screen.getByLabelText('Fit the page to the panel'))
    expect(level()).toBe('100%')
    const viewer = screen.getByTestId('page-viewer')
    fireEvent.wheel(viewer, { deltaY: -100 })
    expect(Number.parseInt(level() ?? '0')).toBeGreaterThan(100)
    fireEvent.wheel(viewer, { deltaY: 100, ctrlKey: true })
    fireEvent.wheel(viewer, { deltaY: 100, ctrlKey: true })
    expect(Number.parseInt(level() ?? '0')).toBeLessThan(100)
    fireEvent.click(screen.getByLabelText('Fit the page to the panel'))
    fireEvent.doubleClick(viewer)
    expect(level()).toBe('250%')
    fireEvent.doubleClick(viewer)
    expect(level()).toBe('100%')
  })
})

describe('custom content in the panel', () => {
  it('shows other content, such as the questions of a paper, in the side panel', () => {
    const custom: PreviewTarget = { kind: 'custom', key: 'paper-1', title: '2024 Annual examination: questions', content: <p>Define an atom.</p> }
    render(<PreviewProvider><Opener target={custom} /><PreviewPanel /></PreviewProvider>)
    fireEvent.click(screen.getByText('open'))
    expect(screen.getByRole('complementary', { name: 'Page preview' }).textContent).toContain('Define an atom.')
    expect(screen.getByText('2024 Annual examination: questions')).toBeTruthy()
    fireEvent.click(screen.getByLabelText('Close the page preview'))
    expect(screen.queryByRole('complementary')).toBeNull()
  })
})

describe('zoom steps and docking', () => {
  it('never goes outside the first and last step', () => {
    expect(nextZoom(0.5, -1)).toBe(0.5)
    expect(nextZoom(4, 1)).toBe(4)
    expect(nextZoom(1, 1)).toBe(1.5)
    expect(nextZoom(1, -1)).toBe(0.75)
  })

  it('leaves room only while a page is open', () => {
    expect(dockClasses(false, false)).toBe('')
    expect(dockClasses(true, false)).toContain('md:pr-[45vw]')
    expect(dockClasses(true, false)).toContain('pb-[55vh]')
    expect(dockClasses(true, true)).toContain('pb-[90vh]')
  })
})
