import { useEffect, useState, type PointerEvent } from 'react'
import { reducedMotion, useSize } from '../../hooks/useSize'
import { timings, type Skill } from '../../pages/statsTimings'
import { testQuestions, type Mark } from '../../pages/testQuestions'
import { seconds, usd } from './format'

export type View = 'right' | 'skills' | 'cost' | 'wait'
type Version = 'before' | 'now'
type Spot = { x: number; y: number; r: number }

const VERSIONS: Version[] = ['before', 'now']
const NAME: Record<Version, string> = { before: 'First version', now: 'Now' }
const LABEL: Record<Mark, string> = { right: 'Right', refused: "Couldn't tell", wrong: 'Wrong or incomplete' }
const RANK: Record<Mark, number> = { right: 0, refused: 1, wrong: 2 }
const SKILLS: { skill: Skill; title: string }[] = [
  { skill: 'exclusion', title: "Finds what isn't covered" },
  { skill: 'two-place', title: 'Joins two parts of a document' },
  { skill: 'condition', title: 'Finds the conditions' },
  { skill: 'table', title: 'Reads tables' },
  { skill: 'refuse', title: "Says when it isn't there" },
]
const AXIS = {
  cost: { max: 4.5, ticks: [0, 1, 2, 3, 4], tick: (v: number) => `US$${v}`, middle: { before: 2.94, now: 0.92 } },
  wait: { max: 7, ticks: [0, 1, 2, 3, 4, 5, 6, 7], tick: (v: number) => `${v} s`, middle: { before: 1.427, now: 4.764 } },
}
const MIDDLE = {
  cost: { before: 'US$2.94', now: 'US$0.92' },
  wait: { before: '1.4 s', now: '4.8 s' },
}

const questions = testQuestions.map((q) => ({ ...q, timing: timings[q.id] }))
type Question = (typeof questions)[number]
const byMark = (version: Version, list: Question[]) => [...list].sort((a, b) => RANK[a[version]] - RANK[b[version]])
const rightOf = (version: Version, list: Question[]) => list.filter((q) => q[version] === 'right').length

function layout(view: View, width: number) {
  const phone = width < 640
  const height = phone ? 430 : 330
  const spots: Record<Version, Map<string, Spot>> = { before: new Map(), now: new Map() }
  const base: Record<Version, number> = { before: height / 2 + 8, now: height - 28 }

  if (view === 'right') {
    const across = phone ? 10 : 20
    const step = phone ? Math.min(34, width / 10) : Math.min(48, (width - 150) / 20)
    const r = step * 0.36
    VERSIONS.forEach((v, row) => {
      const top = phone ? 40 + row * 210 : 52 + row * 160
      byMark(v, questions).forEach((q, i) =>
        spots[v].set(q.id, { x: step / 2 + (i % across) * step, y: top + step / 2 + Math.floor(i / across) * step, r }),
      )
    })
  } else if (view === 'skills' && phone) {
    const step = Math.min(17, (width - 12) / 20)
    SKILLS.forEach(({ skill }, row) => {
      const mine = questions.filter((q) => q.timing.skill === skill)
      VERSIONS.forEach((v, side) =>
        byMark(v, mine).forEach((q, i) =>
          spots[v].set(q.id, { x: step / 2 + i * step + side * (width / 2 + 4), y: row * 84 + 46, r: step * 0.38 }),
        ),
      )
    })
  } else if (view === 'skills') {
    const column = width / SKILLS.length
    const step = Math.min(34, column / 5)
    const r = step * 0.36
    SKILLS.forEach(({ skill }, c) => {
      const mine = questions.filter((q) => q.timing.skill === skill)
      VERSIONS.forEach((v, side) =>
        byMark(v, mine).forEach((q, i) =>
          spots[v].set(q.id, {
            x: c * column + step / 2 + (i % 2) * step + side * step * 2.35,
            y: height - 96 - Math.floor(i / 2) * step,
            r,
          }),
        ),
      )
    })
  } else {
    const r = phone ? 3.5 : 5
    const step = r * 2 + 2.5
    const { max } = AXIS[view]
    VERSIONS.forEach((v) => {
      const piles = new Map<number, number>()
      const value = (q: Question) => (view === 'cost' ? q.timing[v].usd * 1000 : q.timing[v].ms / 1000)
      ;[...questions]
        .sort((a, b) => value(a) - value(b))
        .forEach((q) => {
          const column = Math.round(((value(q) / max) * width) / step)
          const level = piles.get(column) ?? 0
          piles.set(column, level + 1)
          spots[v].set(q.id, { x: column * step, y: base[v] - r - 2 - level * step, r })
        })
    })
  }
  return { phone, height, spots, base }
}

function look(version: Version, mark: Mark, view: View) {
  const marked = view === 'right' || view === 'skills'
  if (!marked || mark === 'right') return version === 'now' ? 'fill-hl stroke-ink' : 'fill-edge stroke-edge'
  return mark === 'wrong' ? 'fill-paper stroke-bad' : 'fill-paper stroke-edge/60'
}

// The 40 test questions, twice: as the first version did and as it does now. A new view moves the same dots.
export default function Dots({ view }: { view: View }) {
  const [ref, { width }] = useSize<HTMLDivElement>()
  const [active, setActive] = useState<{ version: Version; id: string } | null>(null)
  const [landed, setLanded] = useState(reducedMotion)

  useEffect(() => {
    const timer = setTimeout(() => setLanded(true), 150)
    return () => clearTimeout(timer)
  }, [])
  useEffect(() => setActive(null), [view])

  const { phone, height, spots, base } = layout(view, Math.max(width, 1))
  const picked = active && questions.find((q) => q.id === active.id)

  function readNearest(event: PointerEvent<SVGSVGElement>) {
    const box = event.currentTarget.getBoundingClientRect()
    const [px, py] = [event.clientX - box.left, event.clientY - box.top]
    let best: typeof active = null
    let distance = 26 ** 2
    for (const version of VERSIONS)
      spots[version].forEach((s, id) => {
        const away = (s.x - px) ** 2 + (s.y - py) ** 2
        if (away < distance) [best, distance] = [{ version, id }, away]
      })
    setActive(best)
  }

  const text = 'fill-muted text-sm'
  return (
    <div>
      <div ref={ref} style={{ height }}>
        {width > 0 && (
          <svg
            width={width}
            height={height}
            overflow="visible"
            className="block touch-pan-y"
            aria-hidden
            onPointerDown={readNearest}
            onPointerMove={readNearest}
            onPointerLeave={(e) => e.pointerType === 'mouse' && setActive(null)}
          >
            <g key={view} className="animate-fade-in">
              {view === 'right' &&
                VERSIONS.map((v, row) => {
                  const y = phone ? 24 + row * 210 : 36 + row * 160
                  const n = rightOf(v, questions)
                  return (
                    <g key={v}>
                      <text x={0} y={y} className={v === 'now' ? 'fill-ink text-sm font-medium' : text}>
                        {NAME[v]}
                        {phone && `, ${n} right`}
                      </text>
                      {!phone && (
                        <text
                          x={width}
                          y={y + 88}
                          textAnchor="end"
                          className={`font-serif text-8xl font-medium tracking-tighter ${v === 'now' ? 'fill-ink' : 'fill-edge'}`}
                        >
                          {n}
                        </text>
                      )}
                    </g>
                  )
                })}

              {(view === 'cost' || view === 'wait') && (
                <>
                  {VERSIONS.map((v) => {
                    const x = (AXIS[view].middle[v] / AXIS[view].max) * width
                    const top = Math.min(...[...spots[v].values()].map((s) => s.y)) - 18
                    return (
                      <g key={v}>
                        <line x1={0} x2={width} y1={base[v]} y2={base[v]} className="stroke-line" />
                        <text x={Math.min(Math.max(x, 80), width - 80)} y={top} textAnchor="middle" className={text}>
                          {NAME[v]} <tspan className="fill-ink font-semibold">{MIDDLE[view][v]}</tspan>
                        </text>
                      </g>
                    )
                  })}
                  {AXIS[view].ticks.map((t) => (
                    <text
                      key={t}
                      x={(t / AXIS[view].max) * width}
                      y={height - 8}
                      textAnchor={t === 0 ? 'start' : t === AXIS[view].max ? 'end' : 'middle'}
                      className="fill-muted font-mono text-xs"
                    >
                      {AXIS[view].tick(t)}
                    </text>
                  ))}
                </>
              )}

              {view === 'skills' && (
                <foreignObject x={0} y={phone ? 0 : height - 70} width={width} height={phone ? height : 70}>
                  <div className="grid auto-rows-[84px] sm:grid-cols-5">
                    {SKILLS.map(({ skill, title }) => {
                      const mine = questions.filter((q) => q.timing.skill === skill)
                      return (
                        <p key={skill} className="flex flex-row-reverse justify-between text-sm sm:block sm:pr-6 sm:text-base">
                          <span className="block font-semibold tabular-nums">
                            {rightOf('before', mine)} → {rightOf('now', mine)} of {mine.length}
                          </span>
                          <span className="block text-muted sm:text-sm">{title}</span>
                        </p>
                      )
                    })}
                  </div>
                </foreignObject>
              )}
            </g>

            {VERSIONS.flatMap((v) =>
              questions.map((q, i) => {
                const spot = spots[v].get(q.id)!
                const on = active?.id === q.id && active.version === v
                return (
                  <circle
                    key={`${v}-${q.id}`}
                    r={1}
                    vectorEffect="non-scaling-stroke"
                    strokeWidth={1.5}
                    className={`transition-[transform,fill,stroke] duration-700 ease-in-out ${look(v, q[v], view)}`}
                    style={{
                      transform: `translate(${spot.x}px, ${landed ? spot.y : -40}px) scale(${spot.r * (on ? 1.35 : 1)})`,
                      transitionDelay: on ? '0ms' : `${i * 6}ms`,
                      transitionDuration: on ? '120ms' : undefined,
                    }}
                  />
                )
              }),
            )}
          </svg>
        )}
      </div>
      <p className="mt-4 min-h-[3rem] text-sm text-muted sm:min-h-[1.5rem]">
        {picked && active ? (
          <>
            <span className="font-medium text-ink">
              {NAME[active.version]}: {LABEL[picked[active.version]].toLowerCase()}, {seconds(picked.timing[active.version].ms)},{' '}
              {usd(picked.timing[active.version].usd)}.
            </span>{' '}
            {picked.question}
          </>
        ) : (
          <span className="flex flex-wrap gap-x-5 gap-y-1">
            <span>Each dot is a real question. Point at or tap one to read it.</span>
            {(view === 'right' || view === 'skills') && (
              <>
                <Key look="bg-edge border-edge">Right, first version</Key>
                <Key look="bg-hl border-ink">Right, now</Key>
                <Key look="border-edge/60">Couldn't tell</Key>
                <Key look="border-bad">Wrong or incomplete</Key>
              </>
            )}
          </span>
        )}
      </p>
    </div>
  )
}

function Key({ look, children }: { look: string; children: string }) {
  return (
    <span className="inline-flex items-center gap-1.5">
      <i className={`h-3 w-3 rounded-full border-[1.5px] ${look}`} />
      {children}
    </span>
  )
}
