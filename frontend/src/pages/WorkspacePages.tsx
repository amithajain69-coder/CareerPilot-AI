import { Link } from 'react-router-dom'
import { Card } from '../components/ui/Card'

interface SectionPageProps {
  title: string
  eyebrow: string
  description: string
}

function SectionPage({ title, eyebrow, description }: SectionPageProps) {
  return (
    <section className="workspace-page">
      <div className="workspace-page__eyebrow">{eyebrow}</div>
      <h1 className="workspace-page__title">{title}</h1>
      <p className="workspace-page__description">{description}</p>
      <Card className="workspace-empty">
        <span aria-hidden="true" className="workspace-empty__mark">
          ✳
        </span>
        <h2>Your workspace is ready</h2>
        <p>
          This area is ready for your career data. Your information will stay
          organized here as you build your application.
        </p>
      </Card>
    </section>
  )
}

export function DashboardPage() {
  return (
    <section className="workspace-page">
      <div className="workspace-page__eyebrow">OVERVIEW</div>
      <h1 className="workspace-page__title">Your next move starts here.</h1>
      <p className="workspace-page__description">
        Keep your experience, role research, and application work in one
        thoughtful workspace.
      </p>
      <div className="dashboard-grid">
        <Card className="dashboard-card dashboard-card--accent">
          <span className="dashboard-card__icon" aria-hidden="true">
            ▤
          </span>
          <h2>Your resume</h2>
          <p>Keep your experience ready to shape for the roles ahead.</p>
          <Link className="text-link" to="/app/resumes">
            Open resumes <span aria-hidden="true">→</span>
          </Link>
        </Card>
        <Card className="dashboard-card">
          <span className="dashboard-card__icon dashboard-card__icon--green" aria-hidden="true">
            ⌕
          </span>
          <h2>Role matching</h2>
          <p>Explore how your experience connects to a job description.</p>
          <Link className="text-link" to="/app/matches">
            Explore matching <span aria-hidden="true">→</span>
          </Link>
        </Card>
        <Card className="dashboard-card">
          <span className="dashboard-card__icon dashboard-card__icon--gold" aria-hidden="true">
            ◌
          </span>
          <h2>Resume insights</h2>
          <p>Get a clearer view of what your resume already communicates.</p>
          <Link className="text-link" to="/app/analysis">
            View insights <span aria-hidden="true">→</span>
          </Link>
        </Card>
      </div>
      <div className="dashboard-note">
        <span aria-hidden="true">✦</span>
        <p>
          CareerPilot works with the experience you provide. It won’t invent
          facts on your behalf.
        </p>
      </div>
    </section>
  )
}

export function MatchesPage() {
  return (
    <SectionPage
      description="Compare a role's requirements with evidence from your resume."
      eyebrow="ROLE RESEARCH"
      title="Job matching"
    />
  )
}

export function AnalysisPage() {
  return (
    <SectionPage
      description="Review structured insights and ATS compatibility estimates."
      eyebrow="RESUME INSIGHTS"
      title="Analysis"
    />
  )
}

export function NotFoundPage() {
  return (
    <section className="workspace-page">
      <div className="workspace-page__eyebrow">404</div>
      <h1 className="workspace-page__title">This page wandered off.</h1>
      <p className="workspace-page__description">
        The page you’re looking for isn’t here.
      </p>
      <Link className="button button--secondary" to="/">
        Return to CareerPilot
      </Link>
    </section>
  )
}
