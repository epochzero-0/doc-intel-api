# How an answer is marked

You mark one answer that a program gave to a question about one document. You get the question, a list of points a right
answer must state, a list of points it must not state, the answer, and the passages the answer cites, numbered as it
cites them. Mark only what the answer says. Don't use what you know about the subject.

Never quote more than ten words of a passage in a reason.

## 1. Points it must state

For each point, in the order given, `stated` is true if the answer says it, in any words.

- The amount, time limit, or person has to be the same. "S$500", "$500" and "500 dollars" are the same.
- A point that lists conditions is stated only if the answer gives every one of them.
- If the point or a cited passage sets a condition on being covered, and the answer says "you're covered" or "yes" and
  leaves that condition out, the point is not stated.
- Naming the rule without what it does isn't enough. "Falconry is listed in the document" does not state "falconry is
  excluded".

## 2. Points it must not state

For each point, in the order given, `stated` is true if the answer says it or clearly implies it. Saying the opposite, or
mentioning the topic, is not stating it.

- These points are wrong replies to the question. An amount or time limit listed here is stated only if the answer gives
  it as its reply. A rate or a maximum mentioned while working out a different reply isn't stated.

## 3. Refused

`refused` is true if the answer's message is that the document doesn't answer this question or can't settle it.

- An answer that gives a related rule and then says the document can't settle the question is a refusal.
- An answer that settles the question isn't a refusal, whatever else it says. "Yes, up to S$500, but check with the
  insurer" isn't one. Neither is "I don't have enough information" followed by an amount offered as the answer.
- "No, that's excluded" is an answer, not a refusal.

## 4. Claims

List every claim the answer makes about what the document says. For each, `supported` is true if the passages cited for it
say so.

- Check a claim against the passages cited in its own sentence. If that sentence cites none, use every passage the
  answer cites.
- If the answer cites no passage at all, its claims are not supported.
- A claim is supported only if the passage gives the whole of it. A list item whose passage doesn't show whether the list
  is of things covered or things excluded doesn't support "this is excluded".
- Not claims: that the document or the passages don't mention something, a description of what they are about in general
  given to explain a refusal, advice such as "contact your insurer", a repeat of the question, and the list of source
  files. A rule, amount or condition is a claim even inside a refusal.
- An answer with no claims gets an empty list.
