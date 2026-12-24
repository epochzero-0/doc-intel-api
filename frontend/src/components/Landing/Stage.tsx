import { useEffect, useState } from 'react'
import { reducedMotion } from '../../hooks/useSeen'
import { examples, type Example, type PageBlock } from '../../pages/landingExample'

const TYPING_MS = 1100
const READING_MS = 1000
const MARKING_MS = 700

type Phase = 'typing' | 'reading' | 'marked' | 'answered'

function Block({ block, marked }: { block: PageBlock; marked: boolean }) {
  switch (block.kind) {
    case 'heading':
      return <p className="font-serif text-lg font-medium">{block.text}</p>
    case 'text':
      return <p className="font-serif text-answer">{block.text}</p>
    case 'mark':
      return (
        <p className="font-serif text-lg leading-relaxed">
          <mark
            className="rounded-sm bg-transparent bg-no-repeat px-0.5 text-ink transition-[background-size] duration-700 ease-out [box-decoration-break:clone] motion-reduce:transition-none"
            style={{ backgroundImage: 'linear-gradient(#F7E37A, #F7E37A)', backgroundSize: marked ? '100% 100%' : '0% 100%' }}
          >
            {block.text}
          </mark>
        </p>
      )
    case 'lines':
      return (
        <div className="grid gap-2.5 py-1" aria-hidden>
          {block.widths.map((w, i) => (
            <span key={i} className="h-1.5 rounded-full bg-surface-2" style={{ width: `${w}%` }} />
          ))}
        </div>
      )
    case 'break':
      return (
        <div className="-mx-6 my-1 flex items-center gap-3 border-y border-line bg-surface px-6 py-1 font-mono text-xs text-muted sm:-mx-9 sm:px-9">
          p. {block.page}
        </div>
      )
  }
}

function Scene({ ex }: { ex: Example }) {
  const [phase, setPhase] = useState<Phase>(() => (reducedMotion() ? 'answered' : 'typing'))
  const [typed, setTyped] = useState(() => (reducedMotion() ? ex.question.length : 0))

  useEffect(() => {
    if (reducedMotion()) return
    const start = performance.now()
    let frame = requestAnimationFrame(function type(now) {
      const done = Math.min(1, (now - start) / TYPING_MS)
      setTyped(Math.round(done * ex.question.length))
      if (done < 1) frame = requestAnimationFrame(type)
    })
    const timers = [
      setTimeout(() => setPhase('reading'), TYPING_MS),
      setTimeout(() => setPhase('marked'), TYPING_MS + READING_MS),
      setTimeout(() => setPhase('answered'), TYPING_MS + READING_MS + MARKING_MS),
    ]
    return () => {
      cancelAnimationFrame(frame)
      timers.forEach(clearTimeout)
    }
  }, [ex])

  const answered = phase === 'answered'
  const marked = answered || phase === 'marked'

  return (
    <div className="grid gap-5 lg:grid-cols-[0.92fr_1.08fr] lg:gap-10">
      <div className="grid content-start gap-3 lg:pb-10">
        <p className="rounded bg-ink px-6 py-5 text-xl leading-snug text-paper">
          <span className="sr-only">{ex.question}</span>
          {/* the untyped rest is there but invisible, so the box doesn't grow */}
          <span aria-hidden>
            {ex.question.slice(0, typed)}
            <span className="opacity-0">{ex.question.slice(typed)}</span>
          </span>
        </p>
        <div className="relative rounded bg-white p-6 shadow-float">
          <p
            className={`absolute left-6 top-6 font-mono text-xs text-muted transition-opacity ${
              phase === 'reading' || phase === 'marked' ? 'opacity-100' : 'opacity-0'
            }`}
            aria-hidden
          >
            {phase === 'marked' ? 'Found it' : `Reading ${ex.document}`}
          </p>
          <div className={`grid gap-5 transition-opacity duration-500 ${answered ? 'opacity-100' : 'opacity-0'}`}>
            <p className="font-serif text-xl leading-relaxed">{ex.answer}</p>
            <a
              href={`${ex.pdfUrl}#page=${ex.page}`}
              target="_blank"
              rel="noopener noreferrer"
              className="w-fit rounded-sm bg-hl px-2 py-1 text-sm font-medium hover:bg-hl-soft"
            >
              {ex.cite} <span aria-hidden>↗</span>
              <span className="sr-only">, opens the PDF in a new tab</span>
            </a>
          </div>
        </div>
      </div>

      <div className="relative h-[23rem] overflow-hidden rounded-t bg-white shadow-float sm:h-[27rem]">
        <div className="flex items-center justify-between border-b border-line px-6 py-3 font-mono text-xs text-muted sm:px-9">
          <span>{ex.document}</span>
          <span>p. {ex.page}</span>
        </div>
        <div className="grid gap-4 px-6 py-6 sm:px-9 sm:py-7">
          {ex.blocks.map((block, i) => (
            <Block key={i} block={block} marked={marked} />
          ))}
        </div>
        {phase === 'reading' && <span className="stage-scan" aria-hidden />}
      </div>
    </div>
  )
}

// A question typed on the left, the page it's answered from on the right.
export default function Stage() {
  const [id, setId] = useState(examples[0].id)
  const ex = examples.find((e) => e.id === id)!

  return (
    <div className="overflow-hidden rounded border border-line bg-surface px-4 pt-4 sm:px-8 sm:pt-7 lg:px-12">
      <div role="radiogroup" aria-label="Example" className="mb-5 flex flex-wrap gap-1.5">
        {examples.map((e) => (
          <button
            key={e.id}
            type="button"
            role="radio"
            aria-checked={e.id === id}
            onClick={() => setId(e.id)}
            className={`h-9 rounded px-3.5 text-sm font-medium transition-colors ${
              e.id === id ? 'bg-ink text-paper' : 'text-muted hover:bg-surface-2 hover:text-ink'
            }`}
          >
            {e.tab}
          </button>
        ))}
      </div>
      <Scene key={ex.id} ex={ex} />
    </div>
  )
}
