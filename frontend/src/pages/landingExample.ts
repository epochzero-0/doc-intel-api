// Everything the landing page's example says. [n] in `answer` is sources[n - 1].
// Quotes from the policy stay under 15 words.
export const landingExample = {
  policy: 'Singtel Trip Protect',
  pdfUrl:
    'https://singtel.com/content/dam/singtel/personal/products-services/lifestyle-services/travelprotect/trip-protect-policy-wording.pdf',
  question: 'I rented a scooter in Bali and crashed. Does my travel insurance pay?',
  answer:
    'No. Singtel Trip Protect excludes motorcycling, with no exceptions [1]. It is item 14 on a list of claims the policy does not cover [2].',
  sources: [
    { section: 'General Exclusions', page: 6, text: '14. Motorcycling' },
    { section: 'General Exclusions', page: 5, text: 'This Policy does not cover any claims arising…' },
  ],
}
