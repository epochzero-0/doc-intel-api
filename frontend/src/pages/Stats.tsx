import { useEffect, type ReactNode } from 'react'
import { seconds, usd } from '../components/Stats/format'
import Spread from '../components/Stats/Spread'
import { ButtonLink } from '../components/ui/Button'
import Logo from '../components/ui/Logo'
import { timings, type Skill } from './statsTimings'
import { testQuestions, type Mark } from './testQuestions'

const RESULTS = 'https://github.com/epochzero-0/doc-intel-api/blob/main/RESULTS.md'

const SKILLS: { skill: Skill; title: string; example: string }[] = [
  { skill: 'exclusion', title: "Finds what isn't covered", example: 'q022' },
  { skill: 'condition', title: 'Finds the conditions', example: 'q026' },
  { skill: 'table', title: 'Reads tables', example: 'q070' },
  { skill: 'two-place', title: 'Joins two parts of a document', example: 'q054' },
  { skill: 'refuse', title: "Says when it isn't there", example: 'q060' },
]

// Medians over the 40 questions of runs/final-test. Turning the question into numbers runs beside the first step.
const STEPS = [
  { name: 'Rewords the question', why: "so it also searches in the document's own words", ms: 1375, fill: 'bg-surface-2' },
  { name: 'Picks the best passages', why: 'by reading 30 and keeping the few that matter', ms: 1084, fill: 'bg-hl-soft' },
  { name: 'Writes the answer', why: 'with the page for each claim', ms: 2216, fill: 'bg-hl' },
]

const LABEL: Record<Mark, string> = { right: 'Right', refused: "Couldn't tell", wrong: 'Wrong or incomplete' }
const LINK = 'rounded-sm underline decoration-edge underline-offset-4 hover:decoration-ink'

const rows = testQuestions.map((q) => ({ ...q, timing: timings[q.id] }))
const points = (key: 'ms' | 'usd', scale: number) =>
  rows.map(({ id, question, timing }) => ({
    id,
    question,
    before: timing.before[key] * scale,
    now: timing.now[key] * scale,
  }))
const dollars = (n: number) => `US$${n.toFixed(2)}`

function Figure({ value, of, children }: { value: string; of?: string; children: ReactNode }) {
  return (
    <div className="grid content-start gap-2 border-t border-ink pt-4">
      <p className="flex items-baseline gap-2">
        <span className="font-serif text-5xl font-medium tracking-tight">{value}</span>
        {of && <span className="text-lg text-muted">{of}</span>}
      </p>
      <p className="max-w-[30ch] text-balance text-muted">{children}</p>
    </div>
  )
}

function Section({ id, title, intro, children }: { id: string; title: string; intro?: ReactNode; children: ReactNode }) {
  return (
    <section aria-labelledby={id} className="border-t border-line py-14 lg:py-20">
      <div className="mb-10 grid gap-3">
        <h2 id={id} className="font-serif text-4xl font-medium tracking-tight">
          {title}
        </h2>
        {intro && <p className="max-w-prose text-muted">{intro}</p>}
      </div>
      {children}
    </section>
  )
}

// One square for each question of this kind, filled when it was right.
function Squares({ right, total, now }: { right: number; total: number; now?: boolean }) {
  return (
    <div className="flex items-center gap-3 sm:gap-4">
      <span className={`w-20 flex-none text-sm sm:w-24 ${now ? 'font-medium' : 'text-muted'}`}>{now ? 'Now' : 'First version'}</span>
      <span className="flex gap-1" aria-hidden>
        {Array.from({ length: total }, (_, i) => (
          <i
            key={i}
            className={`h-6 w-3.5 rounded-sm sm:w-6 ${
              i >= right ? 'border border-line' : now ? 'border border-ink/70 bg-hl' : 'bg-edge/60'
            }`}
          />
        ))}
      </span>
      <span className={`whitespace-nowrap text-sm tabular-nums ${now ? 'font-semibold' : 'text-muted'}`}>
        {right} of {total}
      </span>
    </div>
  )
}

function Skills() {
  return (
    <ul>
      {SKILLS.map(({ skill, title, example }) => {
        const mine = rows.filter((r) => r.timing.skill === skill)
        const right = (version: 'before' | 'now') => mine.filter((r) => r[version] === 'right').length
        return (
          <li
            key={skill}
            className="grid gap-4 border-t border-line py-6 first:border-t-0 first:pt-0 lg:grid-cols-2 lg:items-center lg:gap-16"
          >
            <div className="grid gap-1">
              <h3 className="text-lg font-medium">{title}</h3>
              <p className="max-w-prose font-serif text-lg leading-snug text-muted">
                “{testQuestions.find((q) => q.id === example)?.question}”
              </p>
            </div>
            <div className="grid gap-2">
              <Squares right={right('before')} total={mine.length} />
              <Squares right={right('now')} total={mine.length} now />
            </div>
          </li>
        )
      })}
    </ul>
  )
}

function Steps() {
  const total = STEPS.reduce((sum, s) => sum + s.ms, 0)
  return (
    <ol className="grid gap-6 sm:flex sm:gap-0.5">
      {STEPS.map((s) => (
        <li key={s.name} className="grid content-start gap-3" style={{ flexBasis: `${(s.ms / total) * 100}%` }}>
          <span className={`flex h-14 items-center rounded-sm border border-ink/70 px-3 font-semibold tabular-nums ${s.fill}`}>
            {seconds(s.ms)}
          </span>
          <span className="pr-4">
            <span className="block font-medium">{s.name}</span>
            <span className="text-sm text-muted">{s.why}</span>
          </span>
        </li>
      ))}
    </ol>
  )
}

function Table() {
  return (
    <details className="mt-10 border-t border-line pt-4">
      <summary className="cursor-pointer rounded-sm py-2 font-medium">All 40 questions as a table</summary>
      <div role="region" aria-label="All 40 questions" tabIndex={0} className="mt-3 overflow-x-auto rounded border border-line">
        <table className="w-full text-left text-sm tabular-nums">
          <thead>
            <tr className="whitespace-nowrap text-muted">
              {['Question', 'First version', 'Now', 'Wait before', 'Wait now', 'Cost before', 'Cost now'].map((name) => (
                <th key={name} scope="col" className="px-3 py-2 font-medium">
                  {name}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map(({ id, question, before, now, timing }) => (
              <tr key={id} className="border-t border-line align-top">
                <th scope="row" className="min-w-[20rem] px-3 py-2 font-normal">
                  {question}
                </th>
                {[
                  LABEL[before],
                  LABEL[now],
                  seconds(timing.before.ms),
                  seconds(timing.now.ms),
                  usd(timing.before.usd),
                  usd(timing.now.usd),
                ].map((cell, i) => (
                  <td key={i} className="whitespace-nowrap px-3 py-2">
                    {cell}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  )
}

export default function Stats() {
  useEffect(() => {
    const previous = document.title
    document.title = 'How good is it? | Doc Intel'
    return () => {
      document.title = previous
    }
  }, [])

  return (
    <div className="min-h-screen">
      <header className="mx-auto flex h-16 max-w-page items-center justify-between gap-4 px-4 sm:px-6">
        <Logo />
        <ButtonLink to="/demo" size="sm">
          Try the demo
        </ButtonLink>
      </header>

      <main className="mx-auto max-w-page px-4 pb-20 sm:px-6">
        <div className="grid gap-12 pb-14 pt-10 lg:gap-16 lg:pb-20 lg:pt-16">
          <div className="grid gap-4">
            <h1 className="font-serif text-5xl font-medium tracking-tight sm:text-6xl">How good is it?</h1>
            <p className="max-w-prose text-balance text-lg text-muted">
              I tested it on 40 questions about seven real travel policies, kept aside while I built it.
            </p>
          </div>
          <div className="grid gap-x-8 gap-y-10 sm:grid-cols-2 lg:grid-cols-4">
            <Figure value="32" of="of 40">
              answers right. The first version got 15.
            </Figure>
            <Figure value="29" of="of 30">
              times it pointed to a page that holds the answer.
            </Figure>
            <Figure value="10" of="of 10">
              times the policy had no answer, it said so and didn't guess.
            </Figure>
            <Figure value="US$0.92">for 1,000 questions. The first version cost US$2.94.</Figure>
          </div>
        </div>

        <Section
          id="skills"
          title="What it can do"
          intro="Five kinds of question, with a real one from the test for each. Every square is a question, filled if the answer was right."
        >
          <Skills />
        </Section>

        <Section
          id="cost"
          title="A third of the cost, for a longer wait"
          intro="It now uses a smaller, cheaper model and gives it better passages to read. That adds about three seconds."
        >
          <div className="grid grid-cols-[minmax(0,1fr)] gap-12">
            <Spread
              title="Cost of 1,000 questions like it"
              points={points('usd', 1000)}
              max={4.5}
              ticks={[0, 1, 2, 3, 4]}
              middle={{ before: { at: 2.94, label: 'US$2.94 on average' }, now: { at: 0.92, label: 'US$0.92 on average' } }}
              format={dollars}
            />
            <Spread
              title="Wait for an answer"
              points={points('ms', 0.001)}
              max={7}
              ticks={[0, 1, 2, 3, 4, 5, 6, 7]}
              middle={{ before: { at: 1.427, label: '1.4 s typical' }, now: { at: 4.764, label: '4.8 s typical' } }}
              format={(s) => (Number.isInteger(s) ? `${s} s` : `${s.toFixed(1)} s`)}
            />
          </div>
          <Table />
        </Section>

        <Section id="steps" title="Where the wait goes" intro="The typical time each step takes. The search itself is a fraction of a second.">
          <Steps />
        </Section>

        <Section id="misses" title="What it still gets wrong">
          <div className="grid gap-x-8 gap-y-10 sm:grid-cols-3">
            <Figure value="5" of="of 40">
              times it said it couldn't tell, though the policy has the answer.
            </Figure>
            <Figure value="3" of="of 40">
              answers were wrong or left something out.
            </Figure>
            <Figure value="6" of="of 40">
              answers made a claim that the passages they cite don't fully support.
            </Figure>
          </div>
          <p className="mt-12 max-w-prose text-muted">
            On a different kind of document, a US tax guide, it went from 6 to 12 of 15 with no changes made for it. A second AI
            model marked the answers against written rules, and I marked a sample by hand to check it.{' '}
            <a href={RESULTS} className={`${LINK} text-ink`}>
              Every score, and how it was marked
            </a>
          </p>
        </Section>
      </main>
    </div>
  )
}
