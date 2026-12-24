import { useEffect, useRef, useState, type KeyboardEvent } from 'react'
import { reducedMotion, useSeen } from '../../hooks/useSeen'
import { testQuestions, type Outcome, type TestQuestion } from '../../pages/landingQuestions'

const COLUMNS = 10

const FILL: Record<Outcome, string> = {
  right: 'bg-hl',
  refused: 'bg-paper/15',
  wrong: 'bg-[#E8705F]',
}

function says(q: TestQuestion, outcome: Outcome) {
  if (outcome === 'right') return q.noAnswer ? 'Right: it said the policy has no answer' : 'Right'
  return outcome === 'refused' ? "Said it couldn't tell, though the policy answers it" : 'Wrong or incomplete'
}

// The 40 test questions as squares. Pick one to read it.
export default function TestGrid() {
  const [ref, seen] = useSeen<HTMLDivElement>()
  const [version, setVersion] = useState<'before' | 'now'>(() => (reducedMotion() ? 'now' : 'before'))
  const [picked, setPicked] = useState(() => testQuestions.findIndex((q) => q.question.includes('motorbike in Vietnam')))
  const squares = useRef<(HTMLButtonElement | null)[]>([])

  // Opens on the old version, then fills in the new one
  useEffect(() => {
    if (!seen) return
    const timer = setTimeout(() => setVersion('now'), 900)
    return () => clearTimeout(timer)
  }, [seen])

  const right = testQuestions.filter((q) => q[version] === 'right').length
  const q = testQuestions[picked]

  function onKeyDown(event: KeyboardEvent) {
    const step = { ArrowRight: 1, ArrowLeft: -1, ArrowDown: COLUMNS, ArrowUp: -COLUMNS }[event.key]
    if (!step) return
    event.preventDefault()
    const next = picked + step
    if (next < 0 || next >= testQuestions.length) return
    setPicked(next)
    squares.current[next]?.focus()
  }

  return (
    <div ref={ref} className="grid gap-10 lg:grid-cols-[0.8fr_1.2fr] lg:gap-16">
      <div className="grid content-between gap-8">
        <div className="grid gap-4">
          <h2 id="results" className="font-serif text-4xl font-medium tracking-[-0.02em] sm:text-5xl">
            I tested it on 40 questions.
          </h2>
          <p className="max-w-prose text-paper/70">
            They were kept aside while I worked on it. Pick a square to see what was asked and how it did.
          </p>
        </div>
        <div>
          <p className="flex items-baseline gap-3" aria-live="polite">
            <span className="text-[6.5rem] font-semibold leading-none tracking-tighter text-hl tabular-nums">{right}</span>
            <span className="text-xl text-paper/70">of 40 right</span>
          </p>
          <div role="radiogroup" aria-label="Version" className="mt-5 flex w-fit rounded bg-paper/10 p-1">
            {(['before', 'now'] as const).map((v) => (
              <button
                key={v}
                type="button"
                role="radio"
                aria-checked={version === v}
                onClick={() => setVersion(v)}
                className={`h-9 rounded-sm px-4 text-sm font-medium transition-colors ${
                  version === v ? 'bg-paper text-ink' : 'text-paper/70 hover:text-paper'
                }`}
              >
                {v === 'before' ? 'First version' : 'Now'}
              </button>
            ))}
          </div>
        </div>
      </div>

      <div className="grid gap-6">
        <div role="group" aria-label="The 40 questions" onKeyDown={onKeyDown} className="grid grid-cols-10 gap-1.5 sm:gap-2">
          {testQuestions.map((item, i) => (
            <button
              key={item.question}
              ref={(el) => {
                squares.current[i] = el
              }}
              type="button"
              tabIndex={i === picked ? 0 : -1}
              aria-pressed={i === picked}
              aria-label={`${item.question} ${says(item, item[version])}`}
              onClick={() => setPicked(i)}
              onMouseEnter={() => setPicked(i)}
              onFocus={() => setPicked(i)}
              className={`aspect-square rounded-sm outline-offset-2 transition-colors duration-500 motion-reduce:transition-none ${
                FILL[item[version]]
              } ${i === picked ? 'outline outline-2 outline-paper' : ''}`}
              style={{ transitionDelay: `${i * 14}ms` }}
            />
          ))}
        </div>
        <ul className="flex flex-wrap gap-x-5 gap-y-2 text-sm text-paper/70">
          {(
            [
              ['right', 'Right'],
              ['refused', "Said it couldn't tell"],
              ['wrong', 'Wrong or incomplete'],
            ] as const
          ).map(([outcome, label]) => (
            <li key={outcome} className="flex items-center gap-2">
              <span className={`h-3 w-3 rounded-sm ${FILL[outcome]}`} aria-hidden />
              {label}
            </li>
          ))}
        </ul>
        <div className="grid min-h-[12.5rem] content-start gap-3 border-t border-paper/20 pt-5 sm:min-h-[10.5rem]">
          <p className="text-sm text-paper/70">{q.policy}</p>
          <p className="text-lg leading-snug">{q.question}</p>
          <dl className="grid grid-cols-[6.5rem_1fr] gap-y-1 text-sm">
            <dt className="text-paper/70">First version</dt>
            <dd>{says(q, q.before)}</dd>
            <dt className="text-paper/70">Now</dt>
            <dd>{q.note ? `${says(q, q.now)}. ${q.note}` : says(q, q.now)}</dd>
          </dl>
        </div>
      </div>
    </div>
  )
}
