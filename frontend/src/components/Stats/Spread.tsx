import { useState, type KeyboardEvent, type PointerEvent } from 'react'
import { useSize } from '../../hooks/useSize'

type Version = 'before' | 'now'
export type Point = { id: string; question: string; before: number; now: number }

const R = 5
const STEP = R * 2 + 2 // a dot and the gap to the next
const LABEL: Record<Version, string> = { before: 'First version', now: 'Now' }

// Dots at the same value pile up from the line.
function pile(points: Point[], version: Version, x: (v: number) => number) {
  const heights = new Map<number, number>()
  return [...points]
    .sort((a, b) => a[version] - b[version])
    .map((p) => {
      const column = Math.round(x(p[version]) / STEP)
      const level = heights.get(column) ?? 0
      heights.set(column, level + 1)
      return { ...p, version, cx: column * STEP, level }
    })
}

type Props = {
  title: string
  points: Point[]
  max: number
  ticks: number[]
  middle: Record<Version, { at: number; label: string }>
  format: (v: number) => string
}

// Every test question as one dot, the first version above today's, on the same scale.
export default function Spread({ title, points, max, ticks, middle, format }: Props) {
  const [ref, { width }] = useSize<HTMLDivElement>()
  const [active, setActive] = useState<number | null>(null)

  const inner = Math.max(0, width - 2 * STEP)
  const x = (v: number) => STEP + (v / max) * inner
  const rows = (['before', 'now'] as const).map((version) => {
    const dots = pile(points, version, x)
    return { version, dots, height: 40 + Math.max(...dots.map((d) => d.level + 1)) * STEP }
  })
  let y = 0
  const placed = rows.map((row) => {
    y += row.height
    return { ...row, base: y }
  })
  const dots = placed.flatMap((row) => row.dots.map((d) => ({ ...d, cy: row.base - R - 2 - d.level * STEP })))
  const picked = active === null ? undefined : dots[active]

  function onPointerMove(event: PointerEvent<SVGSVGElement>) {
    const box = event.currentTarget.getBoundingClientRect()
    const [px, py] = [event.clientX - box.left, event.clientY - box.top]
    let best = 0
    let distance = Infinity
    dots.forEach((d, i) => {
      const away = (d.cx - px) ** 2 + (d.cy - py) ** 2
      if (away < distance) [best, distance] = [i, away]
    })
    setActive(distance < 30 ** 2 ? best : null)
  }

  function onKeyDown(event: KeyboardEvent) {
    const by = { ArrowRight: 1, ArrowLeft: -1 }[event.key]
    if (!by) return
    event.preventDefault()
    setActive((i) => (i === null ? 0 : (i + by + dots.length) % dots.length))
  }

  return (
    <figure className="grid min-w-0 grid-cols-[minmax(0,1fr)] gap-3">
      <figcaption className="font-medium">{title}</figcaption>
      <div ref={ref} className="overflow-hidden">
        {width > 0 && (
          <svg
            width={width}
            height={y + 26}
            role="img"
            aria-label={`${title}. ${LABEL.before}: ${middle.before.label}. ${LABEL.now}: ${middle.now.label}.`}
            tabIndex={0}
            className="block touch-pan-y rounded-sm"
            onPointerMove={onPointerMove}
            onPointerLeave={() => setActive(null)}
            onKeyDown={onKeyDown}
            onBlur={() => setActive(null)}
          >
            {placed.map(({ version, base, height }) => (
              <g key={version}>
                <line x1={0} x2={width} y1={base} y2={base} className="stroke-line" />
                <line
                  x1={x(middle[version].at)}
                  x2={x(middle[version].at)}
                  y1={base - height + 26}
                  y2={base}
                  className="stroke-ink"
                  strokeDasharray="2 3"
                />
                <text x={Math.min(Math.max(x(middle[version].at), 105), width - 105)} y={base - height + 18} textAnchor="middle" className="fill-ink text-sm">
                  <tspan className="fill-muted">{LABEL[version]} </tspan>
                  <tspan className="font-semibold">{middle[version].label}</tspan>
                </text>
              </g>
            ))}
            {dots.map((d, i) => (
              <circle
                key={`${d.version}-${d.id}`}
                cx={d.cx}
                cy={d.cy}
                r={i === active ? R + 2 : R}
                strokeWidth={1.25}
                className={d.version === 'now' ? 'fill-hl stroke-ink' : 'fill-edge stroke-edge'}
              />
            ))}
            {ticks.map((t) => (
              <text
                key={t}
                x={t === 0 ? 0 : Math.min(x(t), width)}
                y={y + 20}
                textAnchor={t === 0 ? 'start' : t === max ? 'end' : 'middle'}
                className="fill-muted font-mono text-xs">
                {format(t)}
              </text>
            ))}
          </svg>
        )}
      </div>
      <p className="min-h-[2.75rem] text-sm text-muted" aria-live="polite">
        {picked ? (
          <>
            <span className="font-medium text-ink">
              {LABEL[picked.version]}, {format(picked[picked.version])}.
            </span>{' '}
            {picked.question}
          </>
        ) : (
          'Each dot is one of the 40 questions. Point at one to read it.'
        )}
      </p>
    </figure>
  )
}
