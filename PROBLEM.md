# The problem

You're in Bali with a hospital bill, or back home with one, and a travel insurance policy that runs 10 to 46 pages. You
want to know whether it pays. The rule you need is in a list on one page, and the sentence saying what the list means is
often on another.

## One question, three policies

"I rented a scooter in Bali and crashed. Does my travel insurance pay?"

| Policy | What it says | Where |
|---|---|---|
| Singtel Trip Protect | Motorcycling is excluded, with no exceptions | Item 14 on p. 6. The list starts on p. 5 with "This Policy does not cover any claims arising…" |
| DirectAsia Travel | Excluded unless your motorcycle licence is recognised by the country you're riding in, you wear a helmet at all times and you follow the road laws | General Exclusions, p. 26 |
| Etiqa Travel Infinite | The same three conditions. Riding anywhere but a public highway is excluded even if you meet them | (o)(v) and (o)(ii) on p. 40. The definition that adds the public highway rule is on pp. 6–7 |

The policies are the insurers' own PDFs, linked in [`data/corpus.csv`](data/corpus.csv).

## How many people it affects

- **Singapore:** disputes against general insurers at FIDReC, the financial dispute centre, rose from 241 to 297 in
  FY2024/25, "driven by travel insurance claims"
  ([FIDReC](https://www.fidrec.com.sg/knowledgebase/article/KA-01328/en-us)). That counts all general insurance. FIDReC
  gives no separate travel figure on that page.
- **UK, 2023/24:** the Financial Ombudsman Service received 4,466 travel insurance complaints, up 19% in a year, against
  2,510 in 2019/20. Most were about declined claims
  ([FOS, July 2024](https://www.financial-ombudsman.org.uk/news/travel-insurance-complaints-highest-levels-since-pandemic)).
- **UK, 1 April to 31 December 2025:** 3,200 more
  ([FOS, May 2026](https://www.financial-ombudsman.org.uk/news/financial-ombudsman-service-urges-holidaymakers-check-travel-insurance-cover)).

## What exists

- [Polidex](https://www.hack.gov.sg/2025/polidex/), a prototype from a 2025 Singapore government hackathon, compares
  critical illness policies and has a chatbot for asking about them. It doesn't mention travel insurance.
- [Syd](https://www.holidayextras.com/travel-insurance/syd.html), from Holiday Extras in the UK, answers questions about
  "your policy documents" ([their description](https://www.holidayextras.com/hassle-away.html)). Neither page says whose
  policies it reads or whether an answer shows the page it came from.

## What Doc-Intel does about it

It answers from the document, shows the page, and says so when the document doesn't answer. It works on any PDF, and
travel policies are the test because anyone can check an answer against the page. It says what a policy says. Whether a
claim is paid is the insurer's decision.

## What success means

Written before any version was scored. The test is 40 questions the system is never tuned on: 30 the policies answer and
10 they don't.

1. The final version gets more of the 40 right than the version live today.
2. At most 1 of the 10 unanswerable questions gets an answer.
3. It costs under US$5 per 1,000 questions, counted from logged tokens.

`RESULTS.md` will report all three, met or missed.
