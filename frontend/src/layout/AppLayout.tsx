import { Link, NavLink, Outlet, useNavigate } from 'react-router-dom'
import { useAuth } from '../auth/useAuth'
import { Button } from '../components/ui/Button'
import { ThemeToggle } from '../components/ui/ThemeToggle'
import { useToast } from '../components/ui/useToast'

const NAVIGATION_ITEMS = [
  { label: 'Overview', to: '/app', end: true, icon: '◫' },
  { label: 'Resumes', to: '/app/resumes', end: false, icon: '▤' },
  { label: 'Job matching', to: '/app/matches', end: false, icon: '⌕' },
  { label: 'Analysis', to: '/app/analysis', end: false, icon: '◌' },
]

export function AppLayout() {
  const { logout, user } = useAuth()
  const { showToast } = useToast()
  const navigate = useNavigate()

  async function handleLogout() {
    try {
      await logout()
      navigate('/', { replace: true })
    } catch (error) {
      showToast({
        title: 'Could not sign out',
        message:
          error instanceof Error
            ? error.message
            : 'The server could not end the session. Please try again.',
        variant: 'error',
      })
    }
  }

  return (
    <div className="app-shell">
      <aside className="app-sidebar">
        <Link aria-label="CareerPilot AI home" className="brand" to="/app">
          <span aria-hidden="true" className="brand__mark">
            C
          </span>
          <span>CareerPilot</span>
        </Link>
        <div className="sidebar-label">WORKSPACE</div>
        <nav aria-label="Workspace navigation" className="sidebar-nav">
          {NAVIGATION_ITEMS.map(({ end, icon, label, to }) => (
            <NavLink
              end={end}
              key={to}
              className={({ isActive }) =>
                `sidebar-nav__link${isActive ? ' is-active' : ''}`
              }
              to={to}
            >
              <span aria-hidden="true" className="sidebar-nav__icon">
                {icon}
              </span>
              <span>{label}</span>
            </NavLink>
          ))}
        </nav>
        <div className="sidebar-footer">
          <div className="account-summary">
            <span aria-hidden="true" className="account-summary__avatar">
              {user?.email.slice(0, 1).toUpperCase() ?? 'U'}
            </span>
            <span className="account-summary__email">{user?.email}</span>
          </div>
          <ThemeToggle className="sidebar-action" />
          <Button
            className="sidebar-action"
            onClick={() => void handleLogout()}
            variant="ghost"
          >
            <span aria-hidden="true">↗</span>
            <span>Sign out</span>
          </Button>
        </div>
      </aside>
      <div className="app-main">
        <header className="app-topbar">
          <div className="app-topbar__eyebrow">YOUR CAREER WORKSPACE</div>
          <div aria-hidden="true" className="app-topbar__status">
            <span className="status-dot" />
            Private workspace
          </div>
        </header>
        <main className="app-content">
          <Outlet />
        </main>
      </div>
    </div>
  )
}
