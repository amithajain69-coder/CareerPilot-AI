import { Button } from './Button'
import { useTheme } from '../../theme/useTheme'

interface ThemeToggleProps {
  className?: string
}

export function ThemeToggle({ className = '' }: ThemeToggleProps) {
  const { theme, toggleTheme } = useTheme()
  const nextTheme = theme === 'light' ? 'dark' : 'light'

  return (
    <Button
      aria-label={`Use ${nextTheme} theme`}
      className={`theme-toggle ${className}`.trim()}
      onClick={toggleTheme}
      variant="ghost"
    >
      <span aria-hidden="true" className="theme-toggle__icon">
        {theme === 'light' ? '◐' : '☼'}
      </span>
      <span className="theme-toggle__label">Use {nextTheme} theme</span>
    </Button>
  )
}
