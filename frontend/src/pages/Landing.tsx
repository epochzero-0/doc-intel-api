import { useState } from 'react'
import Logo from '../components/ui/Logo'
import { ButtonAnchor, ButtonLink } from '../components/ui/Button'
import AnswerText from '../components/Chat/AnswerText'
import { useAuth } from '../hooks/useAuth'
import { landingExample as ex } from './landingExample'

const REPO = 'https://github.com/epochzero-0/doc-intel-api'

const steps = [
  {
    title: 'Read',
    body: 'Your PDF, DOCX or TXT is split into passages that keep their heading, and the sentence that opens a list stays with its items. "Motorcycling" alone says nothing. Under "This policy does not cover" it does.',
  },
  {
    title: 'Search',
    body: 'Your question is searched as you typed it, and again in the words a formal document would use, so "scooter" can find "motorcycling". Each search goes by meaning and by keyword, in Postgres.',
  },
  {
    title: 'Sort',
    body: 'A small model reads the best 30 passages and puts the ones that settle the question first. The top five go on, with the opening of the document when you ask about one.',
  },
  {
    title: 'Answer',
    body: "Another call writes the answer from those passages only and cites each one by number. If they don't settle the question, it says so and gives the closest rule it found.",
  },
]

const place = (n: number) => {
  const { section, page } = ex.sources[n - 1]
  return `${section}, p. ${page}`
}

function Example() {
  const [focused, setFocused] = useState<number | null>(null)

  return (
    <figure className="min-w-0 rounded border border-line bg-paper">
      <figcaption className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 border-b border-line px-4 py-2.5">
        <span className="font-mono text-label uppercase text-muted">Example</span>
        <span className="font-mono text-xs text-muted">{ex.policy}</span>
      </figcaption>
      <div className="grid gap-4 p-4 sm:p-5">
        <p className="justify-self-end rounded bg-surface-2 px-3 py-2 text-sm">{ex.question}</p>
        <div className="grid gap-1.5">
          <div className="font-serif text-answer">
            <AnswerText text={ex.answer} citationLabel={place} onCitation={setFocused} />
          </div>
          <p className="text-xs text-muted">Click a number to see the passage it cites.</p>
        </div>
        <div className="grid gap-2 border-t border-line pt-4">
          <p className="font-mono text-label uppercase text-muted">Sources, in the insurer's PDF</p>
          <ol className="grid gap-1">
            {ex.sources.map((s, i) => (
              <li
                key={i}
                className={`-mx-2 grid grid-cols-[1.5rem_1fr] gap-x-2 rounded px-2 py-1.5 text-sm transition-colors ${
                  focused === i + 1 ? 'bg-hl-soft/60' : ''
                }`}
              >
                <span className="h-fit rounded-sm bg-hl-soft text-center font-mono text-xs leading-5 text-cite">{i + 1}</span>
                <span className="grid min-w-0 justify-items-start gap-0.5">
                  <a
                    href={`${ex.pdfUrl}#page=${s.page}`}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="rounded-sm font-medium underline decoration-edge underline-offset-4 hover:decoration-ink"
                  >
                    {place(i + 1)}
                    <span className="sr-only">, opens the policy PDF in a new tab</span>
                    <span aria-hidden> ↗</span>
                  </a>
                  <span className="text-muted">{s.text}</span>
                </span>
              </li>
            ))}
          </ol>
        </div>
      </div>
    </figure>
  )
}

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
            <>
              <ButtonLink to="/login" variant="quiet" size="sm">
                Sign in
              </ButtonLink>
              <ButtonLink to="/register" size="sm">
                Create account
              </ButtonLink>
            </>
          )}
        </nav>
      </header>

      <main>
        <section className="mx-auto grid max-w-page gap-12 px-4 pb-20 pt-10 sm:px-6 sm:pt-16 lg:grid-cols-[1.15fr_0.85fr] lg:items-center lg:gap-16 lg:pb-28">
          <div className="grid gap-6">
            <p className="font-mono text-label uppercase text-muted">Questions over your own documents</p>
            <h1 className="font-serif text-display font-medium">
              Ask your documents.{' '}
              <em className="mark mark-sweep font-normal [animation-delay:300ms]">See the passage</em>{' '}
              behind every answer.
            </h1>
            <p className="max-w-prose text-lg text-muted">
              Upload PDFs, Word files and text. Every answer cites the passages it came from, so you can check the
              source before you trust it.
            </p>
            <div className="grid gap-3">
              <div className="flex flex-wrap gap-3">
                {isAuthenticated ? (
                  <ButtonLink to="/app" size="lg">
                    Open the app
                  </ButtonLink>
                ) : (
                  <ButtonLink to="/register" size="lg">
                    Try it with your own PDF
                  </ButtonLink>
                )}
                <ButtonLink to="/demo" size="lg" variant="ghost">
                  Ask a real travel policy
                </ButtonLink>
                <ButtonAnchor href={REPO} size="lg" variant="ghost">
                  View on GitHub
                </ButtonAnchor>
              </div>
              <p className="text-sm text-muted">Free. PDF, DOCX or TXT, up to 5 MB and 100 pages. Only your account can see your documents.</p>
            </div>
          </div>

          <Example />
        </section>

        <section className="border-t border-line" aria-labelledby="how">
          <div className="mx-auto grid max-w-page gap-10 px-4 py-16 sm:px-6 lg:grid-cols-[0.6fr_1.4fr] lg:py-24">
            <div className="grid content-start gap-3">
              <h2 id="how" className="font-serif text-title font-medium">
                What happens to a question
              </h2>
              <p className="max-w-prose text-muted">
                Four steps. The passages panel shows what the answer was written from, so you can check it.
              </p>
            </div>
            <ol className="grid gap-px overflow-hidden rounded border border-line bg-line sm:grid-cols-2">
              {steps.map((s, i) => (
                <li key={s.title} className="grid content-start gap-2 bg-paper p-5">
                  <span className="font-mono text-xs text-muted">{i + 1}</span>
                  <h3 className="font-medium">{s.title}</h3>
                  <p className="text-sm leading-relaxed text-muted">{s.body}</p>
                </li>
              ))}
            </ol>
          </div>
        </section>

        <section className="border-t border-line" aria-labelledby="modes">
          <div className="mx-auto grid max-w-page gap-10 px-4 py-16 sm:px-6 lg:grid-cols-[0.6fr_1.4fr] lg:py-24">
            <h2 id="modes" className="font-serif text-title font-medium">
              Two ways to ask
            </h2>
            <dl className="grid gap-8 sm:grid-cols-2">
              <div className="grid content-start gap-2">
                <dt className="font-medium">Answer</dt>
                <dd className="text-muted">
                  A written answer with citations, next to the passages it came from. Click a citation to jump to its
                  passage.
                </dd>
              </div>
              <div className="grid content-start gap-2">
                <dt className="font-medium">Passages only</dt>
                <dd className="text-muted">
                  The search results and nothing else. No model writes anything, so it is fast and you read the source
                  text directly.
                </dd>
              </div>
            </dl>
          </div>
        </section>
      </main>

      <footer className="border-t border-line">
        <div className="mx-auto flex max-w-page flex-wrap items-center justify-between gap-4 px-4 py-8 text-sm text-muted sm:px-6">
          <span>FastAPI on AWS, Postgres with pgvector, React on Vercel.</span>
          <a href={REPO} className="rounded underline decoration-line underline-offset-4 hover:text-ink hover:decoration-ink">
            Source on GitHub
          </a>
        </div>
      </footer>
    </div>
  )
}
