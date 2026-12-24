import { useEffect, type ReactNode } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { demoApi, demoErrorInfo } from '../api/demo'
import { errorMessage } from '../api/errors'
import DayChart from '../components/Stats/DayChart'
import { count, day, MIN_FOR_PERCENT, percent, seconds, usd } from '../components/Stats/format'
import { Button, ButtonLink } from '../components/ui/Button'
import Logo from '../components/ui/Logo'
import Working from '../components/ui/Working'
import type { Stats as StatsData, StatsDay } from '../types'

const DAYS = 30

const REST = { fill: 'fill-edge', stroke: 'stroke-edge' }
const POINT = { fill: 'fill-ink', stroke: 'stroke-ink' }
const BAD = { fill: 'fill-bad', stroke: 'stroke-bad' }

function Figure({ label, value, note, children }: { label: string; value: string | null; note?: string; children: ReactNode }) {
  return (
    <div className="grid content-start gap-1">
      <h2 className="font-medium">{label}</h2>
      <p className="flex flex-wrap items-baseline gap-x-3">
        <span className={`text-title font-semibold ${value === null ? 'text-muted' : ''}`}>{value ?? 'None yet'}</span>
        {value !== null && note && <span className="text-muted">{note}</span>}
      </p>
      <p className="max-w-prose text-sm leading-relaxed text-muted">{children}</p>
    </div>
  )
}

function Row({ figures, chart }: { figures: ReactNode; chart: ReactNode }) {
  return (
    <section className="grid gap-8 border-t border-line py-10 lg:grid-cols-[0.6fr_1.4fr] lg:gap-16">
      <div className="grid content-start gap-8">{figures}</div>
      {chart}
    </section>
  )
}

const share = (part: number, whole: number) =>
  whole < MIN_FOR_PERCENT ? 'too few for a percentage' : percent(part, whole)

function Numbers({ data }: { data: StatsData }) {
  const { totals: t, daily } = data
  const dates = daily.map((d) => d.date)
  const any = (has: (d: StatsDay) => boolean) => daily.some(has)
  const unsupported = t.grounded_checked - t.grounded
  const ratings = t.thumbs_up + t.thumbs_down

  return (
    <>
      <Row
        figures={
          <>
            <Figure label="Questions" value={t.questions ? t.questions.toLocaleString('en') : null}>
              Asked in the public demo and by signed-in users.
              {t.errors > 0 && ` ${count(t.errors, 'question')} failed with an error and got no answer.`}
            </Figure>
            <Figure
              label="Refused"
              value={t.questions ? `${t.refused.toLocaleString('en')} of ${t.questions.toLocaleString('en')}` : null}
              note={share(t.refused, t.questions)}
            >
              When the document doesn't hold the answer, Doc Intel says so instead of guessing.
            </Figure>
          </>
        }
        chart={
          any((d) => d.questions > 0) && (
            <DayChart
              title="Questions each day"
              kind="bars"
              whole
              dates={dates}
              series={[
                { label: 'Answered', ...REST, values: daily.map((d) => d.questions - d.refused - d.errors) },
                { label: 'Refused', ...POINT, values: daily.map((d) => d.refused) },
                { label: 'Error', ...BAD, values: daily.map((d) => d.errors) },
              ]}
              axis={String}
              readout={(i) => {
                const d = daily[i]
                if (!d.questions) return 'no questions'
                return `${count(d.questions, 'question')}, ${d.refused} refused, ${count(d.errors, 'error')}`
              }}
            />
          )
        }
      />

      <Row
        figures={
          <Figure
            label="Backed by the document"
            value={t.grounded_checked ? `${t.grounded} of ${t.grounded_checked} checked` : null}
            note={share(t.grounded, t.grounded_checked)}
          >
            About 1 in 5 demo answers that aren't plain refusals gets an automatic check: do the passages it cites support
            what it says?
            {unsupported > 0 && ` ${count(unsupported, 'answer')} said something they didn't support.`}
          </Figure>
        }
        chart={
          any((d) => d.grounded_checked > 0) && (
            <DayChart
              title="Answers checked each day"
              kind="bars"
              whole
              dates={dates}
              series={[
                { label: 'Backed', ...REST, values: daily.map((d) => d.grounded) },
                { label: 'Not backed', ...BAD, values: daily.map((d) => d.grounded_checked - d.grounded) },
              ]}
              axis={String}
              readout={(i) => {
                const d = daily[i]
                return d.grounded_checked ? `${d.grounded} of ${d.grounded_checked} checked were backed` : 'none checked'
              }}
            />
          )
        }
      />

      <Row
        figures={
          <>
            <Figure label="Typical wait" value={t.p50_ms === null ? null : seconds(t.p50_ms)}>
              Half of all questions took this long or less.
            </Figure>
            <Figure label="Slow wait" value={t.p95_ms === null ? null : seconds(t.p95_ms)}>
              19 in 20 questions took this long or less.
              {t.p95_ms !== null &&
                t.questions < MIN_FOR_PERCENT &&
                ` With only ${count(t.questions, 'question')}, that is close to the slowest one.`}
            </Figure>
          </>
        }
        chart={
          any((d) => d.p50_ms !== null || d.p95_ms !== null) && (
            <DayChart
              title="Wait each day, in seconds"
              kind="lines"
              dates={dates}
              series={[
                { label: 'Slow wait', ...REST, values: daily.map((d) => d.p95_ms) },
                { label: 'Typical wait', ...POINT, values: daily.map((d) => d.p50_ms) },
              ]}
              axis={(ms) => String(ms / 1000)}
              readout={(i) => {
                const { p50_ms, p95_ms } = daily[i]
                if (p50_ms === null && p95_ms === null) return 'nothing to time'
                return `typical ${p50_ms === null ? 'none' : seconds(p50_ms)}, slow ${p95_ms === null ? 'none' : seconds(p95_ms)}`
              }}
            />
          )
        }
      />

      <Row
        figures={
          <Figure label="Cost per question" value={t.cost_per_question_usd === null ? null : usd(t.cost_per_question_usd)}>
            What the AI model charges to handle one question, on average.
            {t.cost_per_question_usd !== null && ` 1,000 questions would cost about US$${(t.cost_per_question_usd * 1000).toFixed(2)}.`}
          </Figure>
        }
        chart={
          any((d) => d.cost_per_question_usd !== null) && (
            <DayChart
              title="Cost per question each day, in US$"
              kind="lines"
              dates={dates}
              series={[{ label: 'Cost per question', ...POINT, values: daily.map((d) => d.cost_per_question_usd) }]}
              axis={(n) => String(Number(n.toPrecision(2)))}
              readout={(i) => {
                const cost = daily[i].cost_per_question_usd
                return cost === null ? 'no cost' : `${usd(cost)} per question`
              }}
            />
          )
        }
      />

      <Row
        figures={
          <Figure label="Thumbs" value={ratings ? `${t.thumbs_up} up, ${t.thumbs_down} down` : null}>
            What people thought of the demo's answers.
            {ratings > 0 && ` ${count(ratings, 'answer was', 'answers were')} rated. Rating is optional.`}
          </Figure>
        }
        chart={
          any((d) => d.thumbs_up + d.thumbs_down > 0) && (
            <DayChart
              title="Thumbs each day"
              kind="bars"
              whole
              dates={dates}
              series={[
                { label: 'Up', ...REST, values: daily.map((d) => d.thumbs_up) },
                { label: 'Down', ...BAD, values: daily.map((d) => d.thumbs_down) },
              ]}
              axis={String}
              readout={(i) => {
                const d = daily[i]
                return d.thumbs_up + d.thumbs_down ? `${d.thumbs_up} up, ${d.thumbs_down} down` : 'none'
              }}
            />
          )
        }
      />
    </>
  )
}

const COLUMNS: [string, (d: StatsDay) => string | number][] = [
  ['Questions', (d) => d.questions],
  ['Refused', (d) => (d.questions ? d.refused : 'none')],
  ['Errors', (d) => (d.questions ? d.errors : 'none')],
  ['Backed', (d) => (d.grounded_checked ? `${d.grounded} of ${d.grounded_checked}` : 'none')],
  ['Typical wait', (d) => (d.p50_ms === null ? 'none' : seconds(d.p50_ms))],
  ['Slow wait', (d) => (d.p95_ms === null ? 'none' : seconds(d.p95_ms))],
  ['Cost per question', (d) => (d.cost_per_question_usd === null ? 'none' : usd(d.cost_per_question_usd))],
  ['Thumbs up', (d) => (d.thumbs_up + d.thumbs_down ? d.thumbs_up : 'none')],
  ['Thumbs down', (d) => (d.thumbs_up + d.thumbs_down ? d.thumbs_down : 'none')],
]

function DayTable({ daily }: { daily: StatsDay[] }) {
  return (
    <details className="border-t border-line py-6">
      <summary className="cursor-pointer rounded-sm py-2 font-medium">Every day as a table</summary>
      <div
        role="region"
        aria-label="Every day as a table"
        tabIndex={0}
        className="mt-3 overflow-x-auto rounded border border-line"
      >
        <table className="w-full whitespace-nowrap text-right text-sm tabular-nums">
          <caption className="sr-only">Each day's numbers, newest first. Days are in UTC.</caption>
          <thead>
            <tr className="text-muted">
              <th scope="col" className="sticky left-0 bg-paper px-3 py-2 text-left font-medium">
                Day
              </th>
              {COLUMNS.map(([name]) => (
                <th key={name} scope="col" className="px-3 py-2 font-medium">
                  {name}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {[...daily].reverse().map((d) => (
              <tr key={d.date} className="border-t border-line">
                <th scope="row" className="sticky left-0 bg-paper px-3 py-2 text-left font-normal">
                  {day(d.date)}
                </th>
                {COLUMNS.map(([name, cell]) => {
                  const value = cell(d)
                  return (
                    <td key={name} className={`px-3 py-2 ${value === 'none' ? 'text-muted' : ''}`}>
                      {value}
                    </td>
                  )
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  )
}

export default function Stats() {
  // networkMode: offline, the default would wait forever instead of failing.
  const { data, error, isFetching, refetch } = useQuery({
    queryKey: ['stats', DAYS],
    queryFn: () => demoApi.stats(DAYS),
    networkMode: 'always',
  })

  useEffect(() => {
    const previous = document.title
    document.title = 'How Doc Intel is doing | Doc Intel'
    return () => {
      document.title = previous
    }
  }, [])

  const daily = data?.daily ?? []

  return (
    <div className="min-h-screen">
      <header className="mx-auto flex h-16 max-w-page items-center justify-between gap-4 px-4 sm:px-6">
        <Logo />
        <ButtonLink to="/demo" variant="quiet" size="sm">
          Ask a travel policy
        </ButtonLink>
      </header>

      <main className="mx-auto max-w-page px-4 pb-20 pt-8 sm:px-6 sm:pt-12">
        <div className="grid gap-2 pb-10">
          <h1 className="font-serif text-title font-medium">How Doc Intel is doing</h1>
          <p className="max-w-prose text-muted">
            Doc Intel answers questions about long documents and shows the page each answer came from. These are its
            numbers for the last {DAYS} days.
          </p>
          {daily.length > 0 && (
            <p className="text-sm text-muted">
              {day(daily[0].date)} to {day(daily[daily.length - 1].date)}. Days start at midnight UTC.
            </p>
          )}
        </div>

        {data ? (
          <>
            {data.totals.questions === 0 && (
              <p className="mb-10 rounded border border-line p-3 text-sm text-muted">
                No questions in the last {DAYS} days.{' '}
                <Link to="/demo" className="rounded-sm text-ink underline decoration-edge underline-offset-4 hover:decoration-ink">
                  Ask one
                </Link>
                .
              </p>
            )}
            <Numbers data={data} />
            {data.totals.questions > 0 && <DayTable daily={daily} />}
          </>
        ) : error ? (
          <div role="alert" className="grid gap-2 rounded border border-bad/30 bg-bad-soft p-3 text-sm text-bad">
            <p>
              {demoErrorInfo(error).status === undefined
                ? errorMessage(error, 'The numbers could not be loaded.')
                : 'The numbers could not be loaded. Try again in a minute.'}
            </p>
            <Button
              variant="ghost"
              size="sm"
              className="justify-self-start bg-paper"
              disabled={isFetching}
              onClick={() => refetch()}
            >
              Try again
            </Button>
          </div>
        ) : (
          <Working>Loading the numbers</Working>
        )}
      </main>
    </div>
  )
}
