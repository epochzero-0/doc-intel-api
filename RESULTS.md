# Results

Written by `eval/report.py` from the logs in `runs/`. `python eval/report.py --verify` checks it.

- **Correct:** the answer states every point a right answer must, and none it mustn't. For a question the document doesn't answer, correct is saying so.
- **Grounded:** every claim is supported by the passage it cites. A plain refusal claims nothing, so it counts as grounded.
- **Recall@5:** the passages a right answer needs are in the first five found.
- **Right page:** a cited passage is on a page that holds the answer. A dash means that version keeps no pages.
- Correct, grounded and refusals are marked by a model, `gpt-6.2-sol`, against `eval/rubric.md`.
- With 40 questions, a gap of one or two is not a difference.

## Test questions

| Run | Correct | Grounded | Wrong answers given | Wrong refusals | Recall@5 | Right page |
| --- | --- | --- | --- | --- | --- | --- |
| baseline-test | 15 of 40 | 40 of 40 | 0 of 10 | 25 of 30 | 15 of 30 | – |

Correct by type of question:

| Run | exclusion | condition | table | two-place | refuse |
| --- | --- | --- | --- | --- | --- |
| baseline-test | 0 of 8 | 1 of 8 | 4 of 7 | 0 of 7 | 10 of 10 |

| Run | p50 ms | p95 ms | US$ per 1,000 questions | Models | Commit | Code hash |
| --- | --- | --- | --- | --- | --- | --- |
| baseline-test | 1,427 | 2,252 | 2.94 | `gpt-4o`, `text-embedding-3-small` | `a646ebe` | `27e64edca7f9` |

## Dev questions, used for tuning

| Run | Correct | Grounded | Wrong answers given | Wrong refusals | Recall@5 | Right page |
| --- | --- | --- | --- | --- | --- | --- |
| baseline-dev | 15 of 40 | 36 of 40 | 0 of 10 | 20 of 30 | 12 of 30 | – |
| sections-dev | 17 of 40 | 33 of 40 | 0 of 10 | 16 of 30 | 17 of 30 | 12 of 30 |
| answers-luna-dev | 25 of 40 | 33 of 40 | 0 of 10 | 14 of 30 | 17 of 30 | 25 of 30 |
| answers-terra-dev | 25 of 40 | 35 of 40 | 0 of 10 | 15 of 30 | 17 of 30 | 25 of 30 |
| answers-4o-dev | 24 of 40 | 23 of 40 | 1 of 10 | 8 of 30 | 17 of 30 | 25 of 30 |

Correct by type of question:

| Run | exclusion | condition | table | two-place | refuse |
| --- | --- | --- | --- | --- | --- |
| baseline-dev | 0 of 8 | 1 of 8 | 4 of 7 | 0 of 7 | 10 of 10 |
| sections-dev | 0 of 8 | 1 of 8 | 6 of 7 | 0 of 7 | 10 of 10 |
| answers-luna-dev | 4 of 8 | 4 of 8 | 6 of 7 | 1 of 7 | 10 of 10 |
| answers-terra-dev | 4 of 8 | 4 of 8 | 4 of 7 | 3 of 7 | 10 of 10 |
| answers-4o-dev | 4 of 8 | 3 of 8 | 6 of 7 | 2 of 7 | 9 of 10 |

| Run | p50 ms | p95 ms | US$ per 1,000 questions | Models | Commit | Code hash |
| --- | --- | --- | --- | --- | --- | --- |
| baseline-dev | 1,438 | 2,024 | 3.01 | `gpt-4o`, `text-embedding-3-small` | `a646ebe` | `27e64edca7f9` |
| sections-dev | 1,508 | 2,455 | 2.82 | `gpt-4o`, `text-embedding-3-small` | `656c0c5` | `5f7d0b112d64` |
| answers-luna-dev | 2,844 | 4,078 | 0.27 | `gpt-6-luna`, `text-embedding-3-small` | `61cbf12` | `a61f9c760b08` |
| answers-terra-dev | 4,453 | 5,755 | 2.49 | `gpt-6.1-terra`, `text-embedding-3-small` | `1a2de7c` | `53225f1945ae` |
| answers-4o-dev | 2,455 | 3,673 | 5.36 | `gpt-4o`, `text-embedding-3-small` | `d4e059f` | `c49a42a6b76f` |

| Run | Against | Correct: fixed | Correct: broken | Recall@5: fixed | Recall@5: broken |
| --- | --- | --- | --- | --- | --- |
| sections-dev | baseline-dev | 2 (q029, q069) | 0 | 5 (q007, q017, q027, q043, q061) | 0 |
| answers-luna-dev | baseline-dev | 10 (q003, q011, q017, q021, q029, q043, q045, q061, q067, q069) | 0 | 5 (q007, q017, q027, q043, q061) | 0 |
| answers-luna-dev | sections-dev | 8 (q003, q011, q017, q021, q043, q045, q061, q067) | 0 | 0 | 0 |
| answers-terra-dev | baseline-dev | 11 (q003, q007, q011, q017, q021, q027, q029, q043, q045, q055, q061) | 1 (q051) | 5 (q007, q017, q027, q043, q061) | 0 |
| answers-terra-dev | answers-luna-dev | 3 (q007, q027, q055) | 3 (q051, q067, q069) | 0 | 0 |
| answers-4o-dev | baseline-dev | 10 (q011, q017, q021, q027, q029, q043, q045, q055, q061, q069) | 1 (q057) | 5 (q007, q017, q027, q043, q061) | 0 |
| answers-4o-dev | answers-terra-dev | 2 (q051, q069) | 3 (q003, q007, q057) | 0 | 0 |

## Ways to split the documents

Compared on the dev questions the documents answer, by recall@5 alone, with no answers written. The app uses 1,100 characters, with the document's title left off.

| Log | Passage | Recall@5 | Passages in those documents | Commit |
| --- | --- | --- | --- | --- |
| `reading-dev` | 400 characters | 11 of 30 | 1,699 | `656c0c5` |
| `reading-dev` | 800 characters | 14 of 30 | 1,142 | `656c0c5` |
| `reading-dev` | 1,100 characters | 17 of 30 | 1,034 | `656c0c5` |
| `reading-dev` | 1,600 characters | 16 of 30 | 962 | `656c0c5` |
| `reading-dev` | 1,100, title on every passage | 16 of 30 | 1,037 | `656c0c5` |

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

## Spent on OpenAI

| What | US$ |
| --- | --- |
| `answers-4o-dev.jsonl` | 0.2172 |
| `answers-luna-dev.jsonl` | 0.0137 |
| `answers-terra-dev.jsonl` | 0.1026 |
| `baseline-dev.jsonl` | 0.1233 |
| `baseline-test.jsonl` | 0.1175 |
| `judge-answers-4o-dev.4e55ca5b.jsonl` | 0.2286 |
| `judge-answers-luna-dev.4e55ca5b.jsonl` | 0.2762 |
| `judge-answers-terra-dev.4e55ca5b.jsonl` | 0.2537 |
| `judge-baseline-dev.4e55ca5b.jsonl` | 0.1541 |
| `judge-baseline-dev.a1f1dac0.jsonl` | 0.0617 |
| `judge-baseline-test.4e55ca5b.jsonl` | 0.1449 |
| `judge-baseline-test.a1f1dac0.jsonl` | 0.0326 |
| `judge-sections-dev.4e55ca5b.jsonl` | 0.1616 |
| `judge-trial-baseline.a1f1dac0.jsonl` | 0.0115 |
| `judge-trial-now.a1f1dac0.jsonl` | 0.0114 |
| `reading-dev.jsonl` | 0.0079 |
| `sections-dev.jsonl` | 0.1158 |
| `trial-baseline.jsonl` | 0.0087 |
| `trial-luna-again.jsonl` | 0.0050 |
| `trial-now.jsonl` | 0.0087 |
| `trial-prompt1.jsonl` | 0.0697 |
| `trial-prompt2.jsonl` | 0.0730 |
| `trial-prompt3-luna-low.jsonl` | 0.0165 |
| `trial-prompt3-luna-none.jsonl` | 0.0131 |
| `trial-prompt4-luna-none.jsonl` | 0.0131 |
| `trial-prompt5-luna-low.jsonl` | 0.0166 |
| `trial-prompt5-luna-none.jsonl` | 0.0131 |
| `trial-prompt5-terra-none.jsonl` | 0.0391 |
| **All runs** | **2.3108** of 5.00 |
