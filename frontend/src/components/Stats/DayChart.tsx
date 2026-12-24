import { useEffect, useRef, useState, type KeyboardEvent, type PointerEvent } from 'react'
import { day } from './format'

export type Series = {
  label: string
  fill: string // a fill-* class
  stroke: string // the matching stroke-* class
  values: (number | null)[]
}

type Props = {
  title: string
  kind: 'bars' | 'lines'
  dates: string[]
  series: Series[] // bars stack in this order, from the bottom
  axis: (n: number) => string
  readout: (i: number) => string // one day in words, without its date
  whole?: boolean // counts, so no ticks between whole numbers
}

const PLOT = 150
const TOP = 10
const AXIS = 24
const GAP = 2

function ticks(max: number, whole = false) {
  if (max <= 0) return [0, 1]
  const power = 10 ** Math.floor(Math.log10(max / 3))
  let step = [1, 2, 5, 10].map((m) => m * power).find((s) => max / s <= 4)!
  if (whole) step = Math.max(1, step)
  return Array.from({ length: Math.ceil(max / step - 1e-9) + 1 }, (_, i) => i * step)
}

// A bar segment, with its top corners rounded when it is the end of the stack.
function bar(x: number, y: number, w: number, h: number, rounded: boolean) {
  const r = rounded ? Math.min(4, w / 2, h) : 0
  return `M${x},${y + h}V${y + r}q0,${-r} ${r},${-r}H${x + w - r}q${r},0 ${r},${r}V${y + h}Z`
}

// Splits a line wherever a day has no value, so nothing is drawn through a gap.
function runs(values: (number | null)[]) {
  const out: { i: number; v: number }[][] = []
  values.forEach((v, i) => {
    if (v === null) return
    if (i > 0 && values[i - 1] !== null) out[out.length - 1].push({ i, v })
    else out.push([{ i, v }])
  })
  return out
}

export default function DayChart({ title, kind, dates, series, axis, readout, whole }: Props) {
  const box = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(0)
  const [active, setActive] = useState<number | null>(null)

  useEffect(() => {
    const el = box.current
    if (!el) return
    const observer = new ResizeObserver(([entry]) => setWidth(entry.contentRect.width))
    observer.observe(el)
    return () => observer.disconnect()
  }, [])

  const n = dates.length
  const last = n - 1
  const tops = dates.map((_, i) => {
    const values = series.map((s) => s.values[i] ?? 0)
    return kind === 'bars' ? values.reduce((a, b) => a + b, 0) : Math.max(...values)
  })
  const scale = ticks(Math.max(...tops), whole)
  const max = scale[scale.length - 1]
  const left = Math.max(...scale.map((t) => axis(t).length)) * 6.8 + 8
  const band = Math.max(0, width - left) / n
  const x = (i: number) => left + band * (i + 0.5)
  const y = (v: number) => TOP + PLOT * (1 - v / max)
  const barWidth = Math.min(14, Math.max(2, band - GAP))
  const labels = [...new Set((width < 480 ? [0, 0.5, 1] : [0, 0.25, 0.5, 0.75, 1]).map((f) => Math.round(f * last)))]

  const point = (e: PointerEvent<HTMLDivElement>) => {
    const at = Math.floor((e.clientX - e.currentTarget.getBoundingClientRect().left - left) / band)
    setActive(Math.min(last, Math.max(0, at)))
  }

  const onKeyDown = (e: KeyboardEvent) => {
    const from = active ?? last
    const to = {
      ArrowLeft: from - 1,
      ArrowDown: from - 1,
      ArrowRight: from + 1,
      ArrowUp: from + 1,
      Home: 0,
      End: last,
    }[e.key]
    if (to === undefined) return
    e.preventDefault()
    setActive(Math.min(last, Math.max(0, to)))
  }

  const spoken = (i: number) => `${day(dates[i])}: ${readout(i)}`

  return (
    <div className="grid min-w-0 gap-3">
      <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1">
        <h3 className="text-sm font-medium">{title}</h3>
        {series.length > 1 && (
          <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted">
            {series.map((s) => (
              <li key={s.label} className="flex items-center gap-1.5">
                <svg aria-hidden width="12" height="10">
                  {kind === 'bars' ? (
                    <rect y="0" width="10" height="10" rx="2" className={s.fill} />
                  ) : (
                    <path d="M0 5H12" strokeWidth="2" className={s.stroke} />
                  )}
                </svg>
                {s.label}
              </li>
            ))}
          </ul>
        )}
      </div>

      {/* A slider over the days: arrow keys move it, and a screen reader hears that day's numbers. */}
      <div
        ref={box}
        role="slider"
        tabIndex={0}
        aria-label={`${title}. Day`}
        aria-valuemin={1}
        aria-valuemax={n}
        aria-valuenow={(active ?? last) + 1}
        aria-valuetext={spoken(active ?? last)}
        onKeyDown={onKeyDown}
        onFocus={() => setActive((i) => i ?? last)}
        onBlur={() => setActive(null)}
        onPointerDown={point}
        onPointerMove={point}
        onPointerLeave={(e) => {
          if (e.pointerType === 'mouse' && document.activeElement !== e.currentTarget) setActive(null)
        }}
        className="min-w-0 touch-pan-y rounded-sm"
        style={{ height: TOP + PLOT + AXIS }}
      >
        {width > 0 && (
          <svg aria-hidden width={width} height={TOP + PLOT + AXIS} className="block">
            {active !== null && kind === 'bars' && (
              <rect x={x(active) - band / 2} y={TOP} width={band} height={PLOT} className="fill-line" />
            )}
            {scale.map((t) => (
              <g key={t}>
                <line x1={left} x2={width} y1={y(t)} y2={y(t)} className={t === 0 ? 'stroke-edge' : 'stroke-line'} />
                <text x={left - 8} y={y(t) + 4} textAnchor="end" className="fill-muted font-mono text-[11px]">
                  {axis(t)}
                </text>
              </g>
            ))}
            {labels.map((i) => (
              <text
                key={i}
                x={i === 0 ? left : i === last ? width : x(i)}
                y={TOP + PLOT + 18}
                textAnchor={i === 0 ? 'start' : i === last ? 'end' : 'middle'}
                className="fill-muted font-mono text-[11px]"
              >
                {day(dates[i])}
              </text>
            ))}

            {kind === 'bars' &&
              dates.map((date, i) => {
                const parts = series.map((s) => ({ fill: s.fill, value: s.values[i] ?? 0 })).filter((p) => p.value > 0)
                let base = 0
                return parts.map((p, k) => {
                  const end = k === parts.length - 1
                  const bottom = y(base)
                  base += p.value
                  const height = Math.max(1, bottom - y(base) - (end ? 0 : GAP))
                  return (
                    <path
                      key={`${date}-${p.fill}`}
                      d={bar(x(i) - barWidth / 2, bottom - height, barWidth, height, end)}
                      className={p.fill}
                    />
                  )
                })
              })}

            {kind === 'lines' && (
              <>
                {active !== null && <line x1={x(active)} x2={x(active)} y1={TOP} y2={TOP + PLOT} className="stroke-edge" />}
                {series.map((s) => (
                  <g key={s.label}>
                    {runs(s.values).map((run) =>
                      run.length === 1 ? (
                        <circle key={run[0].i} cx={x(run[0].i)} cy={y(run[0].v)} r="4" className={s.fill} />
                      ) : (
                        <polyline
                          key={run[0].i}
                          points={run.map((p) => `${x(p.i)},${y(p.v)}`).join(' ')}
                          fill="none"
                          strokeWidth="2"
                          strokeLinejoin="round"
                          strokeLinecap="round"
                          className={s.stroke}
                        />
                      ),
                    )}
                    {active !== null && s.values[active] !== null && (
                      <circle
                        cx={x(active)}
                        cy={y(s.values[active] ?? 0)}
                        r="5"
                        strokeWidth="2"
                        className={`${s.fill} stroke-paper`}
                      />
                    )}
                  </g>
                ))}
              </>
            )}
          </svg>
        )}
      </div>

      <p aria-hidden className="min-h-10 text-sm sm:min-h-5">
        {active === null ? (
          <span className="text-muted">Point at a day, or use the arrow keys, to read it.</span>
        ) : (
          spoken(active)
        )}
      </p>
    </div>
  )
}
