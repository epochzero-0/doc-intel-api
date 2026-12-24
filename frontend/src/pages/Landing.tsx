import Logo from '../components/ui/Logo'
import { ButtonLink } from '../components/ui/Button'
import Stage from '../components/Landing/Stage'
import TestGrid from '../components/Landing/TestGrid'
import Trace from '../components/Landing/Trace'
import { useAuth } from '../hooks/useAuth'

const REPO = 'https://github.com/epochzero-0/doc-intel-api'

export default function Landing() {
  const { isAuthenticated } = useAuth()

  return (
    <div className="min-h-screen">
      <header className="mx-auto flex h-16 max-w-page items-center justify-between gap-4 px-4 sm:px-6">
        <Logo />
        <nav className="flex items-center gap-1 sm:gap-2" aria-label="Main">
          <a href={REPO} className="hidden rounded px-3 py-2 text-sm text-muted hover:text-ink sm:inline-block">
            GitHub
          </a>
          {isAuthenticated ? (
            <ButtonLink to="/app" size="sm">
              Open the app
            </ButtonLink>
          ) : (
            <ButtonLink to="/login" variant="quiet" size="sm">
              Sign in
            </ButtonLink>
          )}
        </nav>
      </header>

      <main>
        <section className="mx-auto max-w-page px-4 pb-20 pt-8 sm:px-6 sm:pt-12 lg:pb-28">
          <div className="mb-9 grid gap-6 lg:grid-cols-[1.3fr_0.7fr] lg:items-end">
            <h1 className="font-serif text-[clamp(2.5rem,5vw,4.25rem)] font-medium leading-[1.02] tracking-[-0.025em]">
              Ask a long PDF.
              <br />
              See <em className="mark mark-sweep font-normal [animation-delay:300ms]">where it says so.</em>
            </h1>
            <div className="grid gap-5">
              <p className="text-lg leading-snug text-muted">Every answer links to its page. If the document doesn't say, you're told.</p>
              <div className="flex flex-wrap gap-2.5">
                <ButtonLink to="/demo">Try the demo</ButtonLink>
                <ButtonLink to={isAuthenticated ? '/app' : '/register'} variant="ghost">
                  {isAuthenticated ? 'Open the app' : 'Use your own PDF'}
                </ButtonLink>
              </div>
            </div>
          </div>
          <Stage />
        </section>

        <section className="bg-ink text-paper" aria-labelledby="results">
          <div className="mx-auto max-w-page px-4 py-20 sm:px-6 lg:py-28">
            <TestGrid />
            <p className="mt-14 border-t border-paper/20 pt-6 text-paper/70">
              On a US tax guide it was never adjusted for, it went from 6 to 12 of 15.{' '}
              <a
                href={`${REPO}/blob/main/RESULTS.md`}
                className="rounded-sm text-paper underline decoration-paper/40 underline-offset-4 hover:decoration-paper"
              >
                Every score, and how it was marked
              </a>
            </p>
          </div>
        </section>

        <section className="mx-auto max-w-page px-4 py-20 sm:px-6 lg:py-28" aria-labelledby="how">
          <Trace />
        </section>
      </main>

      <footer className="border-t border-line">
        <div className="mx-auto flex max-w-page flex-wrap items-center justify-between gap-4 px-4 py-8 text-sm text-muted sm:px-6">
          <span>FastAPI on AWS, Postgres with pgvector, React on Vercel.</span>
          <a href={REPO} className="rounded-sm underline decoration-edge underline-offset-4 hover:text-ink hover:decoration-ink">
            Source on GitHub
          </a>
        </div>
      </footer>
    </div>
  )
}
