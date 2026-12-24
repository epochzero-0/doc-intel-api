// Everything the landing page's example says. [n] in `answer` is sources[n - 1].
// The answer is the first two sentences /demo/chat gave to this question, with its citation renumbered.
// Quotes from the policy stay under 15 words.
export const landingExample = {
  policy: 'Singtel Trip Protect',
  pdfUrl:
    'https://singtel.com/content/dam/singtel/personal/products-services/lifestyle-services/travelprotect/trip-protect-policy-wording.pdf',
  question: 'I rented a scooter in Bali and crashed. Does my travel insurance pay?',
  answer:
    'The policy excludes claims arising directly or indirectly from motorcycling. A crash while riding a rented scooter falls within that exclusion, so the policy does not cover a claim arising from it [1].',
  sources: [
    { section: 'General Exclusions', page: 5, text: 'This Policy does not cover any claims arising… 14. Motorcycling (on the next page)' },
  ],
}
