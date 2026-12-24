import { useEffect, useRef, useState, type CSSProperties, type KeyboardEvent } from 'react'
import { reducedMotion, useSize } from '../../hooks/useSize'
import { policies, testQuestions, type Mark, type TestQuestion } from '../../pages/landingQuestions'
import { stack } from './stack'
import css from './Landing.module.css'

type Version = 'before' | 'now'

const LABEL: Record<Mark, string> = { right: 'Right', refused: "Couldn't tell", wrong: 'Wrong or incomplete' }
const RIGHT: Record<Version, number> = {
  before: testQuestions.filter((q) => q.before === 'right').length,
  now: testQuestions.filter((q) => q.now === 'right').length,
}

// Counts from the last value to the new one.
function useCount(target: number) {
  const [shown, setShown] = useState(target)
  const last = useRef(target)

  useEffect(() => {
    const from = last.current
    if (from === target) return
    if (reducedMotion()) {
      last.current = target
      setShown(target)
      return
    }
    const start = performance.now()
    let frame = requestAnimationFrame(function tick(now) {
      const done = Math.min(1, Math.max(0, (now - start) / 750))
      last.current = Math.round(from + (target - from) * done)
      setShown(last.current)
      if (done < 1) frame = requestAnimationFrame(tick)
    })
    return () => cancelAnimationFrame(frame)
  }, [target])

  return shown
}

// The policy as a stack, with the page that holds the rule pulled out. Its lines are drawn where the real
// page has them, without the words, and the few words that settle it are shown.
function PolicyPages({ q }: { q: TestQuestion }) {
  const [ref, { width, height }] = useSize<HTMLDivElement>()
  const { pages } = policies[q.policy]
  const top = 36
  const h = height - 62
  const w = h * q.ratio
  const page = q.page ?? Math.floor(pages / 2) + 1

  let label = `Not in any of the ${pages} pages`
  if (q.page) label = q.now === 'right' ? `Page ${q.page} of ${pages}` : `The rule it needed: page ${q.page} of ${pages}`

  const { left, sheets } = stack({ width: width - 20, pageWidth: w, pageHeight: h, page, pages, top, spread: 46 })
  const x = left + 10
  const half = Math.min(width, w + 90) / 2

  return (
    <div ref={ref} className={css.fan} aria-hidden>
      {width > 0 && (
        <>
          {sheets.map((s) => (
            <div
              key={s.page}
              className={`${css.sheet} ${s.far ? css.far : ''}`}
              style={
                {
                  left: s.left + 10,
                  top: s.top,
                  width: s.width,
                  height: s.height,
                  zIndex: s.z,
                  '--fade': s.fade,
                  '--mid': `${x + (w - s.width) / 2}px`,
                } as CSSProperties
              }
            />
          ))}
          <div className={css.front} style={{ left: x, top, width: w, height: h }}>
            <svg viewBox="0 0 1000 1000" preserveAspectRatio="none">
              <path d={q.lines} strokeWidth="6" />
            </svg>
          </div>
          <span className={`${css.chip} ${q.page && q.now === 'right' ? '' : css.quiet}`} style={{ left: x + w / 2 }}>
            {label}
          </span>
          {q.phrase && q.at !== undefined && (
            <span
              className={css.phrase}
              style={{
                left: Math.min(Math.max(x + w / 2, half), width - half),
                top: top + Math.min(Math.max((h * q.at) / 1000, 58), h - 44),
                maxWidth: half * 2,
              }}
            >
              {q.phrase}
            </span>
          )}
        </>
      )}
    </div>
  )
}

function Reply({ q }: { q: TestQuestion }) {
  const { url } = policies[q.policy]
  return (
    <div className={css.reply}>
      <span className={`${css.tag} ${css[q.now]}`}>{LABEL[q.now]}</span>
      <p className={`${css.said} ${q.answer.length > 330 ? css.long : ''}`}>{q.answer}</p>
      {q.note && <p className={css.note}>{q.note}</p>}
      <a className={css.src} href={q.page ? `${url}#page=${q.page}` : url} target="_blank" rel="noopener noreferrer">
        {q.page ? `Open page ${q.page} of the ${q.policy} policy` : `Open the ${q.policy} policy`} <span aria-hidden>↗</span>
      </a>
    </div>
  )
}

// The 40 test questions as a row of small pages, with one always open.
export default function Results({ resultsUrl }: { resultsUrl: string }) {
  const [version, setVersion] = useState<Version>(() => (reducedMotion() ? 'now' : 'before'))
  const [picked, setPicked] = useState(() => testQuestions.findIndex((q) => q.question.includes('campervan')))
  const [seen, setSeen] = useState(false)
  const row = useRef<HTMLDivElement>(null)
  const count = useCount(RIGHT[version])
  const q = testQuestions[picked]
  const pick = (i: number) => setPicked((i + testQuestions.length) % testQuestions.length)

  // Opens on the first version's score, then fills up to today's once it's on screen
  useEffect(() => {
    if (!row.current) return
    let timer: ReturnType<typeof setTimeout>
    const observer = new IntersectionObserver(
      ([entry]) => {
        if (!entry.isIntersecting) return
        observer.disconnect()
        setSeen(true)
        timer = setTimeout(() => setVersion('now'), 1000)
      },
      { threshold: 0.9 },
    )
    observer.observe(row.current)
    return () => {
      observer.disconnect()
      clearTimeout(timer)
    }
  }, [])

  function onKeyDown(event: KeyboardEvent) {
    const by = { ArrowRight: 1, ArrowLeft: -1 }[event.key]
    if (!by) return
    event.preventDefault()
    const next = (picked + by + testQuestions.length) % testQuestions.length
    pick(next)
    ;(row.current?.children[next] as HTMLElement | undefined)?.focus()
  }

  return (
    <section className={css.proof} aria-labelledby="score">
      <div className={css.wrap}>
        <div className={css.score}>
          <h2 id="score">
            <span className="sr-only">
              It got {RIGHT.now} of 40 right. The first version got {RIGHT.before}.
            </span>
            <span aria-hidden>
              {version === 'now' ? 'It' : 'The first version'} got {count} of 40 right.
            </span>
          </h2>
          <p className="text-muted">
            Questions about seven travel policies, kept aside while I built it. On a US tax guide: 12 of 15, up from 6.{' '}
            <a className={css.link} href={resultsUrl}>
              How it was marked
            </a>
          </p>
        </div>

        <div ref={row} className={css.row} role="group" aria-label="The 40 test questions" onKeyDown={onKeyDown}>
          {testQuestions.map((item, i) => (
            <button
              key={item.id}
              type="button"
              className={css[item[version]]}
              style={{ transitionDelay: `${i * 18}ms, 0ms, 0ms` }}
              aria-label={`${item.question} ${LABEL[item[version]]}`}
              aria-pressed={i === picked}
              tabIndex={i === picked ? 0 : -1}
              onClick={() => pick(i)}
            />
          ))}
        </div>

        <div className={css.key}>
          {(['right', 'refused', 'wrong'] as const).map((mark) => (
            <span key={mark}>
              <i className={css[mark]} />
              {LABEL[mark]}
            </span>
          ))}
          <button type="button" onClick={() => setVersion(version === 'now' ? 'before' : 'now')}>
            {version === 'now' ? 'Show the first version' : 'Show it now'}
          </button>
        </div>

        <div className={css.case}>
          <div className={css.ask}>
            <p aria-live="polite">{q.question}</p>
            <div>
              <button type="button" onClick={() => pick(picked - 1)}>
                Previous
              </button>
              <button type="button" onClick={() => pick(picked + 1)}>
                Next question
              </button>
            </div>
          </div>
          {/* a new key replays the animation, once for coming into view and once for each question */}
          <Reply key={`reply-${q.id}`} q={q} />
          <PolicyPages key={`pages-${q.id}-${seen}`} q={q} />
        </div>
      </div>
    </section>
  )
}
