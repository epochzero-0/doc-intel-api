# Results

Written by `eval/report.py` from the logs in `runs/`. `python eval/report.py --verify` checks it.

- **Correct:** the answer states every point a right answer must, and none it mustn't. For a question the document doesn't answer, correct is saying so.
- **Grounded:** every claim is supported by the passage it cites. A plain refusal claims nothing, so it counts as grounded.
- **No-answer questions answered:** out of the questions the document doesn't answer only. 0 there doesn't mean no wrong answers: a wrong answer to a question the document does answer is on its own line under each table.
- **Both places found:** for questions whose answer is in two places, both are in the first five.
- **Recall@5:** the passages a right answer needs are in the first five found.
- **Right page:** a cited passage is on a page that holds the answer. A dash means that version keeps no pages.
- Correct, grounded and refusals are marked by a model, `gpt-6.2-sol`, against `eval/rubric.md`.
- With 40 questions, a gap of one or two is not a difference.

## Test questions

| Run | Correct | Correct, answerable | No-answer questions answered | Wrong refusals | Grounded | Recall@5 | Both places found | Right page |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| baseline-test | 15 of 40 | 5 of 30 | 0 of 10 | 25 of 30 | 40 of 40 | 15 of 30 | 0 of 7 | – |
| final-test | 32 of 40 | 22 of 30 | 0 of 10 | 5 of 30 | 34 of 40 | 25 of 30 | 3 of 7 | 29 of 30 |

**Answerable questions that got a wrong or incomplete answer, not a refusal:** baseline-test 0 of 30; final-test 3 of 30 (q034, q050, q066).

Correct by type of question:

| Run | exclusion | condition | table | two-place | refuse |
| --- | --- | --- | --- | --- | --- |
| baseline-test | 0 of 8 | 1 of 8 | 4 of 7 | 0 of 7 | 10 of 10 |
| final-test | 6 of 8 | 6 of 8 | 5 of 7 | 5 of 7 | 10 of 10 |

Correct by document:

| Run | singtel | directasia | sc | fwd | amex | etiqa | hsbc |
| --- | --- | --- | --- | --- | --- | --- | --- |
| baseline-test | 2 of 5 | 5 of 10 | 1 of 4 | 3 of 6 | 2 of 9 | 1 of 3 | 1 of 3 |
| final-test | 4 of 5 | 8 of 10 | 3 of 4 | 6 of 6 | 6 of 9 | 3 of 3 | 2 of 3 |

| Run | p50 ms | p95 ms | US$ per 1,000 questions | Models | Commit | Code hash |
| --- | --- | --- | --- | --- | --- | --- |
| baseline-test | 1,427 | 2,252 | 2.94 | `gpt-4o`, `text-embedding-3-small` | `a646ebe` | `27e64edca7f9` |
| final-test | 4,764 | 6,175 | 0.92 | `gpt-6-luna`, `text-embedding-3-small` | `b4ead4e` | `eb3d270498d9` |

| Run | Against | Correct: fixed | Correct: broken | Recall@5: fixed | Recall@5: broken |
| --- | --- | --- | --- | --- | --- |
| final-test | baseline-test | 18 (q002, q004, q012, q018, q022, q024, q026, q028, q030, q044, q046, q054, q056, q064, q068, q070, q072, q074) | 1 (q050) | 10 (q002, q012, q016, q044, q054, q056, q064, q068, q070, q074) | 0 |

Why each wrong answer was wrong, written by hand after reading it:

| Run | Question | Cause |
| --- | --- | --- |
| final-test | q008 | refused. The rule on a family member's death was found; the definition of immediate family, 18 pages later, wasn't |
| final-test | q016 | refused, though the benefit table it was given marks this benefit NA on the Essential plan |
| final-test | q034 | answers with the S$1,000 medical limit. The passage saying the policy covers only trips to Thailand, Malaysia and Indonesia wasn't found, so it never says Japan isn't covered. A confident wrong answer |
| final-test | q042 | refused. The passage with the alcohol exclusion wasn't found |
| final-test | q048 | refused. It states that 100% of the fare must be on the card, then doesn't conclude that a part payment fails |
| final-test | q050 | gives two limits: S$15,000 for each person, which is right, and S$1,500 as the one for cancellation, which is wrong |
| final-test | q062 | refused. It states the pre-existing condition exclusion and says last year's operation may fit it, but doesn't conclude |
| final-test | q066 | incomplete: says the travel agent must be in Singapore, not that it must be licensed and registered there |

## Dev questions, used for tuning

| Run | Correct | Correct, answerable | No-answer questions answered | Wrong refusals | Grounded | Recall@5 | Both places found | Right page |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| baseline-dev | 15 of 40 | 5 of 30 | 0 of 10 | 20 of 30 | 36 of 40 | 12 of 30 | 0 of 7 | – |
| sections-dev | 17 of 40 | 7 of 30 | 0 of 10 | 16 of 30 | 33 of 40 | 17 of 30 | 2 of 7 | 12 of 30 |
| answers-luna-dev | 25 of 40 | 15 of 30 | 0 of 10 | 14 of 30 | 33 of 40 | 17 of 30 | 2 of 7 | 25 of 30 |
| answers-terra-dev | 25 of 40 | 15 of 30 | 0 of 10 | 15 of 30 | 35 of 40 | 17 of 30 | 2 of 7 | 25 of 30 |
| answers-4o-dev | 24 of 40 | 15 of 30 | 1 of 10 | 8 of 30 | 23 of 40 | 17 of 30 | 2 of 7 | 25 of 30 |
| search-final-dev | 17 of 40 | 7 of 30 | 0 of 10 | 16 of 30 | 34 of 40 | 27 of 30 | 5 of 7 | 14 of 30 |
| combined-dev | 33 of 40 | 25 of 30 | 2 of 10 | 5 of 30 | 32 of 40 | 27 of 30 | 5 of 7 | 29 of 30 |
| final-dev | 31 of 40 | 21 of 30 | 0 of 10 | 5 of 30 | 29 of 40 | 23 of 30 | 4 of 7 | 28 of 30 |
| final-dev-2 | 34 of 40 | 24 of 30 | 0 of 10 | 5 of 30 | 30 of 40 | 25 of 30 | 5 of 7 | 28 of 30 |

**Answerable questions that got a wrong or incomplete answer, not a refusal:** baseline-dev 5 of 30 (q003, q043, q047, q053, q071); sections-dev 7 of 30 (q003, q013, q047, q053, q067, q071, q073); answers-luna-dev 1 of 30 (q023); answers-terra-dev 0 of 30; answers-4o-dev 7 of 30 (q003, q013, q023, q033, q041, q053, q067); search-final-dev 7 of 30 (q003, q027, q065, q067, q069, q071, q073); combined-dev 0 of 30; final-dev 4 of 30 (q017, q023, q033, q069); final-dev-2 1 of 30 (q027).

Correct by type of question:

| Run | exclusion | condition | table | two-place | refuse |
| --- | --- | --- | --- | --- | --- |
| baseline-dev | 0 of 8 | 1 of 8 | 4 of 7 | 0 of 7 | 10 of 10 |
| sections-dev | 0 of 8 | 1 of 8 | 6 of 7 | 0 of 7 | 10 of 10 |
| answers-luna-dev | 4 of 8 | 4 of 8 | 6 of 7 | 1 of 7 | 10 of 10 |
| answers-terra-dev | 4 of 8 | 4 of 8 | 4 of 7 | 3 of 7 | 10 of 10 |
| answers-4o-dev | 4 of 8 | 3 of 8 | 6 of 7 | 2 of 7 | 9 of 10 |
| search-final-dev | 1 of 8 | 1 of 8 | 5 of 7 | 0 of 7 | 10 of 10 |
| combined-dev | 7 of 8 | 7 of 8 | 7 of 7 | 4 of 7 | 8 of 10 |
| final-dev | 6 of 8 | 6 of 8 | 6 of 7 | 3 of 7 | 10 of 10 |
| final-dev-2 | 8 of 8 | 6 of 8 | 6 of 7 | 4 of 7 | 10 of 10 |

Correct by document:

| Run | singtel | etiqa | directasia | hsbc | fwd | amex | sc |
| --- | --- | --- | --- | --- | --- | --- | --- |
| baseline-dev | 2 of 4 | 3 of 10 | 2 of 7 | 3 of 8 | 3 of 8 | 2 of 2 | 0 of 1 |
| sections-dev | 2 of 4 | 3 of 10 | 3 of 7 | 3 of 8 | 4 of 8 | 2 of 2 | 0 of 1 |
| answers-luna-dev | 3 of 4 | 3 of 10 | 6 of 7 | 5 of 8 | 5 of 8 | 2 of 2 | 1 of 1 |
| answers-terra-dev | 3 of 4 | 4 of 10 | 5 of 7 | 4 of 8 | 6 of 8 | 2 of 2 | 1 of 1 |
| answers-4o-dev | 2 of 4 | 3 of 10 | 5 of 7 | 4 of 8 | 7 of 8 | 2 of 2 | 1 of 1 |
| search-final-dev | 2 of 4 | 4 of 10 | 3 of 7 | 3 of 8 | 3 of 8 | 2 of 2 | 0 of 1 |
| combined-dev | 3 of 4 | 8 of 10 | 6 of 7 | 7 of 8 | 6 of 8 | 2 of 2 | 1 of 1 |
| final-dev | 4 of 4 | 6 of 10 | 6 of 7 | 7 of 8 | 5 of 8 | 2 of 2 | 1 of 1 |
| final-dev-2 | 4 of 4 | 8 of 10 | 7 of 7 | 7 of 8 | 5 of 8 | 2 of 2 | 1 of 1 |

| Run | p50 ms | p95 ms | US$ per 1,000 questions | Models | Commit | Code hash |
| --- | --- | --- | --- | --- | --- | --- |
| baseline-dev | 1,438 | 2,024 | 3.01 | `gpt-4o`, `text-embedding-3-small` | `a646ebe` | `27e64edca7f9` |
| sections-dev | 1,508 | 2,455 | 2.82 | `gpt-4o`, `text-embedding-3-small` | `656c0c5` | `5f7d0b112d64` |
| answers-luna-dev | 2,844 | 4,078 | 0.27 | `gpt-6-luna`, `text-embedding-3-small` | `61cbf12` | `a61f9c760b08` |
| answers-terra-dev | 4,453 | 5,755 | 2.49 | `gpt-6.1-terra`, `text-embedding-3-small` | `1a2de7c` | `53225f1945ae` |
| answers-4o-dev | 2,455 | 3,673 | 5.36 | `gpt-4o`, `text-embedding-3-small` | `d4e059f` | `c49a42a6b76f` |
| search-final-dev | 5,098 | 6,088 | 4.25 | `gpt-4o`, `gpt-6-luna`, `text-embedding-3-small` | `3cdfeba` | `545134fa3779` |
| combined-dev | 6,382 | 8,000 | 0.93 | `gpt-6-luna`, `text-embedding-3-small` | `8fd8bcf` | `024f1ac1eb04` |
| final-dev | 5,064 | 6,509 | 0.88 | `gpt-6-luna`, `text-embedding-3-small` | `0bc3a30` | `576466ad01f3` |
| final-dev-2 | 5,400 | 8,744 | 0.79 | `gpt-6-luna`, `text-embedding-3-small` | `d5eded7` | `eb3d270498d9` |

| Run | Against | Correct: fixed | Correct: broken | Recall@5: fixed | Recall@5: broken |
| --- | --- | --- | --- | --- | --- |
| sections-dev | baseline-dev | 2 (q029, q069) | 0 | 5 (q007, q017, q027, q043, q061) | 0 |
| answers-luna-dev | baseline-dev | 10 (q003, q011, q017, q021, q029, q043, q045, q061, q067, q069) | 0 | 5 (q007, q017, q027, q043, q061) | 0 |
| answers-luna-dev | sections-dev | 8 (q003, q011, q017, q021, q043, q045, q061, q067) | 0 | 0 | 0 |
| answers-terra-dev | baseline-dev | 11 (q003, q007, q011, q017, q021, q027, q029, q043, q045, q055, q061) | 1 (q051) | 5 (q007, q017, q027, q043, q061) | 0 |
| answers-terra-dev | answers-luna-dev | 3 (q007, q027, q055) | 3 (q051, q067, q069) | 0 | 0 |
| answers-4o-dev | baseline-dev | 10 (q011, q017, q021, q027, q029, q043, q045, q055, q061, q069) | 1 (q057) | 5 (q007, q017, q027, q043, q061) | 0 |
| answers-4o-dev | answers-terra-dev | 2 (q051, q069) | 3 (q003, q007, q057) | 0 | 0 |
| search-final-dev | baseline-dev | 2 (q023, q029) | 0 | 15 (q001, q007, q013, q015, q017, q023, q027, q041, q043, q053, q055, q061, q063, q065, q071) | 0 |
| search-final-dev | answers-4o-dev | 2 (q023, q057) | 9 (q011, q017, q021, q027, q043, q045, q055, q061, q069) | 10 (q001, q013, q015, q023, q041, q053, q055, q063, q065, q071) | 0 |
| combined-dev | baseline-dev | 20 (q003, q011, q013, q015, q017, q021, q023, q027, q029, q041, q043, q045, q053, q055, q061, q063, q065, q067, q069, q071) | 2 (q039, q075) | 15 (q001, q007, q013, q015, q017, q023, q027, q041, q043, q053, q055, q061, q063, q065, q073) | 0 |
| combined-dev | search-final-dev | 18 (q003, q011, q013, q015, q017, q021, q027, q041, q043, q045, q053, q055, q061, q063, q065, q067, q069, q071) | 2 (q039, q075) | 1 (q073) | 1 (q071) |
| combined-dev | answers-luna-dev | 10 (q013, q015, q023, q027, q041, q053, q055, q063, q065, q071) | 2 (q039, q075) | 10 (q001, q013, q015, q023, q041, q053, q055, q063, q065, q073) | 0 |
| final-dev | baseline-dev | 16 (q001, q003, q011, q013, q015, q021, q029, q041, q043, q045, q053, q055, q061, q065, q067, q071) | 0 | 11 (q001, q007, q013, q015, q017, q027, q041, q053, q055, q061, q065) | 0 |
| final-dev | combined-dev | 3 (q001, q039, q075) | 5 (q017, q023, q027, q063, q069) | 0 | 4 (q023, q043, q063, q073) |
| final-dev-2 | baseline-dev | 19 (q001, q003, q011, q013, q015, q017, q021, q023, q029, q033, q041, q043, q045, q053, q055, q061, q063, q065, q067) | 0 | 13 (q001, q007, q015, q017, q023, q027, q041, q043, q053, q055, q061, q065, q073) | 0 |
| final-dev-2 | final-dev | 4 (q017, q023, q033, q063) | 1 (q071) | 3 (q023, q043, q073) | 1 (q013) |

## The tax guide

| Run | Correct | Correct, answerable | No-answer questions answered | Wrong refusals | Grounded | Recall@5 | Both places found | Right page |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| baseline-tax | 6 of 15 | 2 of 11 | 0 of 4 | 8 of 11 | 13 of 15 | 5 of 11 | 0 of 3 | – |
| final-tax | 12 of 15 | 8 of 11 | 0 of 4 | 2 of 11 | 11 of 15 | 8 of 11 | 2 of 3 | 10 of 11 |

**Answerable questions that got a wrong or incomplete answer, not a refusal:** baseline-tax 1 of 11 (t09); final-tax 1 of 11 (t05).

Correct by type of question:

| Run | exclusion | condition | table | two-place | refuse |
| --- | --- | --- | --- | --- | --- |
| baseline-tax | 0 of 3 | 1 of 3 | 0 of 2 | 1 of 3 | 4 of 4 |
| final-tax | 3 of 3 | 2 of 3 | 0 of 2 | 3 of 3 | 4 of 4 |

| Run | p50 ms | p95 ms | US$ per 1,000 questions | Models | Commit | Code hash |
| --- | --- | --- | --- | --- | --- | --- |
| baseline-tax | 1,500 | 1,777 | 3.05 | `gpt-4o`, `text-embedding-3-small` | `a646ebe` | `27e64edca7f9` |
| final-tax | 4,492 | 5,884 | 1.07 | `gpt-6-luna`, `text-embedding-3-small` | `1f48920` | `eb3d270498d9` |

| Run | Against | Correct: fixed | Correct: broken | Recall@5: fixed | Recall@5: broken |
| --- | --- | --- | --- | --- | --- |
| final-tax | baseline-tax | 6 (t01, t02, t03, t04, t09, t11) | 0 | 3 (t04, t09, t11) | 0 |

15 questions is a small set: 11 the guide answers and 4 it doesn't. Each version ran once, and nothing in the app was changed for this document or after seeing these scores.

Why each wrong answer was wrong, written by hand after reading it:

| Run | Question | Cause |
| --- | --- | --- |
| baseline-tax | t01 | refused, though the passage with the rule was among the five |
| baseline-tax | t02 | refused, though the passage with the rule was among the five |
| baseline-tax | t03 | refused, though the passage with the rule was among the five |
| baseline-tax | t04 | refused; the passage on receipts under $75 wasn't found |
| baseline-tax | t05 | refused, though the passage with the rule was among the five |
| baseline-tax | t07 | refused; the table of depreciation limits wasn't found |
| baseline-tax | t08 | refused; the table of lease thresholds wasn't found |
| baseline-tax | t09 | gives $25, but not that it is the limit for each person in a tax year; that passage wasn't found |
| baseline-tax | t11 | refused, though the ports-of-call rule was among the five; the passage with the $2,000 limit wasn't found |
| final-tax | t05 | says yes where the rule says no. The passage was found, 3rd of 7, and the model read it the wrong way round. The most serious of the three: a confident wrong answer |
| final-tax | t07 | refused. The parser read this table down its columns, so its years are separated from its amounts, and the search didn't find it |
| final-tax | t08 | says over the threshold, then that the 2023 threshold isn't shown. The table was found, but the parser had lost its 2023 label. The `refused` flag says answered |

## Ways to split the documents

Compared on the dev questions the documents answer, by recall@5 alone, with no answers written. The app uses 1,100 characters, with the document's title left off.

| Log | Passage | Recall@5 | Passages in those documents | Commit |
| --- | --- | --- | --- | --- |
| `reading-dev` | 400 characters | 11 of 30 | 1,699 | `656c0c5` |
| `reading-dev` | 800 characters | 14 of 30 | 1,142 | `656c0c5` |
| `reading-dev` | 1,100 characters | 17 of 30 | 1,034 | `656c0c5` |
| `reading-dev` | 1,600 characters | 16 of 30 | 962 | `656c0c5` |
| `reading-dev` | 1,100, title on every passage | 16 of 30 | 1,037 | `656c0c5` |

## Ways to search

Compared on the dev questions the documents answer, by where the right passages land, with no answers written. Each row is compared with the one named beside it. The model reading the passages isn't fully repeatable, so the same search can move by a question or two. The app does all four, and gives the answering model seven passages: the document's first two and the five best matches. `search-dev` ran one call after another. Its times leave out embedding the question, about 0.4 s, and its costs leave out OpenAI's charge for writing its prompt cache, at most a quarter more on what the small model reads. Every other log here includes both.

The scooter question ("I rented a scooter in Bali and crashed. Does my travel insurance pay?") isn't one of the 40. Its column is the place of the motorcycling rule for DirectAsia, Etiqa and Singtel.

`search-dev`, commit `c6351a0`:

| Search | Against | Recall@5 | Recall@6 | Recall@5: fixed | Recall@5: broken | Scooter rule | Search p50 ms | Search p95 ms | Search US$ per 1,000 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| vector only: nearest by vector, as before | – | 17 of 30 | 17 of 30 | – | – | not found, not found, not found | 62 | 67 | 0.00 |
| + fill: and an opening passage no longer uses up a match's place | vector only | 17 of 30 | 19 of 30 | 0 | 0 | not found, not found, not found | 93 | 102 | 0.00 |
| + keyword: and Postgres keyword search | + fill | 19 of 30 | 21 of 30 | 2 (q041, q065) | 0 | not found, not found, not found | 135 | 173 | 0.00 |
| + reword: and the question reworded three ways | + keyword | 19 of 30 | 19 of 30 | 2 (q013, q073) | 2 (q043, q065) | 6, 9, 10 | 2,334 | 3,440 | 0.05 |
| + rerank: and the best 30 put in order by a small model | + reword | 27 of 30 | 28 of 30 | 8 (q001, q015, q023, q033, q043, q053, q055, q065) | 0 | 6, 7, 3 | 3,536 | 5,039 | 0.45 |
| all four again: the same once more, to see how much a repeat moves | + rerank | 26 of 30 | 28 of 30 | 1 (q063) | 2 (q023, q033) | 5, 4, 3 | 3,544 | 5,151 | 0.45 |
| all but fill: without the freed places | + rerank | 27 of 30 | 27 of 30 | 1 (q063) | 1 (q033) | 5, 4, 3 | 3,542 | 4,971 | 0.50 |
| all but keyword: without keyword search | + rerank | 25 of 30 | 25 of 30 | 0 | 2 (q053, q055) | 5, 4, 3 | 3,448 | 4,518 | 0.48 |
| all but reword: without the rewording | + rerank | 25 of 30 | 27 of 30 | 0 | 2 (q015, q033) | not found, not found, not found | 1,310 | 1,759 | 0.47 |
| rerank reads 20: re-ranking the best 20 | + rerank | 26 of 30 | 26 of 30 | 1 (q063) | 2 (q033, q055) | 5, 3, 3 | 3,515 | 3,911 | 0.39 |
| rerank reads 40: re-ranking the best 40 | + rerank | 27 of 30 | 29 of 30 | 1 (q063) | 1 (q033) | 4, 3, 3 | 3,399 | 3,907 | 0.65 |

`wait-dev`, commit `30b6c54`:

| Search | Against | Recall@5 | Recall@6 | Recall@5: fixed | Recall@5: broken | Scooter rule | Search p50 ms | Search p95 ms | Search US$ per 1,000 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| at once: all four, with the question embedded and searched while it is reworded | – | 25 of 30 | 28 of 30 | – | – | 5, 3, 3 | 3,269 | 5,022 | 0.64 |
| at once, keyword only: the rewordings searched by keyword and not by vector | at once | 26 of 30 | 29 of 30 | 2 (q023, q063) | 1 (q013) | 6, 4, 3 | 2,597 | 3,134 | 0.66 |
| at once, reads 20: re-ranking the best 20 | at once | 25 of 30 | 26 of 30 | 1 (q033) | 1 (q055) | 6, 3, 3 | 3,133 | 3,666 | 0.47 |

`wait-final-dev`, commit `faf8d39`:

| Search | Against | Recall@5 | Recall@6 | Recall@5: fixed | Recall@5: broken | Scooter rule | Search p50 ms | Search p95 ms | Search US$ per 1,000 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| one keyword query: what the app does: the rewordings by keyword only, in one query with the question | – | 25 of 30 | 25 of 30 | – | – | 7, 6, not found | 2,651 | 4,527 | 0.62 |

## Checking the judge

These answers were chosen to test the judge, so they are not a random sample: every answer that wasn't the fixed refusal first, then fixed refusals to fill up. Agreement on them says nothing about how often the current version is right.

The author marked 20 answers by hand before the judge ran. Both of the judge's marks match on **18 of 20**. It needs 18, so it passes.

| Mark | Same |
| --- | --- |
| Correct | 20 of 20 |
| Grounded | 18 of 20 |

Answers where they differ: 2 (q053, q071).

2 versions of the rubric were tried on these answers. Each later one was written after reading where the one before differed, so its agreement is not a fresh test.

| Rubric | Both marks | Correct | Grounded | Differ on |
| --- | --- | --- | --- | --- |
| `a1f1dac0` | 16 of 20 | 19 of 20 | 17 of 20 | 4 (q053, q058, q071, q052) |
| `4e55ca5b` | 18 of 20 | 20 of 20 | 18 of 20 | 2 (q053, q071) |

### Ten more, from the final version

The author marked 10 answers from `final-dev`, two of each type of question. Both of the judge's marks match on **7 of 10**: correct on 8, grounded on 8. They differ on 3 (q079, q017, q005).

This isn't a blind check: the author had seen the run's totals and a suggested set of marks before marking. Neither the rubric nor the marks were changed after comparing.

## Known limit: the `refused` flag

The API's `refused` can be false on a reply whose text says the document doesn't settle the question, so the demo shows it as an answer. The tables above go by the judge, who reads the text.

| Run | No-answer questions answered, by the judge | The same, by the flag | Judge says refused, flag says answered |
| --- | --- | --- | --- |
| answers-luna-dev | 0 of 10 | 0 of 10 | 0 of 40 |
| answers-terra-dev | 0 of 10 | 0 of 10 | 0 of 40 |
| answers-4o-dev | 1 of 10 | 1 of 10 | 1 of 40 |
| combined-dev | 2 of 10 | 2 of 10 | 1 of 40 |
| final-dev | 0 of 10 | 1 of 10 | 6 of 40 |
| final-dev-2 | 0 of 10 | 2 of 10 | 7 of 40 |
| final-tax | 0 of 4 | 0 of 4 | 1 of 15 |
| final-test | 0 of 10 | 1 of 10 | 6 of 40 |

## Spent on OpenAI

| What | US$ |
| --- | --- |
| `answers-4o-dev.jsonl` | 0.2172 |
| `answers-luna-dev.jsonl` | 0.0137 |
| `answers-terra-dev.jsonl` | 0.1026 |
| `baseline-dev.jsonl` | 0.1233 |
| `baseline-tax.jsonl` | 0.0473 |
| `baseline-test.jsonl` | 0.1175 |
| `combined-dev.jsonl` | 0.0370 |
| `final-dev-2.jsonl` | 0.0315 |
| `final-dev.jsonl` | 0.0351 |
| `final-tax.jsonl` | 0.0175 |
| `final-test.jsonl` | 0.0367 |
| `judge-answers-4o-dev.4e55ca5b.jsonl` | 0.2286 |
| `judge-answers-luna-dev.4e55ca5b.jsonl` | 0.2762 |
| `judge-answers-terra-dev.4e55ca5b.jsonl` | 0.2537 |
| `judge-baseline-dev.4e55ca5b.jsonl` | 0.1541 |
| `judge-baseline-dev.a1f1dac0.jsonl` | 0.0617 |
| `judge-baseline-tax.4e55ca5b.jsonl` | 0.0591 |
| `judge-baseline-test.4e55ca5b.jsonl` | 0.1449 |
| `judge-baseline-test.a1f1dac0.jsonl` | 0.0326 |
| `judge-combined-dev.4e55ca5b.jsonl` | 0.3149 |
| `judge-final-dev-2.4e55ca5b.jsonl` | 0.2634 |
| `judge-final-dev.4e55ca5b.jsonl` | 0.2654 |
| `judge-final-tax.4e55ca5b.jsonl` | 0.0985 |
| `judge-final-test.4e55ca5b.jsonl` | 0.2742 |
| `judge-search-final-dev.4e55ca5b.jsonl` | 0.1653 |
| `judge-sections-dev.4e55ca5b.jsonl` | 0.1616 |
| `judge-trial-baseline.a1f1dac0.jsonl` | 0.0115 |
| `judge-trial-now.a1f1dac0.jsonl` | 0.0114 |
| `reading-dev.jsonl` | 0.0079 |
| `search-dev.jsonl` | 0.1142 |
| `search-final-dev.jsonl` | 0.1706 |
| `sections-dev.jsonl` | 0.1158 |
| `trial-baseline.jsonl` | 0.0087 |
| `trial-luna-again.jsonl` | 0.0050 |
| `trial-now.jsonl` | 0.0087 |
| `trial-prompt1.jsonl` | 0.0697 |
| `trial-prompt10-repeats.jsonl` | 0.0222 |
| `trial-prompt2.jsonl` | 0.0730 |
| `trial-prompt3-luna-low.jsonl` | 0.0165 |
| `trial-prompt3-luna-none.jsonl` | 0.0131 |
| `trial-prompt4-luna-none.jsonl` | 0.0131 |
| `trial-prompt5-luna-low.jsonl` | 0.0166 |
| `trial-prompt5-luna-none.jsonl` | 0.0131 |
| `trial-prompt5-terra-none.jsonl` | 0.0391 |
| `trial-prompt6.jsonl` | 0.0133 |
| `trial-prompt7-all.jsonl` | 0.0381 |
| `trial-prompt7.jsonl` | 0.0143 |
| `trial-rerank-retry-1.jsonl` | 0.0185 |
| `trial-rerank-retry-2.jsonl` | 0.0159 |
| `trial-rerank-retry-3.jsonl` | 0.0152 |
| `trial-scooter-5.jsonl` | 0.0064 |
| `trial-scooter-singtel.jsonl` | 0.0016 |
| `trial-search-1.jsonl` | 0.0696 |
| `trial-search-2.jsonl` | 0.0375 |
| `wait-dev.jsonl` | 0.0587 |
| `wait-final-dev.jsonl` | 0.0206 |
| Checks of the answer prompt on 24 Dec, the same question asked several times, not logged | about 0.14, estimate |
| **All runs and the estimates** | **4.7136** of 5.00 |
