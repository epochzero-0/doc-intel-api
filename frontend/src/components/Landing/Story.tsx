import { useEffect, useRef, useState, type CSSProperties, type ReactNode } from 'react'
import { useSize } from '../../hooks/useSize'
import { examples, TAX_GUIDE, type Example } from '../../pages/landingExample'
import { stack } from './stack'
import css from './Landing.module.css'

const RATIO = 612 / 792 // the guide's page
const DRAWN = new Set(examples.map((e) => e.page)) // pages with sharp text; their neighbours are small pictures
const FIRST = Math.min(...DRAWN) - 4
const LAST = Math.max(...DRAWN) + 4

const picture = (page: number) => `url(/tax-guide/p${page}.${DRAWN.has(page) ? 'svg' : 'png'})`

function Marks({ ex }: { ex: Example }) {
  return ex.marks.map(([left, top, width, height]) => (
    <b key={top} style={{ left: `${left}%`, top: `${top}%`, width: `${width}%`, height: `${height}%` }} />
  ))
}

// Step 0 is the stack, 1 the whole page, 2 the line that answers the question.
function Pages({ ex, step }: { ex: Example; step: number }) {
  const [ref, { width, height }] = useSize<HTMLDivElement>()
  const [starting, setStarting] = useState(true)

  useEffect(() => {
    const timer = setTimeout(() => setStarting(false), 1600)
    return () => clearTimeout(timer)
  }, [])

  let content: ReactNode = null
  if (width > 0 && height > 0) {
    const fullHeight = height - 16
    const fullWidth = fullHeight * RATIO
    const small = Math.min(0.86, (width * 0.6) / fullWidth)
    const top = 34
    const { left, sheets } = stack({
      width,
      pageWidth: fullWidth * small,
      pageHeight: fullHeight * small,
      page: ex.page,
      pages: TAX_GUIDE.pages,
      top,
    })

    // Laid out at its largest and shrunk for the first two steps, so the text is never enlarged.
    // Whole pixels keep it sharp.
    const zoomedWidth = Math.round(width * 1.95)
    const zoomedHeight = zoomedWidth / RATIO
    const first = ex.marks[0][1]
    const middle = first + (ex.marks[1][1] - first) / 2 + 1
    const [x, y, shown] = [
      [left, top, fullWidth * small],
      [(width - fullWidth) / 2, 5, fullWidth],
      [
        width / 2 - zoomedWidth * 0.279,
        Math.min(5, Math.max(height - zoomedHeight - 5, height * 0.46 - (zoomedHeight * middle) / 100)),
        zoomedWidth,
      ],
    ][step]
    const scale = shown / zoomedWidth

    content = (
      <>
        {sheets.map((s) => (
          <div
            key={s.page}
            className={`${css.sheet} ${s.far ? css.far : ''}`}
            style={
              {
                left: s.left,
                top: s.top,
                width: s.width,
                height: s.height,
                zIndex: s.z,
                backgroundImage: Math.abs(s.page - ex.page) <= 4 ? picture(s.page) : undefined,
                '--fade': s.fade,
              } as CSSProperties
            }
          />
        ))}
        <div
          className={`${css.page} ${css.big}`}
          style={
            {
              width: zoomedWidth,
              backgroundImage: picture(ex.page),
              transform: `translate(${Math.round(x)}px, ${Math.round(y)}px) scale(${scale})`,
              '--px': `${1 / scale}px`,
            } as CSSProperties
          }
        >
          <Marks ex={ex} />
        </div>
        <span className={css.chip} style={{ left: left + (fullWidth * small) / 2 }}>
          Page {ex.page} of {TAX_GUIDE.pages}
        </span>
      </>
    )
  }

  return (
    <div className={`${css.view} ${starting ? css.start : ''}`} data-step={step} aria-hidden>
      <div ref={ref} className={css.viewInner}>
        {content}
      </div>
    </div>
  )
}

// The marked sentence and what's around it, for a phone.
function Crop({ ex }: { ex: Example }) {
  const [ref, { width }] = useSize<HTMLDivElement>()
  const pageWidth = width * 2.02
  return (
    <div ref={ref} className={css.crop}>
      <div
        className={css.page}
        role="img"
        aria-label={`Page ${ex.page} of the tax guide with the sentence it used marked`}
        style={{
          width: pageWidth,
          left: -pageWidth * 0.03,
          top: Math.min(0, 130 - ((pageWidth / RATIO) * ex.marks[0][1]) / 100),
          backgroundImage: picture(ex.page),
        }}
      >
        <Marks ex={ex} />
      </div>
    </div>
  )
}

// Three steps of text. The picture beside them stays put and zooms from the document to the page to the line.
export default function Story({ buttons }: { buttons: ReactNode }) {
  const [index, setIndex] = useState(0)
  const [step, setStep] = useState(0)
  const steps = useRef<(HTMLDivElement | null)[]>([])
  const ex = examples[index]
  const next = () => setIndex((i) => (i + 1) % examples.length)

  useEffect(() => {
    const observer = new IntersectionObserver(
      (entries) => entries.forEach((e) => e.isIntersecting && setStep(Number((e.target as HTMLElement).dataset.step))),
      { rootMargin: '-50% 0px -49.9% 0px' },
    )
    steps.current.forEach((el) => el && observer.observe(el))
    return () => observer.disconnect()
  }, [])

  // The other pages are ready before "Another question" asks for them
  useEffect(() => {
    const timer = setTimeout(() => {
      for (let page = FIRST; page <= LAST; page++) new Image().src = picture(page).slice(4, -1)
    }, 2000)
    return () => clearTimeout(timer)
  }, [])

  const setRef = (i: number) => (el: HTMLDivElement | null) => {
    steps.current[i] = el
  }

  return (
    <section className={`${css.wrap} ${css.story}`} aria-label="How it works">
      <div>
        <div ref={setRef(0)} data-step="0" className={`${css.step} ${css.first}`}>
          <h1>
            Ask a long PDF.
            <br />
            See where it says so.
          </h1>
          <p className="text-muted">Every answer links to its page. If the document doesn't say, it tells you.</p>
          {buttons}
          <a className={css.next} href="#page">
            See what page {ex.page} says
            <svg width="12" height="14" viewBox="0 0 12 14" fill="none" stroke="currentColor" strokeWidth="1.6" aria-hidden>
              <path d="M6 1v11M1.5 8 6 12.5 10.5 8" />
            </svg>
          </a>
          <div className={css.fig}>
            <div className={css.ask}>
              <p>{ex.question}</p>
              <button type="button" onClick={next}>
                Another
              </button>
            </div>
            <Pages ex={ex} step={0} />
          </div>
        </div>

        <div ref={setRef(1)} data-step="1" id="page" className={css.step}>
          <h2>{ex.found}</h2>
          <p className="text-muted">{ex.foundText}</p>
          <div className={css.fig}>
            <Crop ex={ex} />
          </div>
        </div>

        <div ref={setRef(2)} data-step="2" className={`${css.step} ${css.last}`}>
          <h2>{ex.answerTitle}</h2>
          <p className={css.answer}>{ex.answer}</p>
          <a className={css.src} href={`${TAX_GUIDE.url}#page=${ex.page}`} target="_blank" rel="noopener noreferrer">
            Open page {ex.page} of the tax guide <span aria-hidden>↗</span>
          </a>
        </div>
      </div>

      <div className={css.stage}>
        <div className={css.ask}>
          <p aria-live="polite">{ex.question}</p>
          <button type="button" onClick={next}>
            Another question
          </button>
        </div>
        <Pages ex={ex} step={step} />
      </div>
    </section>
  )
}
