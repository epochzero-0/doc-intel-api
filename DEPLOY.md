# Deploying and running it

A push to `main` runs the tests, builds an image and replaces the running container. This file covers the first deploy of
the demo, what the service costs and logs, and what to do when something is wrong.

`TO FILL` marks a number that hasn't been measured yet.

## Where to run each command

| Label | Where |
|---|---|
| CloudShell | The AWS console, region `ap-southeast-2` (Sydney), CloudShell icon in the top bar |
| Server | The AWS console, EC2, Instances, `docintel-api`, Connect, Session Manager tab |
| Repo | A terminal in the repo with `requirements-dev.txt` installed. These commands talk to the public API, never to AWS |

Three values are used below and aren't written here:

| Value | Where to find it |
|---|---|
| The API's address | GitHub, Settings, Secrets and variables, Actions, Variables, `API_URL` |
| The image repository | CloudShell: `aws ecr describe-repositories --repository-names docintel-api --query 'repositories[0].repositoryUri' --output text` |
| The backup bucket | CloudShell: `aws ssm get-parameter --name /docintel/S3_BUCKET --query Parameter.Value --output text` |

## First deploy of the demo

The demo shows whatever documents belong to the account whose email is in `DEMO_USER_EMAIL`, and anyone can register an
account. So the account is made, and its password checked, before the server is told its email.

**1. Back up the database.** Server:

```bash
sudo /opt/docintel/backup.sh
```

CloudShell, to see that today's file is there:

```bash
BUCKET=$(aws ssm get-parameter --name /docintel/S3_BUCKET --query Parameter.Value --output text)
aws s3 ls "s3://$BUCKET/backups/"
```

**2. Check that the version to go back to still has an image.** CloudShell. The registry keeps the last five images, so an
error here means `0489cce` can no longer be rolled back to:

```bash
aws ecr describe-images --repository-name docintel-api \
  --image-ids imageTag=0489cce70b7c343dbc1c2ba0a8dc6838a6b69bcb --query 'imageDetails[0].imagePushedAt'
```

**3. Make the demo account on the site as it is now.** Repo, in Bash. No mail is ever sent to the address:

```bash
export API_URL=...              # the API's address
export DEMO_USER_EMAIL=...
read -rs DEMO_USER_PASSWORD && export DEMO_USER_PASSWORD
python scripts/seed_demo.py --api "$API_URL" --register-only
```

Go on only if it prints `the account is yours: its password works`. If it says `login refused`, someone else has that
address: choose another one.

**4. Tell the server which account it is.** CloudShell:

```bash
aws ssm put-parameter --name /docintel/DEMO_USER_EMAIL --type String --overwrite --value '...'
```

Only if the frontend's address isn't `https://doc-intel-api.vercel.app`, also list every address a browser may call the
API from, separated by commas:

```bash
aws ssm put-parameter --name /docintel/ALLOWED_ORIGINS --type String --overwrite --value 'https://...,http://localhost:5173'
```

The container reads these when it starts. After changing one on a running server: `sudo docker restart api`.

**5. Deploy.** Merge the pull request into `main` with a merge commit. Squashing drops the commit that was scored, and the
deploy check compares against it. The deploy takes TO FILL (first live deploy) minutes. Between the old container
stopping and the new one answering, the site is down.

**6. Load the policies.** Repo, in the terminal from step 3. The first command downloads the PDFs and checks each against its
hash:

```bash
python scripts/fetch_corpus.py
python scripts/seed_demo.py --api "$API_URL"
```

It should end with `7 of 7 ready` and no warning about `DEMO_USER_EMAIL`. Loading takes TO FILL (first live deploy)
minutes. Running it again uploads only what's missing.

**7. Check it.** The health check passes, an existing account can still log in and ask about an old document, and `/demo`
answers the scooter question with a page.

### A new server

On a server with no account at all, do step 3, then step 4 and restart the container, then step 6. Until the server knows
`DEMO_USER_EMAIL`, the account gets 3 uploads a day like any other, and there are seven policies.

## Later deploys

Push to `main`. If the change alters how documents are read, replace the demo's copies afterwards, or they stay as the old
code read them. The old copy of a policy is used until the new one is ready:

```bash
python scripts/seed_demo.py --api "$API_URL" --replace
```

Documents uploaded by other accounts keep working as they were read. Their owners have to upload them again to get the new
reading.

### The deploy check

`eval/gate.py` stops a deploy if the code that reads, searches and answers has changed since it was scored on the dev
questions, or if that score is outside `eval/floor.json`. It reads the committed logs in `runs/` and the git history, so it
needs no OpenAI key and costs nothing. When it says `BLOCKED`, score the code (`eval/run.py`, then `eval/judge.py`) and
commit the logs. Lower the floor only as a decision of its own, in its own commit.

It is off until `eval/floor.json` exists. To switch it on, delete the line `if: false` in `.github/workflows/ci.yml`.

## Roll back

`0489cce` is the last version before the demo. Server:

```bash
REPO=$(sudo docker inspect --format '{{.Config.Image}}' api | cut -d: -f1)
sudo /opt/docintel/deploy.sh "$REPO:0489cce70b7c343dbc1c2ba0a8dc6838a6b69bcb"
```

It ends with `api healthy on ...`. Tried on TO FILL (rollback test), it took TO FILL minutes. For any other version, use its
full commit hash. If it isn't among the last five images, it can't be rolled back to this way.

- The database stays as it is. The columns added since are nullable, and the old version ignores the `requests` table.
- `0489cce` has no `/demo` or `/stats`. Roll the frontend back too, in Vercel under Deployments, or those pages show an error.
- `main` still holds the newer code, so the next push deploys it again. Revert the merge on `main` before anything else is
  pushed.

`deploy.sh` stops the old container before it starts the new one. When a deploy fails its health check the site is already
down, and these same two commands bring it back.

## Limits

| Limit | Value |
|---|---|
| Demo questions per visitor per day | 10 |
| Demo spending on OpenAI per day | US$0.25 |
| Questions per account per day, `/documents/chat` and `/documents/search` together | 10 |
| Spending on OpenAI per day, all accounts together | US$0.25 |
| Uploads per account per day | 3 |
| Documents stored per account | 5 |
| New accounts per day, whole site | 10 |
| A question | 500 characters |
| An uploaded file | 5 MB; 100 pages for a PDF; 600,000 characters; 20 MB unpacked for a .docx |
| Any other request | 64 KB |
| Documents read at a time | 1 in each of the two server processes; the rest wait as "processing" |
| Time to answer | 40 s for OpenAI, then a 503 that asks the visitor to try again |

The time to answer is in `app/openai_client.py`. Everything else is at the top of `app/limits.py`, with the smaller checks
that stop a file made to be slow to read.

- Days are UTC days. A refusal is a 413 (size), 415 (type), 422 (a long question) or 429 (counts and budgets), with a
  sentence to show as it is and a `code`.
- Each budget counts every question, including failed ones, and the demo's background checks. The accounts' budget also
  counts reading uploads. An answer that times out counts as US$0.01, because OpenAI may charge for it and never says how
  much. Answers already under way when a budget runs out are finished, so a day can end a little over it.
- Deleting a document doesn't give an upload back. An account that had more than 5 documents before these limits keeps them
  and can ask about them, and can add one once it has fewer than 5.
- The account in `DEMO_USER_EMAIL` has no limit on uploads or stored documents. Its files have the same size and page limits.
- Logging in, listing documents and `/stats` have no limit. Someone sending enough of them can still slow the server down.

US$0.25 allows about 130 demo questions a day, an estimate: US$0.25 divided by the cost of an answer (US$0.0009, measured in
`runs/final-test.jsonl`) plus one fifth of the cost of a check. A check costs about US$0.005, an estimate from the 15 answers
with claims in `runs/judge-baseline-*.4e55ca5b.jsonl`. If it costs the US$0.0069 the judge took to mark an answer in the final
test, which includes more than the check does, it's about 110 a day.

## Monthly cost

| What | US$ a month |
|---|---|
| AWS: one `t4g.micro` with 16 GB of disk, a public IPv4 address, CloudFront, S3, logs | TO FILL (AWS bill for the first full month) |
| OpenAI, at 1,000 demo questions a month | about 1.90, estimate: 0.92 for the answers, 1.00 for the checks |
| OpenAI, demo at its limit every day of a 31-day month | 7.75 |
| OpenAI, accounts at theirs every day of a 31-day month | 7.75 |

The public address is US$0.005 an hour of the AWS line, about US$3.65 a month ([VPC pricing](https://aws.amazon.com/vpc/pricing/)).
An AWS budget emails when the month passes US$5, or is forecast to. It doesn't see OpenAI's bill.

## What is logged

One row per question and per upload in the `requests` table, and one a day for each limit a person runs into. Nothing
deletes old rows. `/stats` leaves uploads out.

| | Demo | Signed-in |
|---|---|---|
| Time, status, error name, document id, passage ids, refused or not | yes | yes |
| Milliseconds per step, tokens, cost | yes | yes |
| The question's text | yes, and the page says so | no |
| Visitor, as a keyed hash of the IP address | yes | no |
| The account's number | no | yes |
| Thumbs up or down, result of the grounded check | yes | no |

The answer's text and the IP address itself are never stored in the table. `/stats` shows totals only, with no question text.

The containers' output goes to CloudWatch, log group `/docintel/api`, and is kept for 14 days. It holds errors, document ids
and, for demo answers only, the text of any claim the grounded check found unsupported.

A database backup goes to the bucket every night at 19:00 UTC and is kept for 14 days. It includes the `requests` table.

## The uptime check

`.github/workflows/uptime.yml` runs every hour. It fails if the API doesn't answer, or if more than 1 in 5 of the last hour's
questions errored, with at least 5 asked. GitHub emails whoever last changed its schedule.

- It runs only once it's on `main`.
- **GitHub switches it off after 60 days without activity in the repo.** To switch it back on: the repo's Actions tab, `uptime`,
  Enable workflow. The same page has "Run workflow", to run it now.

When it fails, look at the API's errors. CloudShell:

```bash
aws logs tail /docintel/api --log-stream-names api --since 2h --filter-pattern ERROR
```

`credit_balance_exhausted` or `insufficient_quota` means the OpenAI account needs topping up. `invalid_api_key` means
`/docintel/OPENAI_API_KEY` needs replacing, then `sudo docker restart api`.

## When grounded drops

After 1 in 5 demo answers, a second model checks each claim against the passages the answer cites, by section 4 of
`eval/rubric.md`. A refusal that cites nothing isn't checked. `/stats` shows how many were checked and how many were grounded.

The number to compare with is the test run's: 34 of 40 answers grounded (85%), in `RESULTS.md`. With few checks a day, one bad answer moves the share a
long way, so read the counts over a week.

**1. Read the claims that failed.** CloudShell:

```bash
aws logs tail /docintel/api --log-stream-names api --since 7d --filter-pattern '"claims not supported"'
```

**2. Find their questions.** Server. The `id` is the number after `request` in the log line:

```bash
sudo docker exec db psql -U docintel -d docintel -c \
  "SELECT id, created_at, document_id, question, chunk_ids FROM requests WHERE grounded IS FALSE ORDER BY id DESC LIMIT 20"
```

**3. Ask one again on `/demo` and open the cited page.** The checking model can be wrong: it agreed with the marks made by hand
on 18 of 20 answers (`RESULTS.md`).

**4. If the answers are wrong, find when it began.**

- With a deploy: roll back, then fix it and score it again.
- With `--replace`: the documents are read differently now. Look at the passages listed in `chunk_ids`.
- With neither: OpenAI may have changed the model. Score the dev questions again under a new run name and compare it with
  the last run using `eval/score.py`.

If the number of checks stops growing while questions keep coming, the check itself is failing. Search the log for
`grounded check failed`.
