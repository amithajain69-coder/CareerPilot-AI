import { useState, type FormEvent } from 'react'
import { Link, Navigate, useNavigate } from 'react-router-dom'
import { getApiErrorMessage } from '../api/client'
import { useAuth } from '../auth/useAuth'
import { Button } from '../components/ui/Button'
import { Card } from '../components/ui/Card'
import { Input } from '../components/ui/Input'
import { ThemeToggle } from '../components/ui/ThemeToggle'
import { useToast } from '../components/ui/useToast'

interface AuthFormProps {
  mode: 'login' | 'register'
}

function AuthForm({ mode }: AuthFormProps) {
  const { login, register, status } = useAuth()
  const { showToast } = useToast()
  const navigate = useNavigate()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [pending, setPending] = useState(false)
  const isRegister = mode === 'register'

  if (status === 'authenticated') {
    return <Navigate replace to="/app" />
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setPending(true)
    try {
      if (isRegister) {
        await register(email, password)
      } else {
        await login(email, password)
      }
      navigate('/app', { replace: true })
    } catch (error) {
      showToast({
        title: isRegister ? 'Account could not be created' : 'Sign-in failed',
        message: getApiErrorMessage(
          error,
          isRegister
            ? 'Review your details and try again.'
            : 'Check your email and password and try again.',
        ),
        variant: 'error',
      })
    } finally {
      setPending(false)
    }
  }

  return (
    <main className="auth-page">
      <div className="auth-page__header">
        <Link aria-label="CareerPilot AI home" className="brand" to="/">
          <span aria-hidden="true" className="brand__mark">
            C
          </span>
          <span>CareerPilot</span>
        </Link>
        <ThemeToggle />
      </div>
      <Card className="auth-card" padding="large">
        <div className="auth-card__eyebrow">
          {isRegister ? 'START WITH A CLEAR PLAN' : 'WELCOME BACK'}
        </div>
        <h1 className="auth-card__title">
          {isRegister ? 'Create your account' : 'Sign in to your workspace'}
        </h1>
        <p className="auth-card__description">
          {isRegister
            ? 'Build stronger applications with a private career workspace.'
            : 'Pick up where you left off on your next application.'}
        </p>
        <form className="auth-form" onSubmit={(event) => void handleSubmit(event)}>
          <Input
            autoComplete="email"
            id={`${mode}-email`}
            label="Email address"
            onChange={(event) => setEmail(event.currentTarget.value)}
            required
            type="email"
            value={email}
          />
          <Input
            autoComplete={isRegister ? 'new-password' : 'current-password'}
            helperText={
              isRegister ? 'Use at least 12 characters.' : undefined
            }
            id={`${mode}-password`}
            label="Password"
            minLength={isRegister ? 12 : 1}
            onChange={(event) => setPassword(event.currentTarget.value)}
            required
            type="password"
            value={password}
          />
          <Button className="auth-form__submit" loading={pending} type="submit">
            {isRegister ? 'Create account' : 'Sign in'}
          </Button>
        </form>
        <p className="auth-card__switch">
          {isRegister ? 'Already have an account?' : 'New to CareerPilot?'}{' '}
          <Link to={isRegister ? '/login' : '/register'}>
            {isRegister ? 'Sign in' : 'Create an account'}
          </Link>
        </p>
      </Card>
      <p className="auth-page__privacy">
        Your resume data stays private to your account.
      </p>
    </main>
  )
}

export function LoginPage() {
  return <AuthForm mode="login" />
}

export function RegisterPage() {
  return <AuthForm mode="register" />
}

export function LandingPage() {
  const { status } = useAuth()
  const primaryPath = status === 'authenticated' ? '/app' : '/register'

  return (
    <main className="landing-page">
      <header className="landing-header">
        <Link aria-label="CareerPilot AI home" className="brand" to="/">
          <span aria-hidden="true" className="brand__mark">
            C
          </span>
          <span>CareerPilot</span>
        </Link>
        <nav aria-label="Account navigation" className="landing-header__nav">
          <ThemeToggle />
          {status !== 'authenticated' && (
            <Link className="landing-header__login" to="/login">
              Sign in
            </Link>
          )}
          <Link className="button button--primary" to={primaryPath}>
            {status === 'authenticated' ? 'Open workspace' : 'Get started'}
          </Link>
        </nav>
      </header>
      <section className="landing-hero">
        <div className="landing-hero__copy">
          <div className="eyebrow">
            <span aria-hidden="true" className="eyebrow__spark">
              ✳
            </span>
            A more intentional job search
          </div>
          <h1>
            Make your next
            <br />
            move <span>count.</span>
          </h1>
          <p>
            Bring your experience into focus. Build a clearer, more confident
            application for the roles you want.
          </p>
          <div className="landing-hero__actions">
            <Link className="button button--primary" to={primaryPath}>
              {status === 'authenticated'
                ? 'Go to your workspace'
                : 'Create your free account'}
              <span aria-hidden="true">→</span>
            </Link>
            {status !== 'authenticated' && (
              <Link className="button button--secondary" to="/demo">
                View demo
              </Link>
            )}
            <span className="landing-hero__note">
              Your experience. Your story.
            </span>
          </div>
        </div>
        <div aria-hidden="true" className="landing-visual">
          <div className="landing-visual__glow" />
          <div className="resume-preview">
            <div className="resume-preview__top">
              <span className="resume-preview__avatar" />
              <span className="resume-preview__identity">
                <span />
                <span />
              </span>
              <span className="resume-preview__spark">✳</span>
            </div>
            <div className="resume-preview__section">
              <span className="resume-preview__heading" />
              <span className="resume-preview__line resume-preview__line--wide" />
              <span className="resume-preview__line" />
              <span className="resume-preview__line resume-preview__line--short" />
            </div>
            <div className="resume-preview__section">
              <span className="resume-preview__heading" />
              <span className="resume-preview__line resume-preview__line--wide" />
              <span className="resume-preview__line" />
              <span className="resume-preview__line resume-preview__line--short" />
            </div>
            <div className="resume-preview__score">
              <span className="resume-preview__score-ring">✓</span>
              <span>
                <span className="resume-preview__score-label" />
                <span className="resume-preview__score-label resume-preview__score-label--short" />
              </span>
              <span className="resume-preview__badge">Ready to review</span>
            </div>
          </div>
          <div className="landing-visual__badge">
            <span aria-hidden="true">✦</span>
            Built around your real experience
          </div>
        </div>
      </section>
      <section aria-label="CareerPilot features" className="landing-features">
        <div>
          <span className="landing-features__number">01</span>
          <h2>Know your strengths</h2>
          <p>See clear, evidence-based insights from your resume.</p>
        </div>
        <div>
          <span className="landing-features__number">02</span>
          <h2>Find the right fit</h2>
          <p>Compare your experience with the roles you care about.</p>
        </div>
        <div>
          <span className="landing-features__number">03</span>
          <h2>Tell your story</h2>
          <p>Shape each application while keeping your facts yours.</p>
        </div>
      </section>
    </main>
  )
}
