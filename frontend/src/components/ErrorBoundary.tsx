import { Component, type ErrorInfo, type ReactNode } from 'react'

interface State { failed: boolean }

/** Keeps one rendering mistake from blanking the whole page. */
export class ErrorBoundary extends Component<{ children: ReactNode }, State> {
  state: State = { failed: false }

  static getDerivedStateFromError(): State {
    return { failed: true }
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error('PaperWise page error', error, info.componentStack)
  }

  render() {
    if (!this.state.failed) return this.props.children
    return (
      <div style={{ maxWidth: 480, margin: '4rem auto', padding: '0 1rem', fontFamily: 'system-ui, sans-serif' }}>
        <h1 style={{ fontSize: '1.25rem' }}>Something went wrong on this page</h1>
        <p>Your saved progress is safe. Reload the page to carry on.</p>
        <button type="button" onClick={() => window.location.assign('/')} style={{ padding: '0.5rem 1rem' }}>
          Go to the home page
        </button>
      </div>
    )
  }
}
