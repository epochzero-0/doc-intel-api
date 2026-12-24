// A document as a stack seen from the front: one page is pulled out, its neighbours show an edge, and the
// rest close up until they are only lines.
export type Sheet = { page: number; far: boolean; left: number; top: number; width: number; height: number; z: number; fade: number }

const gap = (k: number) => 0.8 ** (k - 1) + 0.045

function reach(k: number) {
  let total = 0
  for (let i = 1; i <= k; i++) total += gap(i)
  return total
}

type Box = { width: number; pageWidth: number; pageHeight: number; page: number; pages: number; top: number; spread?: number }

// Where the pulled-out page sits, and every other page around it.
export function stack({ width, pageWidth: w, pageHeight: h, page, pages, top, spread = Infinity }: Box) {
  const span = reach(page - 1) + reach(pages - page)
  const unit = Math.min(spread, (width - w - 4) / span)
  const left = (width - w - span * unit) / 2 + reach(page - 1) * unit

  const sheets: Sheet[] = []
  for (let n = 1; n <= pages; n++) {
    const k = Math.abs(n - page)
    if (k === 0) continue
    const scale = 0.93 - Math.min(k, 9) * 0.012
    const shift = reach(k) * unit
    sheets.push({
      page: n,
      far: k > 9,
      left: n < page ? left - shift : left + w + shift - w * scale,
      top: top + (h * (1 - scale)) / 2,
      width: w * scale,
      height: h * scale,
      z: pages - k,
      fade: Math.min(0.5, k * 0.1),
    })
  }
  return { left, sheets }
}
