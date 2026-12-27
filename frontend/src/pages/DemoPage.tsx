import { Link } from 'react-router-dom'
import { Card } from '../components/ui/Card'
import { ThemeToggle } from '../components/ui/ThemeToggle'

const SKILLS = [
  'User research',
  'Prototyping',
  'Figma',
  'Accessibility',
  'Design systems',
]

export function DemoPage() {
  return (
    <div className="demo-page">
      <header className="demo-header">
        <Link aria-label="CareerPilot AI home" className="brand" to="/">
          <span aria-hidden="true" className="brand__mark">
            C
          </span>
          <span>CareerPilot</span>
        </Link>
        <nav aria-label="Demo navigation" className="demo-header__actions">
          <ThemeToggle />
          <Link className="button button--primary" to="/register">
            Create an account
          </Link>
        </nav>
      </header>

      <main className="demo-main">
        <section aria-labelledby="demo-title" className="demo-intro">
          <div className="workspace-page__eyebrow">READ-ONLY DEMO</div>
          <h1 className="demo-title" id="demo-title">
            A fictional resume, in context.
          </h1>
          <p>
            Explore a sample profile made for this page. It is not a real
            person’s resume and is not uploaded, saved, scored, or sent to an
            AI service.
          </p>
          <div className="demo-notice" role="note">
            Fictional example · no account, API request, or analysis is created
          </div>
        </section>

        <div className="demo-grid">
          <Card className="demo-resume" padding="large">
            <div className="demo-resume__eyebrow">SAMPLE RESUME</div>
            <div className="demo-resume__identity">
              <div>
                <h2>Casey Rowan</h2>
                <p>Product designer · Portland, OR</p>
              </div>
              <span aria-label="Fictional profile" className="demo-badge">
                FICTIONAL
              </span>
            </div>
            <p className="demo-resume__contact">casey.rowan@example.test</p>

            <section className="demo-resume__section">
              <h3>Profile</h3>
              <p>
                Product designer focused on clear, accessible experiences for
                complex tools. This sample profile and all details below are
                invented for demonstration.
              </p>
            </section>

            <section className="demo-resume__section">
              <h3>Experience</h3>
              <article className="demo-role">
                <div className="demo-role__heading">
                  <h4>Product Designer</h4>
                  <span>2022–2025</span>
                </div>
                <p className="demo-role__company">Juniper Loop Studio · Fictional</p>
                <ul>
                  <li>
                    Planned moderated research sessions and summarized
                    usability findings.
                  </li>
                  <li>
                    Built interactive prototypes for a fictional scheduling
                    product.
                  </li>
                </ul>
              </article>
              <article className="demo-role">
                <div className="demo-role__heading">
                  <h4>Design Associate</h4>
                  <span>2020–2022</span>
                </div>
                <p className="demo-role__company">Moss Harbor Works · Fictional</p>
                <ul>
                  <li>
                    Maintained shared interface patterns and accessibility
                    notes.
                  </li>
                </ul>
              </article>
            </section>

            <section className="demo-resume__section">
              <h3>Skills</h3>
              <ul aria-label="Sample skills" className="demo-skills">
                {SKILLS.map((skill) => (
                  <li key={skill}>{skill}</li>
                ))}
              </ul>
            </section>

            <section className="demo-resume__section">
              <h3>Education</h3>
              <p>
                BDes, Interaction Design
                <br />
                Westridge College of Art · Fictional
              </p>
            </section>
          </Card>

          <aside aria-label="How to explore CareerPilot" className="demo-aside">
            <Card className="demo-info-card">
              <span aria-hidden="true" className="demo-info-card__icon">
                ✳
              </span>
              <h2>What this example shows</h2>
              <p>
                CareerPilot’s backend can analyze resume categories, estimate
                ATS compatibility, match resume evidence to a job description,
                and draft tailored changes for review.
              </p>
              <p className="demo-info-card__note">
                This read-only page does not run those tools or display
                computed results. AI-backed endpoints require an OpenAI key and
                model configured by the operator.
              </p>
            </Card>
            <Card className="demo-next-step">
              <div className="demo-resume__eyebrow">READY TO TRY IT?</div>
              <h2>Bring your own resume.</h2>
              <p>
                Create an account to upload, view, and delete your own PDF or
                DOCX resume in a private workspace.
              </p>
              <Link className="button button--primary" to="/register">
                Create your own account
                <span aria-hidden="true">→</span>
              </Link>
              <Link className="text-link" to="/">
                Back to CareerPilot
              </Link>
            </Card>
          </aside>
        </div>
      </main>
    </div>
  )
}
