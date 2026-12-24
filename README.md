# Doc Intel

Ask any long PDF a question in your own words. It answers, and links to the page that says so. If the document doesn't
settle it, it tells you.

**Tested with 40 questions on seven real insurance policies, it got 32 right. My first version got 15.**

| | First version | Now |
|---|---|---|
| Reading the PDF | Cuts it into equal pieces, even in the middle of a sentence | Keeps each paragraph or list item with its heading and page |
| Searching | By meaning, using only your words | By meaning and by keyword, and in the document's words too: "scooter" finds "motorcycling" |
| Answering | GPT-4o reads the closest pieces and answers | A smaller model first works out which parts apply to your situation, then answers |
| **Right, out of 40** | 15 | **32** |
| Cost of 1,000 questions | US$2.94 | US$0.92 |
| Typical wait | 1.4 seconds | 4.8 seconds |

**[Try the demo](https://doc-intel-api.vercel.app/demo)** on a tax guide or a travel policy, no account needed ·
[see the results](https://doc-intel-api.vercel.app/stats) · [use it from Claude or another AI assistant](#use-it-from-your-ai-assistant)

![A question about commuting costs, the one page of a 62-page tax guide that settles it, the sentence, and the answer](docs/demo.gif)

*A 62-page US tax guide, the line that settles the question, and the answer.*

More detail: [the problem](PROBLEM.md) · [every result](RESULTS.md) · [what went wrong on the way](CHALLENGES.md) ·
[how it works, where it runs and what it costs](docs/architecture.md)

## Not only for insurance

It takes PDF, Word and text files on any subject. A scanned PDF has to have text in it, not only pictures of pages. Nothing in the code that reads, searches and answers is about one
subject.

I tested it on travel insurance policies because they're hard to search and anyone can check the answers. Ask one "I rented a
scooter in Bali and crashed, does this pay?" and it never says scooter. It says motorcycling, as item 14 of a list, and the
sentence saying the list isn't covered is on the page before.

To check that it hadn't only learned insurance, I also gave it a US tax guide it was never tuned on. It got 12 of 15 right, and the
first version got 6.

## Use it from your AI assistant

Doc Intel is also an MCP server. MCP is the open standard for giving an AI assistant tools. Add this address to Claude, or to
another assistant that takes MCP servers by address. There's no sign-in:

```
https://d2lsz7byx8f9wk.cloudfront.net/mcp
```

Then ask about the tax guide or any of the policies. The assistant searches them through Doc Intel, writes the answer itself, and
links to the page. The scores here are for Doc Intel's own answers, not for what an assistant writes.

[How to add it to Claude](docs/mcp.md)

## How it works

1. **Read the file.** Every passage keeps its page, its heading, its table's column names, and the sentence that introduced its
   list. "14. Motorcycling" is stored together with "This policy does not cover".
2. **Reword the question.** A small model rewrites it in the words a formal document would use, so "scooter" also searches for
   "motorcycle".
3. **Search two ways.** By meaning and by keyword, merged into one list.
4. **Pick the passages.** The small model reads the best 30 and keeps five.
5. **Answer.** The model first decides, rule by rule, whether it covers what the person described: is a scooter a motorcycle? Then
   it answers, and links each sentence to its passage. If the passages don't settle it, it says what's missing.

Picking the passages (step 4) made the biggest difference. Out of 30 practice questions, the passages needed were found for 19
without it and 27 with it.

## How it was tested

80 questions about seven travel policies, each checked against the policy. Eleven come from real complaints to the UK's
Financial Ombudsman, which settles disputes with insurers. I used 40 for practice while building. The other 40 were the test, and
each version took it once.

| 40 test questions | First version (basic search + GPT-4o) | Now |
|---|---|---|
| Right | 15 | **32** |
| When the policy has the answer: right | 5 of 30 | **22 of 30** |
| When the policy has the answer: said it couldn't tell | 25 of 30 | **5 of 30** |
| When the policy has no answer: said so | 10 of 10 | 10 of 10 |

The first version said "I can't tell" to almost everything. That was the right answer for the 10 questions the policy doesn't
cover, and those are 10 of its 15.

A second AI model marked the answers against [written rules](eval/rubric.md). I marked 20 by hand to check it, and it agreed on
18. The costs and times are from the logs of the same runs. All of it is in [`RESULTS.md`](RESULTS.md).

## What it still gets wrong

- **5 of the 30** answerable questions get "couldn't tell". In two of them, search missed a passage it needed.
- **3 of the 30** get a wrong or incomplete answer. The worst one is confident: asked about a trip to Japan, it gave a medical
  limit and never said that the policy only covers Thailand, Malaysia and Indonesia.
- **6 of the 40** answers make a claim that the passage they cite doesn't fully support. The first version had none, because it
  hardly answered.
- **Scanned PDFs** with no text in them can't be read.

It says what a document says. Whether a claim gets paid is the insurer's decision.

## Run it

Python 3.12, Node 18 or newer, Docker, and an OpenAI key.

```bash
docker run -d --name docintel-db -p 5432:5432 \
  -e POSTGRES_USER=docintel -e POSTGRES_PASSWORD=docintel -e POSTGRES_DB=docintel pgvector/pgvector:pg16
docker exec docintel-db psql -U docintel -d docintel -c "CREATE EXTENSION vector"

python -m venv venv
source venv/bin/activate              # Windows: venv\Scripts\activate
pip install -r requirements-dev.txt
```

Put these in `.env`:

```
DATABASE_URL=postgresql://docintel:docintel@localhost:5432/docintel
OPENAI_API_KEY=...
JWT_SECRET_KEY=any-long-random-text
```

Start the API, and the site in a second terminal:

```bash
uvicorn app.main:app --reload         # http://localhost:8000/docs

cd frontend
npm install
echo "VITE_API_URL=http://localhost:8000" > .env
npm run dev                           # http://localhost:3000
```

Register an account there and upload a PDF, Word or text file.

### Tests

They use their own database and never call OpenAI.

```bash
docker run -d --name docintel-testdb -p 55432:5432 \
  -e POSTGRES_USER=test -e POSTGRES_PASSWORD=test -e POSTGRES_DB=test pgvector/pgvector:pg16
pytest -q
```

### Check the scores

`RESULTS.md` is written by a script from the logs in `runs/`. This recomputes it, with no key and no cost:

```bash
python eval/report.py --verify
```

## Built with

FastAPI, Postgres with pgvector, OpenAI, React and TypeScript. The API runs in Docker on one small AWS server, and the site on
Vercel. A push to `main` runs the tests and puts the new version live. If the code that answers questions has changed, it
has to be scored again before it can go live.
