import { afterEach, describe, expect, it, vi } from 'vitest'
import { api, ensureCsrfToken, setAccessToken } from './client'

describe('typed API client authentication', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
    setAccessToken(null)
    document.cookie =
      '__Host-csrf_token=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/; secure'
  })

  it('silently refreshes once after an expired access token and retries the request', async () => {
    document.cookie = '__Host-csrf_token=csrf-test; path=/; secure'
    const fetchMock = vi.fn(async (request: Request) => {
      const pathname = new URL(request.url).pathname
      if (pathname.endsWith('/auth/refresh')) {
        expect(request.headers.get('X-CSRF-Token')).toBe('csrf-test')
        expect(request.credentials).toBe('include')
        return Response.json({
          access_token: 'fresh-access-token',
          token_type: 'bearer',
          expires_in: 900,
          user: {
            id: 'dbe08d0a-6831-41c1-9926-65acd314e21b',
            email: 'pilot@example.com',
          },
        })
      }

      if (request.headers.get('Authorization') === 'Bearer expired-token') {
        return new Response(null, { status: 401 })
      }

      return Response.json({
        id: 'dbe08d0a-6831-41c1-9926-65acd314e21b',
        email: 'pilot@example.com',
      })
    })
    vi.stubGlobal('fetch', fetchMock)
    setAccessToken('expired-token')

    const result = await api.GET('/api/v1/auth/me')

    expect(result.response.status).toBe(200)
    expect(result.data?.email).toBe('pilot@example.com')
    expect(fetchMock).toHaveBeenCalledTimes(3)
    expect(fetchMock.mock.calls[2]?.[0].headers.get('Authorization')).toBe(
      'Bearer fresh-access-token',
    )
    expect(localStorage.getItem('access_token')).toBeNull()
  })

  it('explains when the API server cannot be reached', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => {
        throw new TypeError('Failed to fetch')
      }),
    )

    await expect(api.GET('/api/v1/auth/csrf')).rejects.toMatchObject({
      name: 'ApiRequestError',
      message:
        'Could not reach the CareerPilot API. Check that the backend is running and try again.',
      status: 0,
    })
  })

  it('explains when the API proxy returns a gateway error during CSRF setup', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => new Response('Bad Gateway', { status: 502 })),
    )

    await expect(ensureCsrfToken()).rejects.toMatchObject({
      name: 'ApiRequestError',
      message:
        'Could not reach the CareerPilot API. Check that the backend is running and try again.',
      status: 502,
    })
  })
})
