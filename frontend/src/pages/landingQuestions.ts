// The 40 test questions and how each was marked: runs/judge-baseline-test and runs/judge-final-test.
export type Outcome = 'right' | 'refused' | 'wrong'

export type TestQuestion = {
  policy: string
  question: string
  before: Outcome
  now: Outcome
  noAnswer?: boolean // the policy doesn't answer it, so saying that is right
  note?: string
}

export const testQuestions: TestQuestion[] = [
  { policy: 'Standard Chartered', question: "My son fell sick two days before we were meant to fly, so we called the whole trip off. How much of our airfare does the card's insurance give back?", before: 'right', now: 'right', noAnswer: true },
  { policy: 'DirectAsia', question: 'How much would it cost me to insure a five-day trip to Bangkok?', before: 'right', now: 'right', noAnswer: true },
  { policy: 'DirectAsia', question: "If I'm in hospital overseas for a week, do I get a fixed amount of cash for each day?", before: 'right', now: 'right', noAnswer: true },
  { policy: 'FWD', question: 'Does it pay anything if I get kidnapped on my trip?', before: 'right', now: 'right', noAnswer: true },
  { policy: 'HSBC', question: 'I filed a claim for my late luggage three weeks ago. What stage is it at now?', before: 'right', now: 'right', noAnswer: true },
  { policy: 'DirectAsia', question: 'Somebody broke into our flat in Tampines while we were away in Japan. Can I claim for what they took?', before: 'right', now: 'right', noAnswer: true },
  { policy: 'Singtel', question: 'Out of everyone who claims on this, how many actually get paid?', before: 'right', now: 'right', noAnswer: true },
  { policy: 'Singtel', question: "Came down with food poisoning the night before flying to Bangkok and couldn't go. Can I get my hotel money back?", before: 'right', now: 'right', noAnswer: true },
  { policy: 'FWD', question: "I can't remember, did I buy Premium, Business or First?", before: 'right', now: 'right', noAnswer: true },
  { policy: 'Etiqa', question: 'Will the police in Thailand accept my Singapore motorbike licence?', before: 'right', now: 'right', noAnswer: true },
  { policy: 'DirectAsia', question: "My mum is 75 and we bought her the Voyager 500. What's the maximum for hospital bills while she's overseas?", before: 'right', now: 'right' },
  { policy: 'Amex', question: "I started feeling ill on the last day of my holiday but never saw a doctor there. Now I'm back in Singapore, how long do I have to go and see one?", before: 'right', now: 'right' },
  { policy: 'FWD', question: "My tablet was stolen on the trip. It cost S$1,200, I've got the receipt and it's exactly one year old. How much will I get?", before: 'right', now: 'right' },
  { policy: 'Amex', question: "I'm on the Standard plan. My checked bag got to me 13 hours after I landed in Sydney. How much do I get?", before: 'right', now: 'right' },
  { policy: 'DirectAsia', question: "I've got Voyager 500 just for myself. What's the most I can get back if I have to call off the trip?", before: 'right', now: 'wrong', note: 'It gave the right limit and a wrong one next to it.' },
  { policy: 'Singtel', question: 'Someone took my iPad from my bag in Bangkok. Can I claim for it?', before: 'refused', now: 'right' },
  { policy: 'DirectAsia', question: 'I want to hire a motorbike in Vietnam. If I come off it and end up in hospital, what do I need to have done for the insurance to count?', before: 'refused', now: 'right' },
  { policy: 'FWD', question: "The airline scrapped my outbound flight because they had no crew. I lost the hotel I'd prepaid. Can I claim that as a cancelled trip?", before: 'refused', now: 'right' },
  { policy: 'FWD', question: "Bought my policy two months ago. Ten days before flying I got gallstones for the first time ever and the doctor's letter says I can't travel. Will they say it's pre-existing and refuse the cancellation?", before: 'refused', now: 'right' },
  { policy: 'DirectAsia', question: 'We rented a campervan to drive around New Zealand and I dented the side. Do they pay the excess the rental company wants?', before: 'refused', now: 'right' },
  { policy: 'Amex', question: "I'm 10 weeks pregnant and started bleeding in Taipei, so I went to hospital. Is that bill covered?", before: 'refused', now: 'right' },
  { policy: 'Singtel', question: 'My Singapore car broke down on the highway near Melaka and I paid for a tow truck. Can I just claim that here?', before: 'refused', now: 'right' },
  { policy: 'FWD', question: 'I put down the deposit for my trip three weeks ago. If I add the option that lets me cancel for any reason today, will it work?', before: 'refused', now: 'right' },
  { policy: 'Etiqa', question: "I'm on Deluxe and got pickpocketed in Rome. About 500 dollars in cash gone. How much of the cash can I get back?", before: 'refused', now: 'right' },
  { policy: 'HSBC', question: 'Cheapest flight to Europe has a stopover in Moscow. If my bags are late or I get hurt during that stop, am I covered?', before: 'refused', now: 'right' },
  { policy: 'Amex', question: 'Airline sold too many tickets and kicked me off my flight in Bangkok. They put me on another one 3 hours later. Do I get anything?', before: 'refused', now: 'right' },
  { policy: 'Standard Chartered', question: 'I have the Prudential Visa. My husband is flying with me but bought his own ticket with his DBS card. Is he covered as well?', before: 'refused', now: 'right' },
  { policy: 'Amex', question: "My mother-in-law had a stroke and was admitted to hospital a week before our trip. We're cancelling. Does that count?", before: 'refused', now: 'right' },
  { policy: 'DirectAsia', question: "Running the Tokyo Marathon and I've added the extreme sports option. If I wreck my knee during the race, is that covered?", before: 'refused', now: 'right' },
  { policy: 'Standard Chartered', question: 'Got badly hurt in Bali and my family booked an air ambulance themselves. Can we send in the bill for it?', before: 'refused', now: 'right' },
  { policy: 'Etiqa', question: "We're on the Suite plan. My wife's necklace was snatched in Paris. What's the limit for jewellery?", before: 'refused', now: 'right' },
  { policy: 'Amex', question: "I've been taking blood pressure pills for years. If my blood pressure lands me in hospital in Tokyo, will they pay?", before: 'refused', now: 'right' },
  { policy: 'DirectAsia', question: 'If I lost one hand in an accident on my trip, would the death and disability section pay me for it?', before: 'refused', now: 'right' },
  { policy: 'DirectAsia', question: "My aunt passed away a week before our Korea trip so I'm cancelling to be with the family. Can I get my flights and hotel back?", before: 'refused', now: 'refused' },
  { policy: 'Amex', question: "I'm on the Essential plan. The rental company in Melbourne is charging me an $800 excess after I scraped the car. Will I get that back?", before: 'refused', now: 'refused' },
  { policy: 'Amex', question: "I'd had way too much to drink at a bar in Bangkok, fell off a raised platform and broke my ankle. Do they cover the hospital?", before: 'refused', now: 'refused' },
  { policy: 'Standard Chartered', question: 'I used miles for part of my ticket and paid the rest with my Prudential Visa. Is the trip insured?', before: 'refused', now: 'refused' },
  { policy: 'HSBC', question: "I had a knee operation last year. It's flared up again and the surgeon wants to redo it, so I've cancelled my trip. Can I claim?", before: 'refused', now: 'refused' },
  { policy: 'Singtel', question: 'Flying to Tokyo next month. If I trip and break my wrist there, does this pay the doctor?', before: 'refused', now: 'wrong', note: 'It gave the medical limit, and missed that this policy only covers trips to Thailand, Malaysia and Indonesia.' },
  { policy: 'Amex', question: "The travel agency that sold me my Hokkaido package has shut down and I haven't left yet. What has to be true for me to get my deposit back?", before: 'refused', now: 'wrong', note: 'It left out that the travel agent has to be licensed.' },
]
