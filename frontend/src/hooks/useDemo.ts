import { useRef, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { demoApi, demoErrorInfo } from '../api/demo'
import { errorMessage } from '../api/errors'
import type { DemoPolicy, DemoTurn } from '../types'

const POLICIES = ['demo', 'policies']

export function useDemo() {
  const queryClient = useQueryClient()
  const policies = useQuery({ queryKey: POLICIES, queryFn: demoApi.policies })
  // Newest first, so an answer lands beside the question box.
  const [turns, setTurns] = useState<DemoTurn[]>([])
  // The turn last asked or retried, which is the one to announce.
  const [currentId, setCurrentId] = useState<number | null>(null)
  const [remaining, setRemaining] = useState<number | null>(null)
  const [isWorking, setIsWorking] = useState(false)
  const busy = useRef(false)
  const nextId = useRef(1)

  const run = async (turn: DemoTurn) => {
    const update = (patch: Partial<DemoTurn>) =>
      setTurns((all) => all.map((t) => (t.id === turn.id ? { ...t, ...patch } : t)))

    busy.current = true
    setIsWorking(true)
    setCurrentId(turn.id)
    try {
      const result = await demoApi.ask(turn.policy.id, turn.query)
      setRemaining(result.remaining_today)
      update({ status: 'done', result })
    } catch (error) {
      const { status, code } = demoErrorInfo(error)
      if (code === 'visitor_limit') setRemaining(0)
      // The list is out of date if it offered a policy the server doesn't have.
      if (status === 404) queryClient.invalidateQueries({ queryKey: POLICIES })
      update({
        status: 'error',
        error: errorMessage(error, 'Something went wrong on the server. Try again in a minute.'),
        // Asking again can't help past a limit, or with a policy or question the server turned down.
        canRetry: status === undefined || status >= 500,
      })
    } finally {
      busy.current = false
      setIsWorking(false)
    }
  }

  const ask = (policy: DemoPolicy, query: string) => {
    if (busy.current) return
    const turn: DemoTurn = { id: nextId.current++, query, policy, status: 'working' }
    setTurns((all) => [turn, ...all])
    void run(turn)
  }

  const retry = (turn: DemoTurn) => {
    if (busy.current) return
    setTurns((all) => all.map((t) => (t.id === turn.id ? { ...t, status: 'working', error: undefined } : t)))
    void run(turn)
  }

  return { policies, turns, current: turns.find((t) => t.id === currentId), ask, retry, remaining, isWorking }
}
