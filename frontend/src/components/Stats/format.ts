export const day = (date: string) =>
  new Date(`${date}T00:00:00Z`).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', timeZone: 'UTC' })

export const count = (n: number, one: string, many = `${one}s`) => `${n.toLocaleString('en')} ${n === 1 ? one : many}`

export const seconds = (ms: number) => `${(ms / 1000).toFixed(1)} s`

// Two significant digits: 0.0041, not 0.00.
export const usd = (n: number) => (n === 0 ? 'US$0' : `US$${n.toFixed(Math.max(2, 1 - Math.floor(Math.log10(n))))}`)

// Under 20, one more question moves a percentage by 5 points or more, so the counts stand alone.
export const MIN_FOR_PERCENT = 20

// Never rounds to 0% or 100% when it isn't.
export function percent(part: number, whole: number) {
  const p = Math.round((part / whole) * 100)
  if (p === 0 && part > 0) return 'under 1%'
  if (p === 100 && part < whole) return 'over 99%'
  return `${p}%`
}
