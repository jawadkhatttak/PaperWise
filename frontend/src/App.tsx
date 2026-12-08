import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { ErrorBoundary } from './components/ErrorBoundary'
import { Layout } from './components/Layout'
import { AppProvider } from './context/AppContext'
import { Ask } from './pages/Ask'
import { Dashboard } from './pages/Dashboard'
import { MockExamPage } from './pages/MockExamPage'
import { MockHome } from './pages/MockHome'
import { PastPapers } from './pages/PastPapers'
import { Practice } from './pages/Practice'
import { Progress } from './pages/Progress'
import { Saved } from './pages/Saved'

export function App() {
  return (
    <ErrorBoundary>
    <AppProvider>
      <BrowserRouter>
        <Routes>
          <Route element={<Layout />}>
            <Route path="/" element={<Dashboard />} />
            <Route path="/ask" element={<Ask />} />
            <Route path="/papers" element={<PastPapers />} />
            <Route path="/practice" element={<Practice />} />
            <Route path="/mock" element={<MockHome />} />
            <Route path="/mock/:id" element={<MockExamPage />} />
            <Route path="/progress" element={<Progress />} />
            <Route path="/saved" element={<Saved />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </AppProvider>
    </ErrorBoundary>
  )
}
