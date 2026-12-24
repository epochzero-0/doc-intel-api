import { useEffect, useRef, useState, type KeyboardEvent } from 'react'
import Dots, { type View } from '../components/Stats/Dots'
import { ButtonLink } from '../components/ui/Button'
import Logo from '../components/ui/Logo'
import { reducedMotion } from '../hooks/useSize'

const RESULTS = 'https://github.com/epochzero-0/doc-intel-api/blob/main/RESULTS.md'

// `says` is the sentence above the dots, its middle part highlighted.
const VIEWS: {
  view: View
  value: string
  label: string
  says: [string, string, string]
}[] = [
  {
    view: 'right',
    value: '32 of 40',
    label: 'answers right',
    says: ['The first version, a basic search plus GPT-4o, got 15. Now it gets ', '32 of 40 right', '.'],
  },
  {
    view: 'skills',
    value: '5 skills',
    label: 'what it can do',
    says: ['It now ', "finds what isn't covered", ': 6 of 8 right, up from none.'],
  },
  {
    view: 'cost',
    value: 'US$0.92',
    label: 'per 1,000 questions',
    says: ['', 'A third of the cost', ' of the first version, with a smaller model.'],
  },
  {
    view: 'wait',
    value: '4.8 s',
    label: 'typical wait',
    says: ['', 'About 3 seconds slower', ', mostly spent finding the right passage.'],
  },
]

export default function Stats() {
  const [at, setAt] = useState(0)
  // Plays through the views once, back to the first. Choosing one or tapping a dot stops it; pointing at the dots holds it.
  const [playing, setPlaying] = useState(() => !reducedMotion())
  const [held, setHeld] = useState(false)
  const tabs = useRef<(HTMLButtonElement | null)[]>([])

  useEffect(() => {
    const previous = document.title
    document.title = 'How good is it? | Doc Intel'
    return () => {
      document.title = previous
    }
  }, [])

  function choose(next: number) {
    setPlaying(false)
    setAt(next)
  }

  function onFilled() {
    if (at === VIEWS.length - 1) choose(0)
    else setAt(at + 1)
  }

  function onKeyDown(event: KeyboardEvent) {
    const by = { ArrowRight: 1, ArrowLeft: -1 }[event.key]
    if (!by) return
    event.preventDefault()
    const next = (at + by + VIEWS.length) % VIEWS.length
    choose(next)
    tabs.current[next]?.focus()
  }

  const [before, point, after] = VIEWS[at].says

  return (
    <div className="min-h-screen">
      <header className="mx-auto flex h-16 max-w-page items-center justify-between gap-4 px-4 sm:px-6">
        <Logo />
        <ButtonLink to="/demo" size="sm">
          Try the demo
        </ButtonLink>
      </header>

      <main className="mx-auto max-w-page px-4 pb-10 pt-2 sm:px-6">
        <h1 className="sr-only">How good is it?</h1>
        <div
          role="tablist"
          aria-label="Results"
          onKeyDown={onKeyDown}
          className="grid grid-cols-2 gap-x-4 lg:grid-cols-4 lg:gap-x-8"
        >
          {VIEWS.map(({ view, value, label }, i) => (
            <button
              key={view}
              ref={(el) => {
                tabs.current[i] = el
              }}
              type="button"
              role="tab"
              id={`tab-${view}`}
              aria-selected={i === at}
              aria-controls="results"
              tabIndex={i === at ? 0 : -1}
              onClick={() => choose(i)}
              className={`relative grid gap-0.5 border-t-2 py-3 text-left transition-colors ${
                i === at && !playing ? 'border-ink' : 'border-line hover:border-edge hover:text-ink'
              } ${i === at ? '' : 'text-muted'}`}
            >
              {i === at && playing && (
                <span
                  onAnimationEnd={onFilled}
                  className="absolute inset-x-0 -top-0.5 h-0.5 origin-left animate-fill bg-ink"
                  style={{ animationPlayState: held ? 'paused' : 'running' }}
                />
              )}
              <span className="font-serif text-3xl font-medium tracking-tight sm:text-[2.75rem] sm:leading-tight">
                {value}
              </span>
              <span className="text-sm">{label}</span>
            </button>
          ))}
        </div>

        <div role="tabpanel" id="results" aria-labelledby={`tab-${VIEWS[at].view}`} className="pt-4">
          <p className="mb-2 min-h-[4rem] font-serif text-2xl leading-8 sm:min-h-0">
            {before}
            <mark key={at} className="mark mark-sweep">
              {point}
            </mark>
            {after}
          </p>
          <div
            onPointerEnter={() => setHeld(true)}
            onPointerLeave={() => setHeld(false)}
            onPointerDown={() => setPlaying(false)}
          >
            <Dots view={VIEWS[at].view} />
          </div>
        </div>

        <p className="mt-4 border-t border-line pt-4 text-sm text-muted">
          40 questions about seven real travel policies, kept aside while I built it.{' '}
          <a
            href={RESULTS}
            className="rounded-sm text-ink underline decoration-edge underline-offset-4 hover:decoration-ink"
          >
            Every score, and how it was marked
          </a>
        </p>
      </main>
    </div>
  )
}
