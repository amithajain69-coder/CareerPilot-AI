import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { AppRoot } from './App'
import { ThemeProvider } from './theme/ThemeContext'
import { ToastProvider } from './components/ui/Toast'

function renderApp(path = '/') {
  return render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter initialEntries={[path]}>
        <ThemeProvider>
          <ToastProvider>
            <AppRoot />
          </ToastProvider>
        </ThemeProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('app routes', () => {
  beforeEach(() => {
    document.cookie = '__Host-csrf_token=test-token; path=/; secure'
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => new Response(null, { status: 401 })),
    )
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    document.cookie =
      '__Host-csrf_token=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/'
  })

  it('renders the public landing page', () => {
    renderApp()

    expect(
      screen.getByRole('heading', { name: /make your next\s*move count/i }),
    ).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'View demo' })).toHaveAttribute(
      'href',
      '/demo',
    )
  })

  it('renders the fictional read-only demo without requesting the API', () => {
    const fetchMock = vi.fn(async () => new Response(null, { status: 401 }))
    vi.stubGlobal('fetch', fetchMock)

    renderApp('/demo')

    expect(
      screen.getByRole('heading', { name: 'A fictional resume, in context.' }),
    ).toBeInTheDocument()
    expect(screen.getByText('Casey Rowan')).toBeInTheDocument()
    expect(screen.getByRole('note')).toHaveTextContent(
      /no account, API request, or analysis is created/i,
    )
    expect(
      screen.getByRole('link', { name: 'Create your own account' }),
    ).toHaveAttribute('href', '/register')
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('keeps a trailing-slash demo URL read-only', () => {
    const fetchMock = vi.fn(async () => new Response(null, { status: 401 }))
    vi.stubGlobal('fetch', fetchMock)

    renderApp('/demo/')

    expect(
      screen.getByRole('heading', { name: 'A fictional resume, in context.' }),
    ).toBeInTheDocument()
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('sends an unauthenticated visitor from a protected route to sign in', async () => {
    renderApp('/app')

    await waitFor(() => {
      expect(
        screen.getByRole('heading', { name: 'Sign in to your workspace' }),
      ).toBeInTheDocument()
    })
  })

  it('restores a session silently and provides a working theme toggle', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (request: Request) => {
        if (new URL(request.url).pathname.endsWith('/auth/refresh')) {
          return Response.json({
            access_token: 'memory-only-test-token',
            token_type: 'bearer',
            expires_in: 900,
            user: {
              id: 'dbe08d0a-6831-41c1-9926-65acd314e21b',
              email: 'pilot@example.com',
            },
          })
        }
        return new Response(null, { status: 401 })
      }),
    )

    renderApp('/app')

    expect(
      await screen.findByRole('heading', {
        name: 'Your next move starts here.',
      }),
    ).toBeInTheDocument()
    expect(screen.getByText('pilot@example.com')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Use dark theme' }))
    await waitFor(() => {
      expect(document.documentElement).toHaveAttribute('data-theme', 'dark')
    })
  })
})
