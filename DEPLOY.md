# Running it on AWS

Pushing to `main` puts a new version live. This is what runs where, what it costs, how to set it up, how to go back, and what to
do when something is wrong.

```
Site on Vercel ──HTTPS──> CloudFront ──HTTP──> one EC2 server (t4g.micro, 1 GB of memory)
                                                ├─ api: the app, 2 processes
                                                └─ db: Postgres with pgvector
                                    S3: uploaded files, nightly backups
                                    SSM: secrets and settings
                                    CloudWatch: logs, kept 14 days
```

- Only CloudFront can reach the server, on port 80. There is no SSH, and Postgres can't be reached from outside.
- Secrets are read from SSM when the app starts. None are in the image.
- CloudFront talks to the server over plain HTTP. Encrypting that needs a domain and a certificate on the server.

## Where to run each command

| Label | Where |
|---|---|
| CloudShell | The AWS console, region Sydney (`ap-southeast-2`), CloudShell icon in the top bar. The prompt is `~ $` |
| Server | From CloudShell: `aws ssm start-session --target <instance id>`. The prompt is `sh-5.2$`; `exit` leaves |
| Repo | A terminal in this repo, with `requirements-dev.txt` installed |

## How a push goes live

1. GitHub runs the tests, then `eval/gate.py`.
2. It builds the image, names it after the commit, and stores it. The last five are kept.
3. The server pulls it, stops the old container and starts the new one. In between, the API is down.
4. GitHub checks that the API answers. If it doesn't, the site is down until you [go back](#going-back).

The release of 24 December 2026 took 6 minutes from merging to the new version answering.

**`eval/gate.py` stops a deploy** if the code that reads, searches and answers has changed since it was scored on the tuning
questions, or if that score is below `eval/floor.json`. It reads the logs in `runs/` and the git history, so it needs no key and
costs nothing. If it says `BLOCKED`, run `eval/run.py`, then `eval/judge.py`, and commit the logs.

**Merge pull requests with a merge commit.** Squashing drops the commit that was scored, and the gate compares with it.

**If a change alters how documents are read,** load the demo's policies again. Repo, with the demo account's details set as in
[Setting it up](#setting-it-up), step 3:

```bash
python scripts/seed_demo.py --api "$API_URL" --replace
```

The old copy of a policy is used until the new one is ready. Other accounts' documents keep working as they were read.

## Before a big release

Server:

```bash
sudo /opt/docintel/backup.sh
```

CloudShell. The first shows whether today's backup is there. The second gives a date if the version you'd go back to can still be
used, and an error if it can't:

```bash
aws s3 ls "s3://$(aws ssm get-parameter --name /docintel/S3_BUCKET --query Parameter.Value --output text)/backups/"
aws ecr describe-images --repository-name docintel-api --image-ids imageTag=<full commit hash> --query 'imageDetails[0].imagePushedAt'
```

## Going back

Server, with the full hash of the commit to go back to:

```bash
REPO=$(sudo docker inspect --format '{{.Config.Image}}' api | cut -d: -f1)
sudo /opt/docintel/deploy.sh "$REPO:<full commit hash>"
```

It ends with `api healthy on ...`. This hasn't been tried on the live server yet.

- `0489cce70b7c343dbc1c2ba0a8dc6838a6b69bcb` is the last version before the demo. It has no `/demo` or `/stats`, so take the site
  back too, in Vercel under Deployments.
- The database stays as it is. The columns added since can be empty, and the old version ignores the new table.
- `main` still holds the newer code, so the next push would deploy it again. Revert the merge on `main` first.

To restore a backup over the current database, on the server:

```bash
aws s3 cp s3://<bucket>/backups/<file>.dump - | sudo docker exec -i db pg_restore -U docintel -d docintel --clean
```

## Setting it up

**1. Create everything on AWS.** CloudShell, with this repo's `infra/` folder copied there:

```bash
infra/setup.sh budget you@example.com   # emails when the month passes US$5, or is forecast to
infra/setup.sh storage                  # image store, S3 bucket, logs
infra/setup.sh secrets                  # makes the secrets, asks for the OpenAI key
infra/setup.sh iam                      # what the server may do
infra/setup.sh instance                 # the server, with Docker and Postgres
infra/setup.sh cdn                      # CloudFront
infra/setup.sh github                   # a user for deploys; prints what to set on GitHub
```

The deploy user can store images and run commands on this one server, and nothing else.

**2. Deploy.** Set the variables and secrets that the last command prints, in GitHub under Settings, Secrets and variables,
Actions. Push to `main`. On Vercel, set `VITE_API_URL` to the CloudFront address.

**3. Make the demo account.** The demo answers from one account's documents. Anyone can register, so make the account and prove its
password before telling the server its email. Repo, in Bash:

```bash
export API_URL=$(gh variable get API_URL)
export DEMO_USER_EMAIL=...              # no mail is ever sent to it
read -rs DEMO_USER_PASSWORD && export DEMO_USER_PASSWORD
python scripts/seed_demo.py --api "$API_URL" --register-only
```

Go on only if it ends with `the account is yours: its password works`. `login refused` means that someone else has the address.

**4. Tell the server.** CloudShell, then restart the app on the server:

```bash
aws ssm put-parameter --name /docintel/DEMO_USER_EMAIL --type String --overwrite --value '...'
```

```bash
sudo docker restart api
```

If the site isn't at `https://doc-intel-api.vercel.app`, set `/docintel/ALLOWED_ORIGINS` the same way before restarting, to the
addresses a browser may call the API from, separated by commas.

**5. Load the policies.** Repo, in the terminal from step 3. The first command downloads the PDFs and checks each one's hash:

```bash
python scripts/fetch_corpus.py
python scripts/seed_demo.py --api "$API_URL"
```

It should end with `7 of 7 ready`. Running it again uploads only what's missing.

**To delete everything,** run `infra/teardown.sh` in CloudShell. That includes the uploads and the backups, so download those first.

## Monthly cost

| What | US$ a month |
|---|---|
| Server, `t4g.micro` | 7.74 |
| Public address | 3.65 |
| Disk, 16 GB | 1.54 |
| Images, files, CloudFront, logs | about 0.10 |
| **AWS** | **about 13** |
| OpenAI at 1,000 demo questions | about 1.90 |
| OpenAI if the demo hits its limit every day | 7.75 |
| OpenAI if signed-in accounts hit theirs every day | 7.75 |

These are estimates. AWS is priced from its Sydney price list of 1 November 2026. The 1.90 is 0.92 for the answers, measured in
`runs/final-test.jsonl`, and about 1.00 for checking 1 in 5 of them. The AWS budget email doesn't see OpenAI's bill.

## Limits

| Limit | Value |
|---|---|
| Demo questions, per visitor per day | 10 |
| Demo spending on OpenAI, per day | US$0.25 |
| Questions, per account per day | 10 |
| Spending on OpenAI, all accounts together, per day | US$0.25 |
| Uploads, per account per day | 3 |
| Documents stored, per account | 5 |
| New accounts, whole site, per day | 10 |
| A question | 500 characters |
| A file | 5 MB; 100 pages for a PDF; 600,000 characters; 20 MB unpacked for a Word file |
| Any other request | 64 KB |
| Files read at a time | 1 in each of the two processes; the rest wait as `processing` |
| Time to answer | 40 s for OpenAI, then a message to try again |

They are at the top of `app/limits.py`, except the time to answer, which is in `app/openai_client.py`.

- A day is a UTC day. Going over a daily limit gives a 429, a file that is too big a 413, the wrong type a 415 and a long question
  a 422. Each comes with a sentence to show as it is.
- Failed questions and background checks count towards spending. An answer that times out counts as US$0.01, because OpenAI may
  charge for it and never says how much.
- Answers already under way when the money runs out are finished, so a day can end slightly over.
- Deleting a document doesn't give an upload back.
- The demo account has no limit on uploads or stored documents.
- US$0.25 is about 110 to 130 demo questions a day, an estimate from the cost of an answer and of a check.

**Not limited:** logging in, listing documents, and `/stats`. Enough of those requests could slow the server down.

## What is logged

One row for each question and upload, in the `requests` table. Nothing deletes old rows.

| | Demo | Signed-in |
|---|---|---|
| Time, status, error, document and passage numbers, refused or not | yes | yes |
| Milliseconds per step, tokens, cost | yes | yes |
| The question's text | yes, and the page says so | no |
| Who asked | a keyed hash of the IP address | the account's number |
| Thumbs up or down, result of the check | yes | no |

The answer's text and the IP address itself are never stored in the table. `GET /stats` on the API gives daily totals, with no
question text.

The app's output goes to CloudWatch, in `/docintel/api`. It holds errors, document numbers and, for the demo only, any claim that
the check found unsupported. The nightly backup, at 19:00 UTC, includes the `requests` table and is kept for 14 days.

## When the hourly check fails

`.github/workflows/uptime.yml` runs every hour. It fails if the API doesn't answer, or if more than 1 in 5 of the last hour's
questions errored, with at least 5 asked. GitHub sends the email. CloudShell:

```bash
aws logs tail /docintel/api --log-stream-names api --since 2h --filter-pattern ERROR
```

- `credit_balance_exhausted` or `insufficient_quota`: top up the OpenAI account.
- `invalid_api_key`: replace `/docintel/OPENAI_API_KEY`, then `sudo docker restart api` on the server.

**GitHub switches the check off after 60 days without activity in the repo.** To switch it on again: Actions, `uptime`, Enable
workflow.

## When answers stop matching their sources

After 1 in 5 demo answers, a second model checks each claim against the passages it cites. `GET /stats` counts how many were
checked and how many passed. On the test it was 34 of 40 (`RESULTS.md`). With few checks a day, one bad answer moves the share a
lot, so read it over a week.

**1. Read the claims that failed.** CloudShell:

```bash
aws logs tail /docintel/api --log-stream-names api --since 7d --filter-pattern '"claims not supported"'
```

**2. Find their questions.** Server. The `id` is the number after `request` in the log line:

```bash
sudo docker exec db psql -U docintel -d docintel -c \
  "SELECT id, created_at, document_id, question, chunk_ids FROM requests WHERE grounded IS FALSE ORDER BY id DESC LIMIT 20"
```

**3. Ask one again on `/demo` and open the cited page.** The checking model can be wrong. In testing, it agreed with the marks made
by hand on 18 of 20 answers.

**4. If the answers really are worse, find when it began.**

- With a deploy: go back, then fix it and score it again.
- After `--replace`: the documents are read differently now. Look at the passages in `chunk_ids`.
- Neither: OpenAI may have changed the model. Score the tuning questions again under a new name and compare with
  `eval/score.py`.

If questions keep coming but the number of checks doesn't grow, the check itself is failing. Search the log for
`grounded check failed`.
