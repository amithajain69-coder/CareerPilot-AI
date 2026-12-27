import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { AuthContext, type AuthContextValue } from '../auth/auth-context'
import { ToastProvider } from '../components/ui/Toast'
import * as apiClient from '../api/client'
import {
  setAccessToken,
  type AuthenticatedUser,
  type ResumeResponse,
} from '../api/client'
import { ResumeLibraryPage } from './ResumeLibraryPage'

const user: AuthenticatedUser = {
  id: 'dbe08d0a-6831-41c1-9926-65acd314e21b',
  email: 'pilot@example.com',
}

const authValue: AuthContextValue = {
  status: 'authenticated',
  user,
  error: null,
  login: async () => undefined,
  register: async () => undefined,
  logout: async () => undefined,
  retrySession: () => undefined,
}

const resume: ResumeResponse = {
  id: 'c2473f9e-fb38-4eb7-9f7d-c59d7f0e8a10',
  user_id: user.id,
  filename: 'Maya-Engineer.pdf',
  storage_key: 'random-storage-key',
  extracted_text: 'Maya Engineer\nSoftware engineer with five years of experience.',
  parsed_json: null,
  created_at: '2025-01-15T12:00:00Z',
  updated_at: '2025-01-15T12:00:00Z',
}

function createFile(name: string, size: number): File {
  const file = new File(['sample'], name)
  Object.defineProperty(file, 'size', { configurable: true, value: size })
  return file
}

function renderPage() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })
  render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter>
        <AuthContext.Provider value={authValue}>
          <ToastProvider>
            <ResumeLibraryPage />
          </ToastProvider>
        </AuthContext.Provider>
      </MemoryRouter>
    </QueryClientProvider>,
  )
  return queryClient
}

describe('resume library page', () => {
  beforeEach(() => {
    setAccessToken('resume-library-test-token')
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
    setAccessToken(null)
  })

  it('shows loading and then the empty library state', async () => {
    let resolveList!: (response: Response) => void
    vi.stubGlobal(
      'fetch',
      vi.fn(
        () =>
          new Promise<Response>((resolve) => {
            resolveList = resolve
          }),
      ),
    )

    renderPage()

    expect(screen.getByRole('status', { name: 'Loading resumes' })).toBeInTheDocument()
    await waitFor(() => expect(resolveList).toBeDefined())
    await act(async () => resolveList(Response.json([])))

    expect(
      await screen.findByRole('heading', { name: 'Your library is empty' }),
    ).toBeInTheDocument()
  })

  it('shows a recoverable error when the resume list request fails', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () =>
        Response.json(
          { error: { message: 'Service is unavailable.' } },
          { status: 503 },
        ),
      ),
    )

    renderPage()

    expect(
      await screen.findByRole('heading', {
        name: 'We couldn’t load your resumes',
      }),
    ).toBeInTheDocument()
    expect(screen.getByText('Service is unavailable.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Try again' })).toBeEnabled()
  })

  it('uploads a selected file and adds its metadata to the library', async () => {
    const fetchMock = vi.fn(async () => Response.json([]))
    vi.stubGlobal('fetch', fetchMock)
    const uploadSpy = vi
      .spyOn(apiClient, 'uploadResume')
      .mockResolvedValue(resume)
    const queryClient = renderPage()

    await screen.findByRole('heading', { name: 'Your library is empty' })
    const file = createFile('new-resume.pdf', 15)
    fireEvent.change(screen.getByLabelText('Resume file'), {
      target: { files: [file] },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Upload resume' }))

    expect(
      await screen.findByRole('heading', { name: 'Maya-Engineer.pdf' }),
    ).toBeInTheDocument()
    expect(screen.getByRole('status')).toHaveTextContent('Resume uploaded')
    expect(uploadSpy).toHaveBeenCalledWith(file)
    expect(fetchMock).toHaveBeenCalledTimes(1)
    expect(queryClient.getQueryData(['resumes', user.id])).toEqual([
      {
        id: resume.id,
        filename: resume.filename,
        created_at: resume.created_at,
      },
    ])
  })

  it('announces an upload failure and keeps the selected file available', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => Response.json([])))
    vi.spyOn(apiClient, 'uploadResume').mockRejectedValue(
      new apiClient.ApiRequestError('The document could not be processed.', 422),
    )
    renderPage()

    await screen.findByRole('heading', { name: 'Your library is empty' })
    fireEvent.change(screen.getByLabelText('Resume file'), {
      target: { files: [createFile('resume.pdf', 10)] },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Upload resume' }))

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'The document could not be processed.',
    )
    expect(screen.getByText('Selected: resume.pdf')).toBeInTheDocument()
  })

  it('rejects unsupported extensions and files larger than 5 MB', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => Response.json([])))
    renderPage()
    await screen.findByRole('heading', { name: 'Your library is empty' })
    const fileInput = screen.getByLabelText('Resume file')

    fireEvent.change(fileInput, {
      target: { files: [createFile('resume.txt', 7)] },
    })
    expect(screen.getByText('Choose a PDF or DOCX file.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Upload resume' })).toBeDisabled()

    fireEvent.change(fileInput, {
      target: {
        files: [
          createFile('oversized.docx', 5 * 1024 * 1024 + 1),
        ],
      },
    })
    expect(screen.getByText('The file must be 5 MB or smaller.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Upload resume' })).toBeDisabled()
  })

  it('views extracted text and deletes a resume after confirmation', async () => {
    const fetchMock = vi.fn(async (request: Request) => {
      const { pathname } = new URL(request.url)
      if (request.method === 'DELETE') {
        return new Response(null, { status: 204 })
      }
      if (pathname.endsWith(`/${resume.id}`)) {
        return Response.json(resume)
      }
      return Response.json([resume])
    })
    vi.stubGlobal('fetch', fetchMock)
    renderPage()

    fireEvent.click(
      await screen.findByRole('button', { name: `View ${resume.filename}` }),
    )
    expect(await screen.findByText(/Software engineer with five years/)).toBeInTheDocument()
    expect(screen.getByRole('dialog')).toHaveAccessibleName(resume.filename)

    fireEvent.click(screen.getByRole('button', { name: 'Delete resume' }))
    expect(
      screen.getByRole('dialog', { name: 'Delete this resume?' }),
    ).toBeInTheDocument()
    fireEvent.click(
      screen.getByRole('button', { name: 'Delete resume' }),
    )

    expect(
      await screen.findByRole('heading', { name: 'Your library is empty' }),
    ).toBeInTheDocument()
    expect(fetchMock).toHaveBeenCalledWith(
      expect.objectContaining({ method: 'DELETE' }),
    )
  })
})
