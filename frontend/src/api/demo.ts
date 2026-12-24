import axios, { isAxiosError } from 'axios'
import api from './axios'
import type { DemoAnswer, DemoPolicy, Thumbs } from '../types'

// The demo has no login, so it uses its own client: no token goes out, and nothing redirects to /login.
// The server ends a question within 45 seconds.
const http = axios.create({ baseURL: api.defaults.baseURL, timeout: 60_000 })

// DEV is false in a production build, which removes this block and the fake data with it.
if (import.meta.env.DEV && import.meta.env.VITE_FAKE_API === '1') {
  http.defaults.adapter = async (config) => (await import('./demoFake')).fakeAdapter(config)
}

export const demoApi = {
  policies: async (): Promise<DemoPolicy[]> => (await http.get<DemoPolicy[]>('/demo/documents')).data,

  ask: async (document: string, query: string): Promise<DemoAnswer> =>
    (await http.post<DemoAnswer>('/demo/chat', { document, query })).data,

  feedback: async (requestId: string, thumbs: Thumbs): Promise<void> => {
    await http.post('/demo/feedback', { request_id: requestId, thumbs })
  },
}

export function demoErrorInfo(error: unknown): { status?: number; code?: string } {
  if (!isAxiosError(error)) return {}
  return { status: error.response?.status, code: error.response?.data?.code }
}
