import type { InputHTMLAttributes } from 'react'

interface InputProps extends Omit<InputHTMLAttributes<HTMLInputElement>, 'id'> {
  id: string
  label: string
  helperText?: string
  error?: string
}

export function Input({
  id,
  label,
  helperText,
  error,
  className = '',
  'aria-describedby': ariaDescribedBy,
  ...props
}: InputProps) {
  const helperId = helperText ? `${id}-help` : undefined
  const errorId = error ? `${id}-error` : undefined
  const describedBy = [ariaDescribedBy, helperId, errorId]
    .filter(Boolean)
    .join(' ')

  return (
    <div className="input-field">
      <label className="input-field__label" htmlFor={id}>
        {label}
      </label>
      <input
        {...props}
        aria-describedby={describedBy || undefined}
        aria-invalid={error ? true : undefined}
        className={`input-field__control ${className}`.trim()}
        id={id}
      />
      {helperText && (
        <span className="input-field__hint" id={helperId}>
          {helperText}
        </span>
      )}
      {error && (
        <span className="input-field__error" id={errorId}>
          {error}
        </span>
      )}
    </div>
  )
}
