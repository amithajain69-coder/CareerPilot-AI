import type { HTMLAttributes, ReactNode } from 'react'

interface CardProps extends HTMLAttributes<HTMLDivElement> {
  children: ReactNode
  padding?: 'compact' | 'default' | 'large'
}

export function Card({
  children,
  className = '',
  padding = 'default',
  ...props
}: CardProps) {
  return (
    <div
      {...props}
      className={`card card--${padding} ${className}`.trim()}
    >
      {children}
    </div>
  )
}
