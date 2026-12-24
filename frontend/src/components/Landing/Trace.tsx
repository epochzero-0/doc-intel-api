import { useEffect, useState } from 'react'
import { reducedMotion, useSeen } from '../../hooks/useSeen'
import { trace } from '../../pages/landingExample'

const GAP = 100 / trace.read

// The 30 passages the small model reads. The one with the rule moves from its place to first.
function Ranking() {
  const [ref, seen] = useSeen<HTMLDivElement>()
  const [sorted, setSorted] = useState(reducedMotion)

  useEffect(() => {
    if (!seen) return
    const timer = setTimeout(() => setSorted(true), 700)
    return () => clearTimeout(timer)
  }, [seen])

  const place = sorted ? trace.placeSorted : trace.placeMerged

  return (
    <div ref={ref} className="grid gap-3">
      <div className="relative h-20 sm:h-28" aria-hidden>
        {Array.from({ length: trace.read }, (_, i) => (
          <span
            key={i}
            className="absolute bottom-0 h-10 rounded-sm bg-surface-2 sm:h-16"
            style={{ left: `${i * GAP}%`, width: `calc(${GAP}% - 3px)` }}
          />
        ))}
        <span
          className="absolute bottom-0 h-20 rounded-sm bg-hl transition-[left] duration-1000 ease-in-out motion-reduce:transition-none sm:h-28"
          style={{ left: `${(place - 1) * GAP}%`, width: `calc(${GAP}% - 3px)` }}
        />
      </div>
      <div className="flex justify-between font-mono text-xs text-muted" aria-hidden>
        <span>1st</span>
        <span>30th</span>
      </div>
    </div>
  )
}

export default function Trace() {
  return (
    <div className="grid gap-12 lg:gap-16">
      <h2 id="how" className="max-w-[20ch] font-serif text-4xl font-medium tracking-[-0.02em] sm:text-5xl">
        How “scooter” finds “motorcycling”
      </h2>

      <div className="grid gap-12 lg:grid-cols-2 lg:gap-16">
        <div className="grid content-between gap-8">
          <div className="grid gap-2 font-serif text-xl">
            <p className="w-fit rounded-sm bg-hl-soft px-2 py-1">This Policy does not cover any claims arising…</p>
            <p className="ml-6 w-fit border-l-2 border-hl py-1 pl-4">14. Motorcycling</p>
          </div>
          <div className="grid gap-1.5">
            <h3 className="font-semibold">Lists keep their first line</h3>
            <p className="max-w-prose text-muted">
              On its own, item 14 is one word. The line that says it isn't covered is a page earlier, so the two are stored
              together.
            </p>
          </div>
        </div>

        <div className="grid content-between gap-8">
          <div className="grid gap-3">
            <p className="text-xl text-muted">I rented a scooter in Bali and crashed</p>
            <p className="flex flex-wrap gap-1.5 text-xl">
              {trace.reworded.map(({ words, inPolicy }) => (
                <span key={words} className={`rounded-sm px-2 py-1 ${inPolicy ? 'bg-hl font-medium' : 'bg-surface-2'}`}>
                  {words}
                </span>
              ))}
            </p>
          </div>
          <div className="grid gap-1.5">
            <h3 className="font-semibold">It searches in the document's words too</h3>
            <p className="max-w-prose text-muted">
              A small model rewrites the question the way a policy would put it. Both versions are searched.
            </p>
          </div>
        </div>
      </div>

      <div className="grid gap-8 border-t border-line pt-12 lg:grid-cols-[1.4fr_0.6fr] lg:items-end lg:gap-16">
        <Ranking />
        <div className="grid gap-1.5">
          <h3 className="font-semibold">
            Then it reads the best {trace.read}, and {trace.placeMerged}th becomes 1st
          </h3>
          <p className="max-w-prose text-muted">
            The policy has {trace.passages} passages. In this run the rule was {trace.placeMerged}th until a small model read
            them and put it first. The first version read the document's opening and the closest three, and missed it.
          </p>
        </div>
      </div>
    </div>
  )
}
