import { useEffect, useRef, useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { errorMessage } from '../api/errors'
import DemoTurnView from '../components/Demo/DemoTurnView'
import { Button, ButtonLink } from '../components/ui/Button'
import Logo from '../components/ui/Logo'
import Working from '../components/ui/Working'
import { useDemo } from '../hooks/useDemo'
import type { DemoTurn } from '../types'
import { demoExamples, type DemoAsk } from './demoExamples'

const MAX_LENGTH = 500

function announcement(turn: DemoTurn | undefined) {
  if (!turn) return ''
  if (turn.status === 'working') return 'Reading the document'
  if (turn.status === 'error') return turn.error ?? ''
  const text = turn.result?.answer.replace(/\s*\[\d+(?:\s*,\s*\d+)*\]/g, '') ?? ''
  return turn.result?.refused ? `The document doesn't settle this. ${text}` : `Answer: ${text}`
}

export default function Demo() {
  const { policies, turns, current, ask, retry, remaining, isWorking } = useDemo()
  const navigate = useNavigate()
  const arrivedWith = useLocation().state as DemoAsk | null
  const [policyId, setPolicyId] = useState(arrivedWith?.policy ?? '')
  const [question, setQuestion] = useState(arrivedWith?.question ?? '')
  const asked = useRef(false)
  const resultsRef = useRef<HTMLElement>(null)

  const list = policies.data ?? []
  const policy = list.find((p) => p.id === policyId) ?? list[0]
  const examples = (policy && demoExamples[policy.id]) ?? []
  const latest = turns[0]
  const canAsk = !!policy && !isWorking

  useEffect(() => {
    const previous = document.title
    document.title = 'Ask a long document | Doc Intel'
    return () => {
      document.title = previous
    }
  }, [])

  // On a phone the answers sit below the form, so bring them up when a question goes out.
  useEffect(() => {
    const el = resultsRef.current
    if (!latest || !el) return
    const { top } = el.getBoundingClientRect()
    if (top < 0 || top > window.innerHeight / 2) el.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }, [latest])

  const submit = (text: string) => {
    if (!text.trim() || !canAsk) return
    ask(policy, text.trim())
  }

  // Once the policies are in, ask what the link carried, and drop it so a reload doesn't ask again.
  useEffect(() => {
    if (!arrivedWith || !policy || asked.current) return
    asked.current = true
    if (policy.id === arrivedWith.policy) ask(policy, arrivedWith.question)
    navigate('/demo', { replace: true, state: null })
  }, [arrivedWith, policy, ask, navigate])

  return (
    <div className="min-h-screen">
      <header className="mx-auto flex h-16 max-w-page items-center justify-between gap-4 px-4 sm:px-6">
        <Logo />
        <nav className="flex items-center" aria-label="Main">
          <ButtonLink to="/stats" variant="quiet" size="sm">
            Results
          </ButtonLink>
          <ButtonLink to="/register" variant="quiet" size="sm">
            Use your own PDF
          </ButtonLink>
        </nav>
      </header>

      <p role="note" className="sticky top-0 z-10 border-y border-line bg-surface px-4 py-2 text-center text-sm">
        Unofficial. Shows what a document says. Your insurer or tax office decides.
      </p>

      {/* The scroll margin keeps a focused control clear of the line above. */}
      <main className="mx-auto grid max-w-page gap-10 px-4 pb-20 pt-8 sm:px-6 sm:pt-12 lg:grid-cols-[0.85fr_1.15fr] lg:gap-16 [&_a]:scroll-mt-20 [&_button]:scroll-mt-20">
        <section className="grid min-w-0 content-start gap-6" aria-labelledby="ask">
          <div className="grid gap-2">
            <h1 id="ask" className="font-serif text-title font-medium">
              Ask a long document
            </h1>
            <p className="max-w-prose text-muted">
              Pick a tax guide or a travel policy and ask in your own words. Each answer links to the page it came from.
              No account needed.
            </p>
          </div>

          {policies.isPending ? (
            <Working>Loading the documents</Working>
          ) : policies.isError && list.length === 0 ? (
            <div role="alert" className="grid gap-2 rounded border border-bad/30 bg-bad-soft p-3 text-sm text-bad">
              <p>{errorMessage(policies.error, 'The documents could not be loaded. Try again in a minute.')}</p>
              <Button
                variant="ghost"
                size="sm"
                className="justify-self-start bg-paper"
                disabled={policies.isFetching}
                onClick={() => policies.refetch()}
              >
                Try again
              </Button>
            </div>
          ) : !policy ? (
            <p className="rounded border border-line p-3 text-sm text-muted">
              No documents are loaded yet. Check back soon.
            </p>
          ) : (
            <>
              <div className="grid gap-1.5">
                <label htmlFor="policy" className="text-sm font-medium">
                  Document
                </label>
                <select
                  id="policy"
                  value={policy.id}
                  onChange={(e) => {
                    setPolicyId(e.target.value)
                    if (examples.includes(question)) setQuestion('')
                  }}
                  className="h-11 w-full min-w-0 truncate rounded border border-edge bg-paper px-2 text-base text-ink hover:border-ink"
                >
                  {list.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.title}
                    </option>
                  ))}
                </select>
                <p className="text-sm text-muted">
                  {policy.publisher}, {policy.pages} pages.{' '}
                  <a
                    href={policy.pdf_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="rounded-sm underline decoration-edge underline-offset-4 hover:text-ink hover:decoration-ink"
                  >
                    Open the PDF<span className="sr-only"> in a new tab</span>
                    <span aria-hidden> ↗</span>
                  </a>
                </p>
              </div>

              <form
                className="grid gap-1.5"
                onSubmit={(e) => {
                  e.preventDefault()
                  submit(question)
                }}
              >
                <label htmlFor="question" className="text-sm font-medium">
                  Your question
                </label>
                <textarea
                  id="question"
                  rows={3}
                  maxLength={MAX_LENGTH}
                  value={question}
                  aria-describedby="question-stored"
                  onChange={(e) => setQuestion(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
                      e.preventDefault()
                      submit(question)
                    }
                  }}
                  className="w-full resize-y rounded border border-edge bg-paper px-3 py-2 text-base text-ink hover:border-ink"
                />
                <p id="question-stored" className="text-sm text-muted">
                  Questions asked here are stored, so leave out names and personal details.
                </p>
                <div className="mt-1.5 flex flex-wrap items-center gap-x-4 gap-y-2">
                  {/* aria-disabled, not disabled: a disabled button would drop keyboard focus mid-question. */}
                  <Button
                    type="submit"
                    className="h-11 aria-disabled:cursor-not-allowed aria-disabled:opacity-50"
                    aria-disabled={!question.trim() || !canAsk}
                  >
                    Ask
                  </Button>
                  {remaining !== null && (
                    <p className="text-sm text-muted">
                      {remaining} {remaining === 1 ? 'question' : 'questions'} left today
                    </p>
                  )}
                  {question.length >= MAX_LENGTH - 100 && (
                    <p className="text-sm text-muted">
                      {question.length} of {MAX_LENGTH} characters
                    </p>
                  )}
                </div>
              </form>

              {examples.length > 0 && (
                <div className="grid gap-2">
                  <h2 id="examples" className="text-sm font-medium">
                    Or try one of these
                  </h2>
                  <ul aria-labelledby="examples" className="grid gap-2">
                    {examples.map((example) => (
                      <li key={example}>
                        <button
                          type="button"
                          aria-disabled={!canAsk}
                          onClick={() => {
                            if (!canAsk) return
                            setQuestion(example)
                            submit(example)
                          }}
                          className="w-full rounded border border-line px-3 py-2.5 text-left text-sm transition-colors hover:border-edge hover:bg-surface aria-disabled:cursor-not-allowed aria-disabled:opacity-50"
                        >
                          {example}
                        </button>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </>
          )}
        </section>

        <section
          ref={resultsRef}
          aria-labelledby="answers"
          className="min-w-0 scroll-mt-14 border-t border-line pt-6 lg:border-l lg:border-t-0 lg:pl-16 lg:pt-0"
        >
          <h2 id="answers" className="mb-4 font-mono text-label uppercase text-muted">
            Answers
          </h2>
          {turns.length === 0 ? (
            <p className="max-w-prose text-sm text-muted">
              Answers show here, with the section and page behind each one. If the document doesn't answer your
              question, it says so.
            </p>
          ) : (
            <div className="grid gap-12">
              {turns.map((t) => (
                <DemoTurnView key={t.id} turn={t} isWorking={isWorking} onRetry={() => retry(t)} />
              ))}
            </div>
          )}
        </section>
      </main>

      <p role="status" className="sr-only">
        {announcement(current)}
      </p>
    </div>
  )
}
