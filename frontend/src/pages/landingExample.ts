// What the landing page's example box and results say. [n] in an answer is sources[n - 1].
// Each answer is what the scored version gave, with its citations renumbered. The policy one is the first two sentences.
// Quotes from a policy stay under 15 words.
const TAX_GUIDE = {
  document: 'US tax guide, 62 pages',
  pdfUrl: 'https://www.irs.gov/pub/irs-prior/p463--2025.pdf',
}

export const examples = [
  {
    id: 'policy',
    tab: 'Travel policy',
    document: 'Singtel Trip Protect, 10 pages',
    pdfUrl:
      'https://singtel.com/content/dam/singtel/personal/products-services/lifestyle-services/travelprotect/trip-protect-policy-wording.pdf',
    question: 'I rented a scooter in Bali and crashed. Does my travel insurance pay?',
    answer:
      'The policy excludes claims arising directly or indirectly from motorcycling. A crash while riding a rented scooter falls within that exclusion, so the policy does not cover a claim arising from it [1].',
    sources: [
      { section: 'General Exclusions', page: 5, text: 'This Policy does not cover any claims arising… 14. Motorcycling (on the next page)' },
    ],
  },
  {
    id: 'tax',
    tab: 'Tax guide',
    ...TAX_GUIDE,
    question: 'I take work calls the whole drive from home to my office. Does that make the drive deductible?',
    answer:
      'No. Driving between home and your main or regular workplace is a personal commuting expense, and you can’t deduct it even if you work during the trip [1]. Taking work calls during the drive does not change the trip from personal to business [1][2].',
    sources: [
      { section: 'Transportation', page: 19, text: 'You can’t deduct commuting expenses even if you work during the commuting trip.' },
      { section: 'Transportation', page: 19, text: 'These activities don’t change the trip from personal to business.' },
    ],
  },
  {
    id: 'none',
    tab: 'No answer',
    ...TAX_GUIDE,
    question: "What's the mileage rate for business driving in 2026?",
    answer:
      "I don't have enough information in your documents to settle this. The excerpt gives a standard mileage rate of 70 cents per mile for business use in 2025, but it does not state the rate for 2026 [1].",
    sources: [
      { section: 'Standard Mileage Rate', page: 20, text: 'For 2025, the standard mileage rate… is 70 cents ($0.70) per mile.' },
    ],
  },
]

// From RESULTS.md: baseline-test and final-test, baseline-tax and final-tax
export const results = [
  { document: 'Travel insurance policies', note: 'Questions kept aside while the app was being improved.', total: 40, before: 15, now: 32 },
  { document: 'A US tax guide', note: 'Nothing was changed to suit this document.', total: 15, before: 6, now: 12 },
]
