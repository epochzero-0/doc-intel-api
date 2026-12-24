import { useRef, useState } from 'react'
import type { DemoAnswer, DemoChunk, DemoPolicy, DemoTurn } from '../../types'
import AnswerText from '../Chat/AnswerText'
import Highlighted from '../Passages/Highlighted'
import { Button } from '../ui/Button'
import Working from '../ui/Working'
import Feedback from './Feedback'

type Source = { n: number; chunk: DemoChunk }

const place = (c: DemoChunk) =>
  [c.section, c.page !== null && `p. ${c.page}`].filter(Boolean).join(', ') || 'Policy document'

const pdfLink = (policy: DemoPolicy, c: DemoChunk) =>
  c.page === null ? policy.pdf_url : `${policy.pdf_url}#page=${c.page}`

function SourceItem({ source: { n, chunk }, policy, query }: { source: Source; policy: DemoPolicy; query: string }) {
  const [open, setOpen] = useState(false)

  return (
    <li className="grid grid-cols-[1.5rem_1fr] gap-x-2 text-sm">
      <span className="h-fit rounded-sm bg-hl-soft text-center font-mono text-xs leading-5 text-cite">{n}</span>
      <div className="grid min-w-0 justify-items-start gap-1">
        <a
          href={pdfLink(policy, chunk)}
          target="_blank"
          rel="noopener noreferrer"
          className="rounded-sm font-medium underline decoration-edge underline-offset-4 hover:decoration-ink"
        >
          {place(chunk)}
          <span className="sr-only">, opens the policy PDF in a new tab</span>
          <span aria-hidden> ↗</span>
        </a>
        <p className={`max-w-full whitespace-pre-wrap break-words leading-relaxed text-muted ${open ? '' : 'line-clamp-3'}`}>
          <Highlighted text={chunk.content} query={query} />
        </p>
        {chunk.content.length > 180 && (
          <button
            type="button"
            onClick={() => setOpen((o) => !o)}
            aria-expanded={open}
            className="rounded-sm py-1 text-xs text-muted underline underline-offset-4 hover:text-ink"
          >
            {open ? 'Show less' : 'Show the whole passage'}
          </button>
        )}
      </div>
    </li>
  )
}

function Sources({ title, sources, policy, query }: { title: string; sources: Source[]; policy: DemoPolicy; query: string }) {
  if (sources.length === 0) return null
  return (
    <div className="grid gap-3">
      <h4 className="font-mono text-label uppercase text-muted">{title}</h4>
      <ol className="grid gap-4">
        {sources.map((s) => (
          <SourceItem key={s.chunk.id} source={s} policy={policy} query={query} />
        ))}
      </ol>
    </div>
  )
}

function Result({ result, turn }: { result: DemoAnswer; turn: DemoTurn }) {
  const { policy, query } = turn
  const sources = result.metadata.chunks.map((chunk, i) => ({ n: i + 1, chunk }))
  const citations = {
    citationLabel: (n: number) => (sources[n - 1] ? place(sources[n - 1].chunk) : ''),
    citationHref: (n: number) => sources[n - 1] && pdfLink(policy, sources[n - 1].chunk),
  }

  if (result.refused) {
    return (
      <div className="grid gap-4 rounded border border-warn/30 bg-warn-soft p-4">
        <div className="grid gap-1.5">
          <p className="font-medium text-warn">The document doesn't settle this</p>
          <div className="max-w-prose">
            <AnswerText text={result.answer} {...citations} />
          </div>
        </div>
        <Sources title="What was searched" sources={sources} policy={policy} query={query} />
        <Feedback requestId={result.request_id} />
      </div>
    )
  }

  const cited = new Set((result.answer.match(/\[\d+(?:\s*,\s*\d+)*\]/g) ?? []).flatMap((m) => m.match(/\d+/g)!.map(Number)))

  return (
    <div className="grid gap-5">
      <div className="max-w-prose font-serif text-answer">
        <AnswerText text={result.answer} {...citations} />
      </div>
      <Sources title="Cited" sources={sources.filter((s) => cited.has(s.n))} policy={policy} query={query} />
      <Sources title="Also read" sources={sources.filter((s) => !cited.has(s.n))} policy={policy} query={query} />
      <Feedback requestId={result.request_id} />
    </div>
  )
}

export default function DemoTurnView({ turn, isWorking, onRetry }: { turn: DemoTurn; isWorking: boolean; onRetry: () => void }) {
  const ref = useRef<HTMLElement>(null)

  return (
    <article
      ref={ref}
      tabIndex={-1}
      className="grid min-w-0 gap-4 animate-fade-in focus:outline-none"
      aria-label={`Question: ${turn.query}`}
    >
      <div className="grid justify-items-end gap-1">
        <h3 className="max-w-[85%] whitespace-pre-wrap break-words rounded bg-surface-2 px-3 py-2 text-sm">{turn.query}</h3>
        <p className="text-right font-mono text-xs text-muted">{turn.policy.title}</p>
      </div>

      {/* The page's own status line announces this one. */}
      {turn.status === 'working' && (
        <div aria-hidden>
          <Working>Reading the policy</Working>
        </div>
      )}

      {turn.status === 'error' && (
        <div className="grid gap-2 rounded border border-bad/30 bg-bad-soft p-3 text-sm text-bad">
          <p>{turn.error}</p>
          {turn.canRetry && (
            <Button
              variant="ghost"
              size="sm"
              className="justify-self-start bg-paper"
              disabled={isWorking}
              onClick={() => {
                // This button goes away, so keep keyboard focus on the question.
                ref.current?.focus({ preventScroll: true })
                onRetry()
              }}
            >
              Try again
            </Button>
          )}
        </div>
      )}

      {turn.status === 'done' && turn.result && <Result result={turn.result} turn={turn} />}
    </article>
  )
}
