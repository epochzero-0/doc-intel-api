import { useState } from 'react'
import { demoApi } from '../../api/demo'
import type { Thumbs } from '../../types'

const OPTIONS: { value: Thumbs; label: string }[] = [
  { value: 1, label: 'Thumbs up' },
  { value: -1, label: 'Thumbs down' },
]

function ThumbIcon({ down }: { down: boolean }) {
  return (
    <svg
      aria-hidden
      viewBox="0 0 24 24"
      className={`h-4 w-4 ${down ? 'rotate-180' : ''}`}
      fill="none"
      stroke="currentColor"
      strokeWidth="1.75"
      strokeLinejoin="round"
    >
      <path d="M7 11v9H3.5v-9H7Zm0 0 4-7.5c1.4 0 2.4 1 2.4 2.4V9.5h5.2a1.9 1.9 0 0 1 1.9 2.2l-1.1 6.7a1.9 1.9 0 0 1-1.9 1.6H7" />
    </svg>
  )
}

export default function Feedback({ requestId }: { requestId: string }) {
  const [thumbs, setThumbs] = useState<Thumbs | null>(null)
  const [state, setState] = useState<'idle' | 'sending' | 'sent' | 'failed'>('idle')

  const send = async (value: Thumbs) => {
    if (state === 'sending' || (value === thumbs && state === 'sent')) return
    const previous = thumbs
    setThumbs(value)
    setState('sending')
    try {
      await demoApi.feedback(requestId, value)
      setState('sent')
    } catch {
      setThumbs(previous)
      setState('failed')
    }
  }

  return (
    <div className="flex flex-wrap items-center gap-2 text-sm text-muted">
      <div role="group" aria-label="Was this helpful?" className="flex items-center gap-1">
        <span aria-hidden className="mr-1">
          Was this helpful?
        </span>
        {OPTIONS.map((o) => (
          <button
            key={o.value}
            type="button"
            aria-label={o.label}
            title={o.label}
            aria-pressed={thumbs === o.value}
            onClick={() => send(o.value)}
            className={`grid h-9 w-9 place-items-center rounded border transition-colors ${
              thumbs === o.value ? 'border-ink bg-ink text-paper' : 'border-edge text-ink hover:bg-surface'
            }`}
          >
            <ThumbIcon down={o.value === -1} />
          </button>
        ))}
      </div>
      <span role="status" className={state === 'failed' ? 'text-bad' : ''}>
        {state === 'sent' && 'Thanks, saved.'}
        {state === 'failed' && "That didn't save. Try again."}
      </span>
    </div>
  )
}
