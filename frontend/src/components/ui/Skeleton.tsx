interface SkeletonProps {
  className?: string
  variant?: 'text' | 'circle' | 'block'
}

export function Skeleton({
  className = '',
  variant = 'text',
}: SkeletonProps) {
  return (
    <span
      aria-hidden="true"
      className={`skeleton skeleton--${variant} ${className}`.trim()}
    />
  )
}
