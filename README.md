# Doc Intel

Ask a long PDF a question in your own words. It answers, and links to the page that says so. If the document doesn't
settle it, it tells you.

**On 40 questions about seven real travel insurance policies, it got 32 right. My first version got 15.** That one was built
the usual way: cut the PDF into equal pieces, find the few closest to the question, and hand them to GPT-4o.

Answering 1,000 questions now costs US$0.92, down from US$2.94. It is slower: a typical answer takes 4.8 seconds, up from 1.4.

**[Try the demo](https://doc-intel-api.vercel.app/demo)**, no account needed ·
[see the results](https://doc-intel-api.vercel.app/stats) · [ask from Claude](#ask-from-claude)

![A question about commuting costs, the one page of a 62-page tax guide that settles it, the sentence, and the answer](docs/demo.gif)

*A 62-page US tax guide, the line that settles the question, and the answer.*

More detail: [the problem](PROBLEM.md) · [every result](RESULTS.md) · [what went wrong on the way](CHALLENGES.md) ·
[how it works, where it runs and what it costs](docs/architecture.md)

## Why travel insurance

"I rented a scooter in Bali and crashed. Does my travel insurance pay?" The policy never says scooter. It says motorcycling,
as item 14 of a list, and the sentence saying the list isn't covered is on the page before. A search for the question's words
finds nothing.

The policies are also public, so anyone can check an answer against the page. Nothing in the code is about insurance. On a US
tax guide it was never tuned on, it went from 6 to 12 right out of 15.

## How it works

1. **Read the file.** Every passage keeps its page, its heading, its table's column names, and the sentence that introduced its
   list. "14. Motorcycling" is stored together with "This policy does not cover".
2. **Reword the question.** A small model rewrites it in the words a formal document would use, so "scooter" also searches for
   "motorcycle".
3. **Search two ways.** By meaning and by keyword, merged into one list.
4. **Pick the passages.** The small model reads the best 30 and keeps five.
5. **Answer.** The model first decides, rule by rule, whether it covers what the person described: is a scooter a motorcycle? Then
   it answers, and links each sentence to its passage. If the passages don't settle it, it says what's missing.

Step 4 helped search the most. On 30 tuning questions, everything needed was found for 19 before it and 27 after.

## Ask from Claude

You can also ask without leaving Claude. Add this address as a custom connector, with no sign-in:

```
https://d2lsz7byx8f9wk.cloudfront.net/mcp
```

Then ask about any of the seven policies. Claude searches them through Doc Intel, writes the answer itself, and links to the page.
It uses MCP, the open standard for giving an AI assistant tools, so other assistants that support it can connect too.

The scores below are for Doc Intel's own answers. Answers that Claude writes haven't been scored.
[Step by step](docs/mcp.md)

## How it was tested

80 questions, each checked against the policy. Eleven of them come from real complaints decided by the UK's Financial Ombudsman.
Half were for tuning. The other half were kept aside and used twice: once for the first version, once for this one.

| 40 test questions | First version | Now |
|---|---|---|
| Right | 15 | **32** |
| When the policy has the answer: right | 5 of 30 | **22 of 30** |
| When the policy has the answer: said it couldn't tell | 25 of 30 | **5 of 30** |
| When the policy has no answer: said so | 10 of 10 | 10 of 10 |

So the first version's 15 flatter it. Ten of them came from saying "I can't tell", which is what it said to almost everything.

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
Vercel. A push to `main` runs the tests and puts the new version live. If someone changes the code that answers questions, the
deploy stops until it has been scored again.
