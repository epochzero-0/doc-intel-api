// What the landing page's stage and trace show. Each answer is what the scored version gave, cut to its first sentences.
// Quotes from a policy stay under 15 words; the rest of its page is drawn as grey lines.
export type PageBlock =
  | { kind: 'heading' | 'text' | 'mark'; text: string }
  | { kind: 'lines'; widths: number[] }
  | { kind: 'break'; page: number }

export type Example = {
  id: string
  tab: string
  document: string
  page: number
  pdfUrl: string
  question: string
  answer: string
  cite: string
  blocks: PageBlock[]
}

const TAX_GUIDE = { document: 'US tax guide, 62 pages', pdfUrl: 'https://www.irs.gov/pub/irs-prior/p463--2025.pdf' }

export const examples: Example[] = [
  {
    id: 'policy',
    tab: 'Travel policy',
    document: 'Singtel Trip Protect, 10 pages',
    page: 5,
    pdfUrl:
      'https://singtel.com/content/dam/singtel/personal/products-services/lifestyle-services/travelprotect/trip-protect-policy-wording.pdf',
    question: 'I rented a scooter in Bali and crashed. Does my travel insurance pay?',
    answer:
      'The policy excludes claims arising directly or indirectly from motorcycling. A crash while riding a rented scooter falls within that exclusion.',
    cite: 'General Exclusions, p. 5',
    blocks: [
      { kind: 'heading', text: 'General Exclusions' },
      { kind: 'mark', text: 'This Policy does not cover any claims arising…' },
      { kind: 'lines', widths: [96, 88, 61] },
      { kind: 'break', page: 6 },
      { kind: 'lines', widths: [94] },
      { kind: 'mark', text: '14. Motorcycling' },
      { kind: 'lines', widths: [86, 95, 54] },
      { kind: 'lines', widths: [92, 80, 97, 66] },
    ],
  },
  {
    id: 'tax',
    tab: 'Tax guide',
    ...TAX_GUIDE,
    page: 19,
    question: 'I take work calls the whole drive from home to my office. Does that make the drive deductible?',
    answer:
      'No. Driving between home and your main or regular workplace is a personal commuting expense, and you can’t deduct it even if you work during the trip.',
    cite: 'Transportation, p. 19',
    blocks: [
      { kind: 'lines', widths: [95, 89, 58] },
      { kind: 'heading', text: 'Commuting expenses' },
      { kind: 'lines', widths: [92, 97, 85, 40] },
      { kind: 'mark', text: 'You can’t deduct commuting expenses even if you work during the commuting trip.' },
      { kind: 'lines', widths: [94, 88, 96, 71] },
      { kind: 'heading', text: 'Parking fees' },
      { kind: 'lines', widths: [90, 96, 83, 95, 52] },
    ],
  },
  {
    id: 'missing',
    tab: 'Not in the document',
    ...TAX_GUIDE,
    page: 20,
    question: "What's the mileage rate for business driving in 2026?",
    answer:
      "I don't have enough information in your documents to settle this. The excerpt gives a standard mileage rate of 70 cents per mile for business use in 2025, but it does not state the rate for 2026.",
    cite: 'Standard Mileage Rate, p. 20',
    blocks: [
      { kind: 'lines', widths: [91, 97, 64] },
      { kind: 'heading', text: 'Standard Mileage Rate' },
      { kind: 'mark', text: 'For 2025, the standard mileage rate… is 70 cents ($0.70) per mile.' },
      { kind: 'lines', widths: [95, 87, 93, 96, 48] },
      { kind: 'lines', widths: [89, 97, 90, 74] },
      { kind: 'heading', text: 'Choosing the standard mileage rate' },
      { kind: 'lines', widths: [96, 92, 85, 60] },
    ],
  },
]

// The scooter question on the Singtel policy, one run of the scored version: runs/trace-scooter.json.
export const trace = {
  passages: 73,
  read: 30, // how many the small model reads
  reworded: [
    { words: 'Motorcycle', inPolicy: true },
    { words: 'or scooter' },
    { words: 'exclusion', inPolicy: true },
    { words: 'rental vehicle accident' },
    { words: 'coverage limitation' },
  ],
  placeMerged: 14,
  placeSorted: 1,
}
