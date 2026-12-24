import { AxiosError, type AxiosResponse, type InternalAxiosRequestConfig } from 'axios'
import type { DemoAnswer, DemoChunk, DemoPolicy } from '../types'

// Development only: answers the /demo routes with the shapes in docs/demo-api.md. It is all made up.
// /demo?fake=<case> picks what comes back:
//   chat       refusal, refusal-cited, refusal-empty, multi, null-page, null-section, null-both, no-chunks, long, last,
//              visitor_limit, demo_limit, answer_unavailable, not_found, invalid, gateway, offline, slow
//   documents  docs-empty, docs-offline, docs-slow
//   feedback   feedback-404, feedback-offline
// With no case, a question containing "cost" is refused and any other is answered.

const policies: DemoPolicy[] = [
  {
    id: 'singtel',
    title: 'Singtel Trip Protect',
    publisher: 'Singtel',
    pages: 10,
    pdf_url:
      'https://singtel.com/content/dam/singtel/personal/products-services/lifestyle-services/travelprotect/trip-protect-policy-wording.pdf',
  },
  {
    id: 'directasia',
    title: 'DirectAsia Travel, version 10.0, 1 Jul 2026',
    publisher: 'DirectAsia',
    pages: 31,
    pdf_url: 'https://www.directasia.com/sites/default/files/2026-06/DirectAsia_TR_Policy_Wording.pdf',
  },
]

const chunk = (over: Partial<DemoChunk> = {}): DemoChunk => ({
  id: 3481,
  document_id: 12,
  chunk_index: 20,
  content: 'This Policy does not cover any claims arising… 14. Motorcycling',
  reason: 'match',
  page: 6,
  section: 'General Exclusions',
  ...over,
})
const schedule = chunk({ id: 3466, chunk_index: 5, content: 'Schedule of Benefits…', page: 2, section: 'Schedule of Benefits' })

let remaining = 10
let requests = 0

function reply(over: Partial<DemoAnswer>, chunks: DemoChunk[]): DemoAnswer {
  remaining = Math.max(0, remaining - 1)
  requests += 1
  return {
    request_id: `fake-${requests}`,
    remaining_today: remaining,
    refused: false,
    answer:
      'No. Singtel Trip Protect excludes claims arising from motorcycling, with no exception for having a licence [1].',
    ...over,
    metadata: { total_chunks_found: chunks.length, sources: [{ document_id: 12, filename: 'singtel.pdf' }], chunks },
  }
}

const REFUSAL = "I don't have enough information in your documents to settle this."

const refusal = (chunks: DemoChunk[], more = 'Nearest sections: Schedule of Benefits (p. 2); Premium (p. 9).') =>
  reply(
    {
      refused: true,
      answer: chunks.length ? `${REFUSAL} ${more}` : REFUSAL,
    },
    chunks,
  )

const errors: Record<string, [number, unknown]> = {
  visitor_limit: [
    429,
    { code: 'visitor_limit', detail: "You've asked today's 10 questions. The count resets at midnight UTC." },
  ],
  demo_limit: [429, { code: 'demo_limit', detail: 'The demo has used its budget for today. It resets at midnight UTC.' }],
  answer_unavailable: [
    503,
    { code: 'answer_unavailable', detail: "The answer service isn't responding. Try again in a minute." },
  ],
  not_found: [404, { detail: 'No such document' }],
  invalid: [422, { detail: [{ loc: ['body', 'query'], msg: 'String should have at least 1 character' }] }],
  gateway: [504, '<html>Gateway Timeout</html>'],
}

function chat(fake: string, query: string): [number, unknown] {
  if (errors[fake]) return errors[fake]
  switch (fake) {
    case 'refusal':
      return [200, refusal([schedule])]
    case 'refusal-cited':
      return [200, refusal([schedule, chunk()], 'It does exclude claims arising from motorcycling [2].')]
    case 'refusal-empty':
      return [200, refusal([])]
    case 'null-page':
      return [200, reply({}, [chunk({ page: null })])]
    case 'null-section':
      return [200, reply({}, [chunk({ section: null })])]
    case 'null-both':
      return [200, reply({}, [chunk({ page: null, section: null })])]
    case 'no-chunks':
      return [200, reply({}, [])]
    case 'long':
      return [200, reply({}, [chunk({ content: 'Made-up passage text, long enough to be cut short. '.repeat(20) })])]
    case 'last':
      remaining = 1
      return [200, reply({}, [chunk()])]
    case 'multi':
      return [
        200,
        reply({ answer: 'No. Motorcycling is excluded [1][3]. The limits are in the schedule [2].' }, [
          chunk(),
          schedule,
          chunk({ id: 3482, chunk_index: 21, section: null, page: 7, reason: 'something_new' }),
          chunk({ id: 3460, chunk_index: 0, section: 'Definitions', page: 1, reason: 'opening' }),
        ]),
      ]
  }
  return [200, /\bcost/i.test(query) ? refusal([schedule]) : reply({}, [chunk()])]
}

const wait = (ms: number) => new Promise((done) => setTimeout(done, ms))

export async function fakeAdapter(config: InternalAxiosRequestConfig): Promise<AxiosResponse> {
  const fake = new URLSearchParams(window.location.search).get('fake') ?? ''
  const body = typeof config.data === 'string' ? JSON.parse(config.data) : config.data
  let offline = false
  let result: [number, unknown] = [404, { detail: 'Not Found' }]

  await wait(fake === 'slow' || fake === 'docs-slow' ? 8000 : 900)

  if (config.url === '/demo/documents') {
    offline = fake === 'docs-offline'
    result = [200, fake === 'docs-empty' ? [] : policies]
  } else if (config.url === '/demo/chat') {
    offline = fake === 'offline'
    if (!offline) result = chat(fake, body.query)
  } else if (config.url === '/demo/feedback') {
    offline = fake === 'feedback-offline'
    result = fake === 'feedback-404' ? [404, { detail: 'No such request' }] : [204, '']
  }

  if (offline) throw new AxiosError('Network Error', AxiosError.ERR_NETWORK, config)
  const [status, data] = result
  const response: AxiosResponse = { data, status, statusText: '', headers: {}, config }
  if (status >= 400) {
    throw new AxiosError(`Request failed with status code ${status}`, undefined, config, undefined, response)
  }
  return response
}
