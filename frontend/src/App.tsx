import { Route, Routes, useLocation } from 'react-router-dom'
import { AuthProvider } from './auth/AuthContext'
import { ProtectedRoute } from './auth/ProtectedRoute'
import { AppLayout } from './layout/AppLayout'
import {
  LandingPage,
  LoginPage,
  RegisterPage,
} from './pages/AuthPages'
import { DemoPage } from './pages/DemoPage'
import {
  AnalysisPage,
  DashboardPage,
  MatchesPage,
  NotFoundPage,
} from './pages/WorkspacePages'
import { ResumeLibraryPage } from './pages/ResumeLibraryPage'

export default function App() {
  return (
    <Routes>
      <Route element={<LandingPage />} path="/" />
      <Route element={<DemoPage />} path="/demo" />
      <Route element={<LoginPage />} path="/login" />
      <Route element={<RegisterPage />} path="/register" />
      <Route element={<ProtectedRoute />}>
        <Route element={<AppLayout />} path="/app">
          <Route element={<DashboardPage />} index />
          <Route element={<ResumeLibraryPage />} path="resumes" />
          <Route element={<MatchesPage />} path="matches" />
          <Route element={<AnalysisPage />} path="analysis" />
          <Route element={<NotFoundPage />} path="*" />
        </Route>
      </Route>
      <Route element={<NotFoundPage />} path="*" />
    </Routes>
  )
}

export function AppRoot() {
  const { pathname } = useLocation()
  const application = <App />
  const normalizedPath = pathname.replace(/\/+$/, '')

  return normalizedPath === '/demo' ? (
    application
  ) : (
    <AuthProvider>{application}</AuthProvider>
  )
}
