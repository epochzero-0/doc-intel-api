export const seconds = (ms: number) => `${(ms / 1000).toFixed(1)} s`

// Two significant digits: 0.0041, not 0.00.
export const usd = (n: number) => (n === 0 ? 'US$0' : `US$${n.toFixed(Math.max(2, 1 - Math.floor(Math.log10(n))))}`)
