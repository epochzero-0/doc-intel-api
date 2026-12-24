// Three questions about the US tax guide and what the scored version answered: runs/final-tax, cut to whole sentences.
// The guide is a US government work, so its pages can be shown. They're in public/tax-guide.
export type Example = {
  id: string
  page: number
  question: string
  answer: string
  marks: [left: number, top: number, width: number, height: number][] // the sentence it used, in % of the page
  found: string
  foundText: string
  answerTitle: string
}

export const TAX_GUIDE = { pages: 62, url: 'https://www.irs.gov/pub/irs-prior/p463--2025.pdf' }

export const examples: Example[] = [
  {
    id: 'commute',
    page: 19,
    question: 'I take work calls the whole drive from home to my office. Does that make the drive deductible?',
    answer:
      'No. Driving between home and your main or regular workplace is a personal commuting expense, and you can’t deduct it even if you work during the trip.',
    marks: [
      [32.08, 82.76, 16.61, 1.49],
      [6.7, 84.21, 42.4, 1.49],
      [6.7, 85.66, 2.99, 1.49],
    ],
    found: 'Page 19 has the rule.',
    foundText: 'It looked through all 62 pages for you. This is the one that settles it.',
    answerTitle: 'It answers in plain words.',
  },
  {
    id: 'concert',
    page: 16,
    question: 'Took a client to a concert, $200 for two tickets. How much of that can I deduct?',
    answer:
      'You can’t deduct any of the $200 concert-ticket expense; entertainment events generally aren’t deductible.',
    marks: [
      [18.25, 20.64, 30.84, 1.49],
      [6.7, 22.09, 38.98, 1.49],
    ],
    found: 'Page 16 has the same case.',
    foundText: 'It looked through all 62 pages for you. This one works through two concert tickets.',
    answerTitle: 'It answers in plain words.',
  },
  {
    id: 'mileage',
    page: 20,
    question: "What's the mileage rate for business driving in 2026?",
    answer:
      "I don't have enough information in your documents to settle this. The excerpt gives a standard mileage rate of 70 cents per mile for business use in 2025, but it does not state the rate for 2026.",
    marks: [
      [6.7, 79.03, 41.99, 1.49],
      [6.7, 80.49, 41.05, 1.49],
    ],
    found: 'Page 20 comes closest.',
    foundText: 'It looked through all 62 pages for you. This one gives the rate, but for 2025.',
    answerTitle: "So it tells you it can't say.",
  },
]
