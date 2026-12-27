import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from 'react'
import { AuthContext, type AuthContextValue, type AuthStatus } from './auth-context'
import {
  api,
  ensureCsrfToken,
  requireApiData,
  setAccessToken,
  refreshSession,
  type AuthenticatedUser,
} from '../api/client'

interface AuthProviderProps {
  children: ReactNode
}

export function AuthProvider({ children }: AuthProviderProps) {
  const [status, setStatus] = useState<AuthStatus>('loading')
  const [user, setUser] = useState<AuthenticatedUser | null>(null)
  const [error, setError] = useState<Error | null>(null)
  const [retryCount, setRetryCount] = useState(0)
  const authRevision = useRef(0)

  useEffect(() => {
    let active = true
    const handleSessionExpired = () => {
      authRevision.current += 1
      setAccessToken(null)
      setUser(null)
      setError(null)
      setStatus('anonymous')
    }

    window.addEventListener('careerpilot:session-expired', handleSessionExpired)
    const revisionAtStart = authRevision.current
    void refreshSession()
      .then((authResponse) => {
        if (!active || authRevision.current !== revisionAtStart) {
          return
        }
        setUser(authResponse?.user ?? null)
        setStatus(authResponse ? 'authenticated' : 'anonymous')
        setError(null)
      })
      .catch((caughtError: unknown) => {
        if (!active || authRevision.current !== revisionAtStart) {
          return
        }
        setError(
          caughtError instanceof Error
            ? caughtError
            : new Error('Could not restore your session.'),
        )
        setStatus('error')
      })

    return () => {
      active = false
      window.removeEventListener(
        'careerpilot:session-expired',
        handleSessionExpired,
      )
    }
  }, [retryCount])

  const completeAuth = useCallback(
    (accessToken: string, authenticatedUser: AuthenticatedUser) => {
      authRevision.current += 1
      setAccessToken(accessToken)
      setUser(authenticatedUser)
      setError(null)
      setStatus('authenticated')
    },
    [],
  )

  const login = useCallback(
    async (email: string, password: string) => {
      const csrfToken = await ensureCsrfToken()
      const result = await api.POST('/api/v1/auth/login', {
        body: { email, password },
        headers: { 'X-CSRF-Token': csrfToken },
      })
      const authResponse = requireApiData(
        result.data,
        result.error,
        result.response,
        'Could not sign in. Check your details and try again.',
      )
      completeAuth(authResponse.access_token, authResponse.user)
    },
    [completeAuth],
  )

  const register = useCallback(
    async (email: string, password: string) => {
      const csrfToken = await ensureCsrfToken()
      const result = await api.POST('/api/v1/auth/register', {
        body: { email, password },
        headers: { 'X-CSRF-Token': csrfToken },
      })
      const authResponse = requireApiData(
        result.data,
        result.error,
        result.response,
        'Could not create your account. Review your details and try again.',
      )
      completeAuth(authResponse.access_token, authResponse.user)
    },
    [completeAuth],
  )

  const logout = useCallback(async () => {
    const csrfToken = await ensureCsrfToken()
    const result = await api.POST('/api/v1/auth/logout', {
      headers: { 'X-CSRF-Token': csrfToken },
    })
    if (!result.response.ok) {
      requireApiData(
        undefined,
        result.error,
        result.response,
        'Could not sign out. Please try again.',
      )
    }
    authRevision.current += 1
    setAccessToken(null)
    setUser(null)
    setError(null)
    setStatus('anonymous')
  }, [])

  const retrySession = useCallback(() => {
    setError(null)
    setStatus('loading')
    setRetryCount((currentCount) => currentCount + 1)
  }, [])

  const value = useMemo<AuthContextValue>(
    () => ({
      status,
      user,
      error,
      login,
      register,
      logout,
      retrySession,
    }),
    [status, user, error, login, register, logout, retrySession],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}
