import createClient from 'openapi-fetch'
import type { components, paths } from './generated/schema'

export type AuthResponse = components['schemas']['AuthResponse']
export type AuthenticatedUser = components['schemas']['AuthenticatedUser']
export type ResumeResponse = components['schemas']['ResumeResponse']

const CSRF_COOKIE_NAME = '__Host-csrf_token'
const API_BASE_URL = window.location.origin
const API_UNAVAILABLE_MESSAGE =
  'Could not reach the CareerPilot API. Check that the backend is running and try again.'
const API_UNAVAILABLE_STATUSES = new Set([502, 503, 504])
const SKIP_REFRESH_PATHS = [
  '/auth/csrf',
  '/auth/login',
  '/auth/register',
  '/auth/refresh',
  '/auth/logout',
]

let accessToken: string | null = null
let pendingRefresh: Promise<AuthResponse | null> | null = null

export class ApiRequestError extends Error {
  readonly status: number

  constructor(message: string, status: number) {
    super(message)
    this.name = 'ApiRequestError'
    this.status = status
  }
}

async function fetchApi(request: Request): Promise<Response> {
  try {
    return await fetch(request)
  } catch (error) {
    if (error instanceof TypeError) {
      throw new ApiRequestError(API_UNAVAILABLE_MESSAGE, 0)
    }
    throw error
  }
}

function shouldSkipRefresh(pathname: string): boolean {
  return SKIP_REFRESH_PATHS.some((path) => pathname.endsWith(path))
}

async function authenticatedFetch(
  input: RequestInfo | URL,
  init?: RequestInit,
): Promise<Response> {
  const request = new Request(input, {
    ...init,
    credentials: 'include',
  })
  if (accessToken) {
    request.headers.set('Authorization', `Bearer ${accessToken}`)
  }

  const response = await fetchApi(request.clone())
  const pathname = new URL(request.url).pathname
  if (
    response.status !== 401 ||
    !accessToken ||
    shouldSkipRefresh(pathname)
  ) {
    return response
  }

  const refreshed = await refreshSession()
  if (!refreshed) {
    return response
  }

  const retryRequest = new Request(request, {
    headers: new Headers(request.headers),
  })
  retryRequest.headers.set('Authorization', `Bearer ${refreshed.access_token}`)
  return fetchApi(retryRequest)
}

export const api = createClient<paths>({
  baseUrl: API_BASE_URL,
  fetch: authenticatedFetch,
})

export function setAccessToken(token: string | null): void {
  accessToken = token
}

export async function uploadResume(file: File): Promise<ResumeResponse> {
  const formData = new FormData()
  formData.append('file', file)
  const response = await authenticatedFetch(
    new URL('/api/v1/resumes', API_BASE_URL),
    { method: 'POST', body: formData },
  )
  const payload: unknown = await readJsonResponse(response)
  if (!response.ok) {
    throw new ApiRequestError(
      getApiErrorMessage(payload, 'The resume could not be uploaded.'),
      response.status,
    )
  }
  if (!isResumeResponse(payload)) {
    throw new ApiRequestError(
      'The server returned an invalid resume response.',
      response.status,
    )
  }
  return payload
}

export async function ensureCsrfToken(): Promise<string> {
  const existingToken = readCsrfCookie()
  if (existingToken) {
    return existingToken
  }

  const { response } = await api.GET('/api/v1/auth/csrf')
  if (!response.ok) {
    throw new ApiRequestError(
      API_UNAVAILABLE_STATUSES.has(response.status)
        ? API_UNAVAILABLE_MESSAGE
        : 'Could not initialize secure authentication. Please try again.',
      response.status,
    )
  }
  const csrfToken = readCsrfCookie()
  if (!csrfToken) {
    throw new ApiRequestError(
      'The CSRF cookie is unavailable. Serve the app and API from the same origin.',
      response.status,
    )
  }
  return csrfToken
}

export async function refreshSession(): Promise<AuthResponse | null> {
  if (pendingRefresh) {
    return pendingRefresh
  }

  const currentRefresh = performRefresh()
  pendingRefresh = currentRefresh
  try {
    return await currentRefresh
  } finally {
    if (pendingRefresh === currentRefresh) {
      pendingRefresh = null
    }
  }
}

export function requireApiData<T>(
  data: T | undefined,
  error: unknown,
  response: Response,
  fallback: string,
): T {
  if (!response.ok || data === undefined) {
    throw new ApiRequestError(
      getApiErrorMessage(error, fallback),
      response.status,
    )
  }
  return data
}

export function getApiErrorMessage(error: unknown, fallback: string): string {
  if (error instanceof ApiRequestError) {
    return error.message
  }
  if (error instanceof Error) {
    return error.message
  }
  if (typeof error !== 'object' || error === null || !('error' in error)) {
    return fallback
  }
  const detail = error.error
  if (typeof detail !== 'object' || detail === null || !('message' in detail)) {
    return fallback
  }
  return typeof detail.message === 'string' ? detail.message : fallback
}

async function performRefresh(): Promise<AuthResponse | null> {
  const csrfToken = await ensureCsrfToken()
  const { data, error, response } = await api.POST('/api/v1/auth/refresh', {
    headers: { 'X-CSRF-Token': csrfToken },
  })
  if (response.status === 401) {
    setAccessToken(null)
    notifySessionExpired()
    return null
  }
  const authResponse = requireApiData(
    data,
    error,
    response,
    'Could not restore your session. Please try again.',
  )
  setAccessToken(authResponse.access_token)
  return authResponse
}

function readCsrfCookie(): string | null {
  if (typeof document === 'undefined') {
    return null
  }
  const cookie = document.cookie
    .split(';')
    .map((part) => part.trim())
    .find((part) => part.startsWith(`${CSRF_COOKIE_NAME}=`))
  return cookie ? cookie.slice(CSRF_COOKIE_NAME.length + 1) : null
}

async function readJsonResponse(response: Response): Promise<unknown> {
  try {
    return await response.json()
  } catch {
    throw new ApiRequestError(
      'The server returned an invalid response.',
      response.status,
    )
  }
}

function isResumeResponse(value: unknown): value is ResumeResponse {
  if (!isJsonObject(value)) {
    return false
  }
  return (
    typeof value.id === 'string' &&
    typeof value.user_id === 'string' &&
    typeof value.filename === 'string' &&
    typeof value.storage_key === 'string' &&
    (typeof value.extracted_text === 'string' || value.extracted_text === null) &&
    (isJsonObject(value.parsed_json) ||
      Array.isArray(value.parsed_json) ||
      value.parsed_json === null) &&
    typeof value.created_at === 'string' &&
    typeof value.updated_at === 'string'
  )
}

function isJsonObject(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

function notifySessionExpired(): void {
  if (typeof window !== 'undefined') {
    window.dispatchEvent(new Event('careerpilot:session-expired'))
  }
}
