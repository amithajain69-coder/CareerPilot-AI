import {
  useCallback,
  useMemo,
  useState,
  type ReactNode,
} from 'react'
import { Button } from './Button'
import {
  ToastContext,
  type ToastNotification,
} from './toast-context'

interface ToastItem extends ToastNotification {
  id: number
}

interface ToastProviderProps {
  children: ReactNode
}

let nextToastId = 0

export function Toast({
  title,
  message,
  variant = 'info',
  onDismiss,
}: ToastNotification & { onDismiss: () => void }) {
  const liveRole = variant === 'error' ? 'alert' : 'status'
  return (
    <div
      aria-live={variant === 'error' ? 'assertive' : 'polite'}
      className={`toast toast--${variant}`}
      role={liveRole}
    >
      <div className="toast__copy">
        <strong className="toast__title">{title}</strong>
        {message && <p className="toast__message">{message}</p>}
      </div>
      <Button
        aria-label="Dismiss notification"
        className="toast__close"
        onClick={onDismiss}
        variant="ghost"
      >
        <span aria-hidden="true">×</span>
      </Button>
    </div>
  )
}

export function ToastProvider({ children }: ToastProviderProps) {
  const [toasts, setToasts] = useState<ToastItem[]>([])
  const dismissToast = useCallback((id: number) => {
    setToasts((currentToasts) =>
      currentToasts.filter((toast) => toast.id !== id),
    )
  }, [])
  const showToast = useCallback(
    (notification: ToastNotification) => {
      const id = ++nextToastId
      setToasts((currentToasts) => [
        ...currentToasts,
        { ...notification, id },
      ])
      window.setTimeout(() => dismissToast(id), 6_000)
    },
    [dismissToast],
  )
  const value = useMemo(() => ({ showToast }), [showToast])

  return (
    <ToastContext.Provider value={value}>
      {children}
      <div
        aria-label="Notifications"
        className="toast-region"
        role="region"
      >
        {toasts.map(({ id, ...toast }) => (
          <Toast
            key={id}
            {...toast}
            onDismiss={() => dismissToast(id)}
          />
        ))}
      </div>
    </ToastContext.Provider>
  )
}
