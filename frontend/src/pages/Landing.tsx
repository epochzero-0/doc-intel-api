import { useState } from 'react'
import Logo from '../components/ui/Logo'
import { ButtonLink } from '../components/ui/Button'
import AnswerText from '../components/Chat/AnswerText'
import { useAuth } from '../hooks/useAuth'
import { examples, results } from './landingExample'

const REPO = 'https://github.com/epochzero-0/doc-intel-api'
const LINK = 'rounded-sm underline decoration-edge underline-offset-4 hover:decoration-ink'

const steps = [
  {
    title: 'Read',
    body: 'The file is split into passages. Each keeps its heading, and a list item keeps the sentence that opens its list.',
  },
  {
    title: 'Search',
    body: 'Your question is searched as you typed it, and again in the words a formal document would use. "Scooter" can find "motorcycling".',
  },
  {
    title: 'Sort',
    body: 'A small model reads the best 30 passages and puts the ones that settle the question first.',
  },
  {
    title: 'Answer',
    body: "The answer is written from the top passages only, and cites them by number. If they don't settle it, it says so.",
  },
]

function Example() {
  const [id, setId] = useState(examples[0].id)
  const [focused, setFocused] = useState<number | null>(null)
  const ex = examples.find((e) => e.id === id)!
  const place = (n: number) => `${ex.sources[n - 1].section}, p. ${ex.sources[n - 1].page}`

  return (
    <figure className="min-w-0 rounded border border-line bg-paper">
      <figcaption className="grid gap-2.5 border-b border-line px-4 py-3">
        <div role="radiogroup" aria-label="Example" className="flex w-fit rounded border border-line p-0.5">
          {examples.map((e) => (
            <button
              key={e.id}
              type="button"
              role="radio"
              aria-checked={e.id === id}
              onClick={() => {
                setId(e.id)
                setFocused(null)
              }}
              className={`h-8 rounded-sm px-3 text-xs font-medium transition-colors ${
                e.id === id ? 'bg-ink text-paper' : 'text-muted hover:text-ink'
              }`}
            >
              {e.tab}
            </button>
          ))}
        </div>
        <span className="font-mono text-xs text-muted">{ex.document}</span>
      </figcaption>
      <div className="grid content-start gap-4 p-4 sm:p-5 lg:min-h-[27rem]">
        <p className="justify-self-end rounded bg-surface-2 px-3 py-2 text-sm">{ex.question}</p>
        <div className="grid gap-1.5">
          <div className="font-serif text-answer">
            <AnswerText key={ex.id} text={ex.answer} citationLabel={place} onCitation={setFocused} />
          </div>
          <p className="text-xs text-muted">Click a number to see the passage it cites.</p>
        </div>
        <div className="grid gap-2 border-t border-line pt-4">
          <p className="font-mono text-label uppercase text-muted">Sources, in the original PDF</p>
          <ol className="grid gap-1">
            {ex.sources.map((s, i) => (
              <li
                key={`${ex.id}-${i}`}
                className={`-mx-2 grid grid-cols-[1.5rem_1fr] gap-x-2 rounded px-2 py-1.5 text-sm transition-colors ${
                  focused === i + 1 ? 'bg-hl-soft/60' : ''
                }`}
              >
                <span className="h-fit rounded-sm bg-hl-soft text-center font-mono text-xs leading-5 text-cite">{i + 1}</span>
                <span className="grid min-w-0 justify-items-start gap-0.5">
                  <a href={`${ex.pdfUrl}#page=${s.page}`} target="_blank" rel="noopener noreferrer" className={`font-medium ${LINK}`}>
                    {place(i + 1)}
                    <span className="sr-only">, opens the PDF in a new tab</span>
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

// One block for each question, highlighted if the answer was right
function Score({ label, right, total }: { label: string; right: number; total: number }) {
  return (
    <div className="grid grid-cols-[3.5rem_1fr] items-center gap-x-4 gap-y-1 sm:grid-cols-[3.5rem_1fr_5.5rem]">
      <span className="text-sm text-muted">{label}</span>
      <span className="flex gap-[3px]" aria-hidden>
        {Array.from({ length: total }, (_, i) => (
          <span key={i} className={`h-6 max-w-5 flex-1 rounded-sm ${i < right ? 'bg-hl' : 'bg-surface-2'}`} />
        ))}
      </span>
      <span className="col-start-2 font-medium tabular-nums sm:col-start-3">
        {right} of {total}
      </span>
    </div>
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
              <ButtonLink to="/register" variant="ghost" size="sm">
                Create account
              </ButtonLink>
            </>
          )}
        </nav>
      </header>

      <main>
        <section className="mx-auto grid max-w-page gap-12 px-4 pb-20 pt-10 sm:px-6 sm:pt-16 lg:grid-cols-[1.1fr_0.9fr] lg:items-center lg:gap-16 lg:pb-24">
          <div className="grid gap-6">
            <h1 className="font-serif text-display font-medium">
              Ask your documents.{' '}
              <em className="mark mark-sweep font-normal [animation-delay:300ms]">See the passage</em>{' '}
              behind every answer.
            </h1>
            <p className="max-w-prose text-lg text-muted">
              Ask a long PDF a question in your own words. The answer shows the page it came from, and if the document
              doesn't settle it, you're told that instead of getting a guess.
            </p>
            <div className="grid gap-3">
              <div className="flex flex-wrap gap-3">
                <ButtonLink to="/demo" size="lg">
                  Try the demo
                </ButtonLink>
                <ButtonLink to={isAuthenticated ? '/app' : '/register'} size="lg" variant="ghost">
                  {isAuthenticated ? 'Open the app' : 'Use your own PDF'}
                </ButtonLink>
              </div>
              <p className="max-w-prose text-sm text-muted">
                The demo has seven real travel policies and needs no account. Your own files can be PDF, DOCX or TXT, up
                to 5 MB and 100 pages.
              </p>
            </div>
          </div>

          <Example />
        </section>

        <section className="border-t border-line" aria-labelledby="results">
          <div className="mx-auto grid max-w-page gap-10 px-4 py-16 sm:px-6 lg:grid-cols-[0.6fr_1.4fr] lg:py-24">
            <div className="grid content-start gap-3">
              <h2 id="results" className="font-serif text-title font-medium">
                How often is it right?
              </h2>
              <p className="max-w-prose text-muted">
                Each block is one question. It's highlighted if the answer was right. For questions the document can't
                answer, right means saying so.
              </p>
              <a href={`${REPO}/blob/main/RESULTS.md`} className={`w-fit text-sm ${LINK}`}>
                Every score, and how it was marked
              </a>
            </div>
            <div className="grid gap-10">
              {results.map((r) => (
                <div key={r.document} className="grid gap-3">
                  <div>
                    <h3 className="font-medium">{r.document}</h3>
                    <p className="text-sm text-muted">{r.note}</p>
                  </div>
                  <Score label="Before" right={r.before} total={r.total} />
                  <Score label="Now" right={r.now} total={r.total} />
                </div>
              ))}
              <div className="grid gap-2 border-t border-line pt-6">
                <h3 className="font-medium">One it got wrong</h3>
                <p className="max-w-prose text-muted">
                  Asked if you can claim actual car costs this year and switch to the mileage rate next year, it said
                  yes. For a car you own, the tax guide says you have to choose the mileage rate in the first year. It
                  had found the right passage and misread it, so open the page before you rely on an answer.
                </p>
              </div>
            </div>
          </div>
        </section>

        <section className="border-t border-line" aria-labelledby="how">
          <div className="mx-auto grid max-w-page gap-10 px-4 py-16 sm:px-6 lg:grid-cols-[0.6fr_1.4fr] lg:py-24">
            <h2 id="how" className="font-serif text-title font-medium">
              What happens to a question
            </h2>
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
      </main>

      <footer className="border-t border-line">
        <div className="mx-auto flex max-w-page flex-wrap items-center justify-between gap-4 px-4 py-8 text-sm text-muted sm:px-6">
          <span>FastAPI on AWS, Postgres with pgvector, React on Vercel.</span>
          <a href={REPO} className={`hover:text-ink ${LINK}`}>
            Source on GitHub
          </a>
        </div>
      </footer>
    </div>
  )
}
