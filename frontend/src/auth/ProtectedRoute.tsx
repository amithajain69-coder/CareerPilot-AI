import { Navigate, Outlet } from 'react-router-dom'
import { useAuth } from './useAuth'
import { Button } from '../components/ui/Button'
import { Card } from '../components/ui/Card'
import { Skeleton } from '../components/ui/Skeleton'

export function ProtectedRoute() {
  const { error, retrySession, status } = useAuth()

  if (status === 'loading') {
    return (
      <main aria-busy="true" aria-label="Restoring your session" className="auth-loading">
        <Skeleton className="auth-loading__title" variant="block" />
        <Skeleton className="auth-loading__line" />
      </main>
    )
  }

  if (status === 'error') {
    return (
      <main className="auth-state">
        <Card>
          <h1 className="auth-state__title">We could not restore your session</h1>
          <p className="auth-state__message">
            {error?.message ?? 'Check your connection and try again.'}
          </p>
          <Button onClick={retrySession}>Try again</Button>
        </Card>
      </main>
    )
  }

  if (status === 'anonymous') {
    return <Navigate replace to="/login" />
  }

  return <Outlet />
}
