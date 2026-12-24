// What a link to /demo can carry in its router state: the demo asks it as it opens.
export type DemoAsk = { policy: string; question: string }

// Questions to try on /demo, by policy id. All come from eval/questions.jsonl, and the tax guide's from eval/other.jsonl.
// The last one for most is something the document doesn't answer.
export const demoExamples: Record<string, string[]> = {
  p463: [
    "I'm a freelancer and I joined a golf club mostly to meet clients. Can I write off the membership fee?",
    'I sent one client a $60 gift box and paid $12 to mail it. How much of the gift can I deduct, and does the postage eat into the limit?',
    "What's the mileage rate for business driving in 2026?",
  ],
  singtel: [
    'I rented a scooter in Bali and crashed. Am I covered for the hospital bill?',
    'My Singapore car broke down on the highway near Melaka and I paid for a tow truck. Can I just claim that here?',
    'Out of everyone who claims on this, how many actually get paid?',
  ],
  directasia: [
    'We rented a campervan to drive around New Zealand and I dented the side. Do they pay the excess the rental company wants?',
    "My mum is 75 and we bought her the Voyager 500. What's the maximum for hospital bills while she's overseas?",
    'How much would it cost me to insure a five-day trip to Bangkok?',
  ],
  etiqa: [
    'Left my backpack on the chair at a cafe in Barcelona while I went up to order, and it was gone when I came back. Can I claim?',
    "We're on the Suite plan. My wife's necklace was snatched in Paris. What's the limit for jewellery?",
    'Will the police in Thailand accept my Singapore motorbike licence?',
  ],
  fwd: [
    'Climbing Mount Kinabalu next month, the top is about 4,095 m. Am I covered if I get hurt near the summit?',
    "The private car we'd booked from Hanoi to Ha Long never showed and we got there 7 hours late. Can I claim travel delay?",
    'Does it pay anything if I get kidnapped on my trip?',
  ],
  amex: [
    "I'm on the Standard plan. My checked bag got to me 13 hours after I landed in Sydney. How much do I get?",
    "I've been taking blood pressure pills for years. If my blood pressure lands me in hospital in Tokyo, will they pay?",
    'Airline sold too many tickets and kicked me off my flight in Bangkok. They put me on another one 3 hours later. Do I get anything?',
  ],
  hsbc: [
    'Cheapest flight to Europe has a stopover in Moscow. If my bags are late or I get hurt during that stop, am I covered?',
    "I'm doing a fun dive in Tioman. What do I need for the insurance to still count if something goes wrong?",
    'I filed a claim for my late luggage three weeks ago. What stage is it at now?',
  ],
  sc: [
    "If I break my leg snowboarding in Niseko, will the card's insurance pay to fly me home?",
    'I have the Prudential Visa. My husband is flying with me but bought his own ticket with his DBS card. Is he covered as well?',
    'Got badly hurt in Bali and my family booked an air ambulance themselves. Can we send in the bill for it?',
  ],
}
