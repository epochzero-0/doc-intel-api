import { Link } from 'react-router-dom'
import Logo from '../components/ui/Logo'
import { ButtonLink } from '../components/ui/Button'
import Results from '../components/Landing/Results'
import Story from '../components/Landing/Story'
import css from '../components/Landing/Landing.module.css'
import { useAuth } from '../hooks/useAuth'
import { demoExamples, type DemoAsk } from './demoExamples'

const REPO = 'https://github.com/epochzero-0/doc-intel-api'

const ASK: { policy: string; name: string }[] = [
  { policy: 'fwd', name: 'FWD Travel' },
  { policy: 'sc', name: 'Standard Chartered card cover' },
  { policy: 'amex', name: 'Amex My Travel Insurance' },
]

export default function Landing() {
  const { isAuthenticated } = useAuth()

  const buttons = (
    <div className="flex flex-wrap gap-2.5">
      <ButtonLink to="/demo" className="h-11 text-[0.9375rem]">
        Try the demo
      </ButtonLink>
      <ButtonLink to={isAuthenticated ? '/app' : '/register'} variant="ghost" className="h-11 text-[0.9375rem]">
        {isAuthenticated ? 'Open the app' : 'Use your own PDF'}
      </ButtonLink>
    </div>
  )

  return (
    <div className={css.landing}>
      <header className={`${css.wrap} ${css.top}`}>
        <Logo />
        <nav className="flex items-center gap-1 text-sm sm:gap-2" aria-label="Main">
          <Link to="/stats" className="rounded px-3 py-2 text-muted hover:text-ink">
            Results
          </Link>
          <a href={REPO} className="rounded px-3 py-2 text-muted hover:text-ink">
            GitHub
          </a>
          <ButtonLink to={isAuthenticated ? '/app' : '/login'} variant="quiet" size="sm">
            {isAuthenticated ? 'Open the app' : 'Sign in'}
          </ButtonLink>
        </nav>
      </header>

      <main>
        <Story buttons={buttons} />
        <Results resultsUrl={`${REPO}/blob/main/RESULTS.md`} />
        <section className={css.end} aria-labelledby="try">
          <div className={`${css.wrap} ${css.endGrid}`}>
            <div>
              <h2 id="try">Ask it something yourself.</h2>
              <p>Pick one of these, ask your own about seven real travel policies, or bring your own PDF.</p>
              {buttons}
            </div>
            <ul className={css.asks}>
              {ASK.map(({ policy, name }) => {
                const question = demoExamples[policy][0]
                return (
                  <li key={policy}>
                    <Link to="/demo" state={{ policy, question } satisfies DemoAsk}>
                      <span>
                        <small>{name}</small>
                        <q>{question}</q>
                      </span>
                      <i aria-hidden>→</i>
                    </Link>
                  </li>
                )
              })}
            </ul>
          </div>
        </section>
      </main>

      <footer className="border-t border-line text-sm text-muted">
        <div className={`${css.wrap} flex flex-wrap justify-between gap-x-6 gap-y-2 py-6`}>
          <span>FastAPI on AWS, Postgres with pgvector, React on Vercel.</span>
          <a href={REPO} className={css.link}>
            Source on GitHub
          </a>
        </div>
      </footer>
    </div>
  )
}
