# How it works inside

One API, one Postgres database, and OpenAI. There is no separate vector store, queue or search server: Postgres holds the
passages, their vectors, the keyword search and the log.

```mermaid
flowchart LR
    subgraph upload [When a file is uploaded]
        direction LR
        F[PDF, Word or text] --> R[Read: page, headings,<br/>lists, tables] --> P[Passages of about<br/>1,100 characters] --> E[Vectors] --> DB[(Postgres)]
    end
    subgraph ask [When a question is asked]
        direction LR
        Q[Question] --> W[Reworded up to 3 ways]
        Q --> V[Search by meaning]
        Q --> K[Search by keyword]
        W --> K
        V --> M[Merge, keep 30]
        K --> M
        M --> S[Small model ranks them,<br/>5 kept]
        S --> A[Answer with citations,<br/>or what's missing]
    end
    DB --- V
    DB --- K
```

## Reading a file

`app/processing/parser.py`, `layout.py`, `tables.py`, `embedder.py`

- **A PDF is read line by line**, put in reading order across columns, and stripped of repeated headers and footers.
- **Every block keeps what gives it meaning:** its page, the headings above it, and the sentence that introduced its list. In a
  table, each row is written out with its column names.
- **Blocks become passages** of about 1,100 characters. That size found the most of four tried, 400 to 1,600 (`RESULTS.md`, "Ways
  to split the documents").
- **Passages become vectors** with `text-embedding-3-small`, 64 to a call.

The upload returns at once with the status `processing`. The reading happens afterwards, one file at a time in each server
process, and the status becomes `completed` or `failed`.

## Finding the passages

`app/processing/search.py`, `fulltext.py`, `small_model.py`

1. While the question is being turned into a vector, `gpt-6-luna` rewrites it up to three ways in the words of a formal document.
2. Postgres finds the nearest passages by vector, for the question itself. It also ranks them by keyword (BM25), for the question
   and each rewording.
3. The lists are merged by rank, so a passage near the top of any list does well.
4. `gpt-6-luna` reads the best 30 and puts them in order. The first five are kept.
5. If the question is about one document, that document's first two passages go in as well, because they usually say what it is.

Rewording and ranking each get 5 seconds. If one fails or runs out, the search goes on without it.

A user's search only ever reaches documents that user owns. The demo's reaches only the demo account's.

## Writing the answer

`app/processing/search.py`, `app/chat.py`

`gpt-6-luna` fills in a fixed form, in this order:

1. **The rules that come closest**, up to four. For each: the document's own word, whether its ordinary meaning includes what the
   person describes, and whether the rule excludes, excludes unless, requires or allows.
2. **The outcome:** ruled out, depends on conditions, answered, not mentioned, or not shown.
3. **The answer**, sentence by sentence, with the passages behind each.

The code adds the citations and writes the opening line of every refusal. The model never writes that line, which is how the API
can tell a refusal from an answer. The `refused` flag can still be wrong: on the test, 6 of 40 answers said in their text that the
document doesn't settle the question, and weren't flagged (`RESULTS.md`, "Known limit").

All OpenAI calls for one question share 40 seconds. After that the person is asked to try again.

## Asking from an AI assistant

`app/mcp_server.py`

The API is also an MCP server, at `/mcp`. It has two tools: one lists the demo's documents, and the other runs the same search and
returns the passages with their pages and links. The assistant writes the answer. It can't reach files uploaded by signed-in users.
Everyone together gets 30 searches a day, paid from the demo's budget. How to connect: [`mcp.md`](mcp.md).

## What is stored

| Table | Holds |
|---|---|
| `users` | Email and password hash |
| `documents` | The file's name, where it is kept, and its status |
| `chunks` | Each passage: text, vector, page and heading |
| `requests` | A row for each question and upload: time taken by each step, tokens, cost. It enforces the daily limits. A question's text is kept only for the demo |

Files are in S3 on the live site and in a local folder everywhere else. The answer to a question isn't stored.

Columns added since the first version can be empty, so a document read by the old code still works. It has no page numbers until it
is uploaded again.

## Where it runs

| Part | Where |
|---|---|
| The site | Vercel |
| The API and Postgres | Docker on one small AWS server (`t4g.micro`, 1 GB of memory), reached only through CloudFront. The API may use 700 MB of it, plus 300 MB on disk |
| Uploaded files and nightly backups | S3 |
| Secrets | AWS Parameter Store, read when the app starts |

A push to `main` runs the tests and the scoring check below, builds an image named after the commit, and replaces the running
one. Going live took 6 minutes from the merge on 24 December 2026. The last five images are kept, so an older one can be
started again.

AWS costs about US$13 a month, an estimate from its Sydney price list of 1 November 2026. The demo stops at US$0.25 of OpenAI a
day, and signed-in accounts together at another US$0.25. The scripts that create all of this, and delete it, are in
[`infra/`](../infra).

## Keeping it honest

- **Scoring:** `eval/run.py` asks the questions, `eval/judge.py` marks the answers with a second model, and `eval/report.py` writes
  `RESULTS.md` from the logs.
- **Before a deploy:** `eval/gate.py` fails if the code that reads, searches and answers has changed since it was scored, or if
  the score is too low.
- **On the live demo:** after 1 in 5 answers, a second model checks each claim against the passage it cites.

The demo's routes and what they return are in [`demo-api.md`](demo-api.md). The rest are listed at `/docs` on a running API.
