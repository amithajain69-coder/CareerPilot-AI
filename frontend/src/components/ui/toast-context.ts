import { createContext } from 'react'

export type ToastVariant = 'success' | 'error' | 'info'

export interface ToastNotification {
  title: string
  message?: string
  variant?: ToastVariant
}

export interface ToastContextValue {
  showToast: (notification: ToastNotification) => void
}

export const ToastContext = createContext<ToastContextValue | null>(null)
