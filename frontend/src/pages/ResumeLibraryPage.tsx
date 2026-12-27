import { useState, type ChangeEvent, type FormEvent } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Button } from '../components/ui/Button'
import { Card } from '../components/ui/Card'
import { Input } from '../components/ui/Input'
import { Modal } from '../components/ui/Modal'
import { Skeleton } from '../components/ui/Skeleton'
import { useToast } from '../components/ui/useToast'
import {
  api,
  getApiErrorMessage,
  requireApiData,
  uploadResume,
  type ResumeResponse,
} from '../api/client'
import { useAuth } from '../auth/useAuth'

const MAX_RESUME_SIZE_BYTES = 5 * 1024 * 1024
const RESUME_LIST_LIMIT = 100

type ResumeListItem = Pick<ResumeResponse, 'id' | 'filename' | 'created_at'>

function toListItem(resume: ResumeResponse): ResumeListItem {
  return {
    id: resume.id,
    filename: resume.filename,
    created_at: resume.created_at,
  }
}

function validateResumeFile(file: File): string | undefined {
  if (!/\.(pdf|docx)$/i.test(file.name)) {
    return 'Choose a PDF or DOCX file.'
  }
  if (file.size > MAX_RESUME_SIZE_BYTES) {
    return 'The file must be 5 MB or smaller.'
  }
  return undefined
}

function formatUploadDate(value: string): string {
  const timestamp = Date.parse(value)
  if (!Number.isFinite(timestamp)) {
    return 'Date unavailable'
  }
  return new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' }).format(
    timestamp,
  )
}

function getResumeFormat(filename: string): string {
  return filename.toLowerCase().endsWith('.docx') ? 'DOCX' : 'PDF'
}

export function ResumeLibraryPage() {
  const { user } = useAuth()
  const { showToast } = useToast()
  const queryClient = useQueryClient()
  const [selectedFile, setSelectedFile] = useState<File | null>(null)
  const [fileInputKey, setFileInputKey] = useState(0)
  const [uploadError, setUploadError] = useState<string | null>(null)
  const [viewingResumeId, setViewingResumeId] = useState<string | null>(null)
  const [deleteTarget, setDeleteTarget] = useState<ResumeListItem | null>(null)
  const [deleteError, setDeleteError] = useState<string | null>(null)

  const listQueryKey = ['resumes', user?.id] as const
  const resumesQuery = useQuery({
    queryKey: listQueryKey,
    queryFn: async () => {
      const result = await api.GET('/api/v1/resumes', {
        params: { query: { offset: 0, limit: RESUME_LIST_LIMIT } },
      })
      const resumes = requireApiData(
        result.data,
        result.error,
        result.response,
        'Could not load your resumes.',
      )
      return resumes.map(toListItem)
    },
    enabled: Boolean(user),
    gcTime: 0,
    retry: false,
  })

  const resumeQuery = useQuery({
    queryKey: ['resume', user?.id, viewingResumeId],
    queryFn: async () => {
      if (!viewingResumeId) {
        throw new Error('Select a resume to view it.')
      }
      const result = await api.GET('/api/v1/resumes/{resource_id}', {
        params: { path: { resource_id: viewingResumeId } },
      })
      return requireApiData(
        result.data,
        result.error,
        result.response,
        'Could not load this resume.',
      )
    },
    enabled: Boolean(user && viewingResumeId),
    retry: false,
    gcTime: 0,
  })

  const uploadMutation = useMutation({
    mutationFn: async (file: File) => toListItem(await uploadResume(file)),
    gcTime: 0,
    onSuccess: (resume) => {
      queryClient.setQueryData<ResumeListItem[]>(listQueryKey, (current) => {
        const updated = [resume, ...(current ?? []).filter((item) => item.id !== resume.id)]
        return updated
          .sort(
            (first, second) =>
              Date.parse(second.created_at) - Date.parse(first.created_at),
          )
          .slice(0, RESUME_LIST_LIMIT)
      })
      setSelectedFile(null)
      setUploadError(null)
      setFileInputKey((current) => current + 1)
      showToast({
        title: 'Resume uploaded',
        message: `${resume.filename} is ready in your library.`,
        variant: 'success',
      })
    },
    onError: (error: unknown) => {
      setUploadError(
        getApiErrorMessage(error, 'The resume could not be uploaded.'),
      )
    },
  })

  const deleteMutation = useMutation({
    mutationFn: async (resourceId: string) => {
      const result = await api.DELETE('/api/v1/resumes/{resource_id}', {
        params: { path: { resource_id: resourceId } },
      })
      if (!result.response.ok) {
        requireApiData(
          result.data,
          result.error,
          result.response,
          'Could not delete this resume.',
        )
      }
    },
    onSuccess: (_, resourceId) => {
      queryClient.setQueryData<ResumeListItem[]>(listQueryKey, (current) =>
        current?.filter((resume) => resume.id !== resourceId) ?? [],
      )
      queryClient.removeQueries({
        queryKey: ['resume', user?.id, resourceId],
        exact: true,
      })
      setDeleteTarget(null)
      setDeleteError(null)
      if (viewingResumeId === resourceId) {
        setViewingResumeId(null)
      }
      showToast({
        title: 'Resume deleted',
        message: 'The resume has been removed from your library.',
        variant: 'success',
      })
    },
    onError: (error: unknown) => {
      setDeleteError(
        getApiErrorMessage(error, 'Could not delete this resume.'),
      )
    },
  })

  function handleFileChange(event: ChangeEvent<HTMLInputElement>) {
    setSelectedFile(event.currentTarget.files?.[0] ?? null)
    setUploadError(null)
  }

  function handleUpload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!selectedFile || validateResumeFile(selectedFile)) {
      return
    }
    setUploadError(null)
    uploadMutation.mutate(selectedFile)
  }

  function requestDelete(resume: ResumeListItem) {
    setViewingResumeId(null)
    setDeleteTarget(resume)
    setDeleteError(null)
  }

  const fileValidationError = selectedFile
    ? validateResumeFile(selectedFile)
    : undefined
  const resumes = resumesQuery.data ?? []

  return (
    <section aria-labelledby="resume-library-title" className="workspace-page">
      <div className="workspace-page__eyebrow">YOUR DOCUMENTS</div>
      <h1 className="workspace-page__title" id="resume-library-title">
        Resume library
      </h1>
      <p className="workspace-page__description">
        Keep your source resumes organized and ready for your next application.
        Upload a PDF or DOCX file up to 5 MB.
      </p>

      <Card className="resume-upload-card">
        <div className="resume-section-heading">
          <div>
            <h2>Add a resume</h2>
            <p>
              Keep a source copy for analysis and matching, and remove it
              anytime.
            </p>
          </div>
          <span aria-hidden="true" className="resume-upload-card__icon">
            ↑
          </span>
        </div>
        <form className="resume-upload-form" onSubmit={handleUpload}>
          <Input
            accept=".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            disabled={uploadMutation.isPending}
            error={fileValidationError}
            helperText="PDF or DOCX · 5 MB maximum"
            id="resume-file"
            key={fileInputKey}
            label="Resume file"
            onChange={handleFileChange}
            type="file"
          />
          {uploadError && (
            <p className="resume-upload-form__error" role="alert">
              {uploadError}
            </p>
          )}
          <div className="resume-upload-form__actions">
            {selectedFile && (
              <span className="resume-upload-form__filename">
                Selected: {selectedFile.name}
              </span>
            )}
            <Button
              disabled={
                !selectedFile ||
                Boolean(fileValidationError) ||
                uploadMutation.isPending
              }
              loading={uploadMutation.isPending}
              type="submit"
            >
              Upload resume
            </Button>
          </div>
        </form>
      </Card>

      <section aria-labelledby="resume-list-title" className="resume-library-list">
        <div className="resume-section-heading">
          <div>
            <h2 id="resume-list-title">Your resumes</h2>
            {!resumesQuery.isPending && !resumesQuery.isError && (
              <p>
                {resumes.length} {resumes.length === 1 ? 'file' : 'files'}
              </p>
            )}
          </div>
        </div>

        {resumesQuery.isPending && (
          <div
            aria-busy="true"
            aria-label="Loading resumes"
            className="resume-skeleton-list"
            role="status"
          >
            {[0, 1, 2].map((item) => (
              <Card className="resume-skeleton-card" key={item}>
                <Skeleton className="resume-skeleton-card__icon" variant="block" />
                <div className="resume-skeleton-card__copy">
                  <Skeleton className="resume-skeleton-card__title" />
                  <Skeleton className="resume-skeleton-card__date" />
                </div>
              </Card>
            ))}
          </div>
        )}

        {resumesQuery.isError && (
          <Card className="resume-state-card" role="alert">
            <span aria-hidden="true" className="resume-state-card__mark">
              !
            </span>
            <h3>We couldn’t load your resumes</h3>
            <p>
              {getApiErrorMessage(
                resumesQuery.error,
                'Please check your connection and try again.',
              )}
            </p>
            <Button
              disabled={resumesQuery.isFetching}
              loading={resumesQuery.isFetching}
              onClick={() => void resumesQuery.refetch()}
              variant="secondary"
            >
              Try again
            </Button>
          </Card>
        )}

        {!resumesQuery.isPending &&
          !resumesQuery.isError &&
          resumes.length === 0 && (
            <Card className="resume-state-card">
              <span aria-hidden="true" className="resume-state-card__mark">
                ▤
              </span>
              <h3>Your library is empty</h3>
              <p>
                Upload your first resume to review its extracted text and use it
                for analysis and job matching.
              </p>
            </Card>
          )}

        {!resumesQuery.isPending && !resumesQuery.isError && resumes.length > 0 && (
          <ul aria-label="Uploaded resumes" className="resume-list">
            {resumes.map((resume) => (
              <li key={resume.id}>
                <Card className="resume-card">
                  <div aria-hidden="true" className="resume-card__file-mark">
                    {getResumeFormat(resume.filename)}
                  </div>
                  <div className="resume-card__details">
                    <h3 className="resume-card__filename">{resume.filename}</h3>
                    <p>Uploaded {formatUploadDate(resume.created_at)}</p>
                  </div>
                  <div className="resume-card__actions">
                    <Button
                      aria-label={`View ${resume.filename}`}
                      onClick={() => setViewingResumeId(resume.id)}
                      variant="secondary"
                    >
                      View
                    </Button>
                    <Button
                      aria-label={`Delete ${resume.filename}`}
                      onClick={() => requestDelete(resume)}
                      variant="ghost"
                    >
                      Delete
                    </Button>
                  </div>
                </Card>
              </li>
            ))}
          </ul>
        )}
      </section>

      <Modal
        onClose={() => setViewingResumeId(null)}
        open={Boolean(viewingResumeId)}
        title={resumeQuery.data?.filename ?? 'Resume details'}
      >
        {resumeQuery.isPending && (
          <div aria-busy="true" className="resume-detail-loading" role="status">
            <Skeleton />
            <Skeleton />
            <Skeleton />
            <Skeleton className="resume-detail-loading__block" variant="block" />
          </div>
        )}
        {resumeQuery.isError && (
          <div className="resume-detail-error" role="alert">
            <p>
              {getApiErrorMessage(
                resumeQuery.error,
                'Could not load this resume. Please try again.',
              )}
            </p>
            <Button
              disabled={resumeQuery.isFetching}
              loading={resumeQuery.isFetching}
              onClick={() => void resumeQuery.refetch()}
              variant="secondary"
            >
              Try again
            </Button>
          </div>
        )}
        {resumeQuery.data && (
          <div className="resume-detail">
            <div className="resume-detail__meta">
              <span className="resume-format-tag">
                {getResumeFormat(resumeQuery.data.filename)}
              </span>
              <span>Uploaded {formatUploadDate(resumeQuery.data.created_at)}</span>
            </div>
            <p className="resume-detail__privacy">
              Original extracted text is shown only while this view is open.
            </p>
            {resumeQuery.data.extracted_text ? (
              <pre className="resume-detail__text">
                {resumeQuery.data.extracted_text}
              </pre>
            ) : (
              <p className="resume-detail__empty">
                No extracted text is available for this resume.
              </p>
            )}
            <div className="resume-detail__actions">
              <Button
                onClick={() => requestDelete(toListItem(resumeQuery.data))}
                variant="danger"
              >
                Delete resume
              </Button>
            </div>
          </div>
        )}
      </Modal>

      <Modal
        onClose={() => setDeleteTarget(null)}
        open={Boolean(deleteTarget)}
        title="Delete this resume?"
      >
        <div className="resume-delete-confirmation">
          <p>
            {deleteTarget
              ? `“${deleteTarget.filename}” will be permanently removed from your library.`
              : 'This resume will be permanently removed from your library.'}
          </p>
          {deleteError && <p className="resume-detail-error__message" role="alert">{deleteError}</p>}
          <div className="resume-delete-confirmation__actions">
            <Button
              disabled={deleteMutation.isPending}
              onClick={() => setDeleteTarget(null)}
              variant="secondary"
            >
              Cancel
            </Button>
            <Button
              disabled={!deleteTarget || deleteMutation.isPending}
              loading={deleteMutation.isPending}
              onClick={() => {
                if (deleteTarget) {
                  deleteMutation.mutate(deleteTarget.id)
                }
              }}
              variant="danger"
            >
              Delete resume
            </Button>
          </div>
        </div>
      </Modal>
    </section>
  )
}
