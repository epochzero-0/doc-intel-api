# Use it from your AI assistant

Any assistant that takes a remote MCP server by its address, with no sign-in, can search the demo's documents. The steps below are
for Claude. Ask it "I rented a scooter in Bali and crashed. Does my DirectAsia policy
cover it?" and it looks the question up here, then writes the answer from the passages it gets back. There's no login.

The address:

```
https://d2lsz7byx8f9wk.cloudfront.net/mcp
```

## Add it

**Claude on the web or desktop**, on any plan (the free one allows one custom connector):

1. Open [claude.ai/customize/connectors](https://claude.ai/customize/connectors), click **+ Add**, then **Add custom
   connector**.
2. Paste the address, click **Continue**, choose **No sign-in**, then **Add**.
3. In a chat, click **+** at the lower left, then **Connectors**, and switch it on.

On a Team or Enterprise plan an owner adds it first, under **Organization settings > Connectors**.
([Anthropic's instructions](https://support.claude.com/en/articles/11175166-get-started-with-custom-connectors-using-remote-mcp),
read 24 Dec 2026.)

**Claude Code:**

```
claude mcp add --transport http doc-intel https://d2lsz7byx8f9wk.cloudfront.net/mcp
```

## What it can do

| Tool | Takes | Returns |
|---|---|---|
| `list_documents` | nothing | Each document's `id`, `title` with its version, `publisher`, `pages` and `pdf_url` |
| `search_document` | `document`, an id from the list; `question`, 1 to 500 characters | Up to 7 passages, the same ones the demo would answer from, each with its `text`, `page`, `section`, and a `link` to the PDF at that page |

- It returns passages, not an answer. Claude writes the answer, so check it against the linked page.
- The first two passages are the document's opening, whatever was asked.
- `page` is where the passage starts, so what you're looking for can be on the next one.
- `page` and `section` are `null` when they aren't known. The link then opens the PDF at its start.
- Both tools only read, and only reach the demo's documents. Files uploaded by signed-in users can't be listed or searched.
- Everyone together gets a fixed number of searches a day: `SEARCHES_PER_DAY` in `app/limits.py`. Claude asks from
  Anthropic's servers, so its users can't be counted apart. Searches also count toward the demo's daily budget. Past
  either limit the tool says so, and that it resets at midnight UTC.
- The question goes to OpenAI, which helps find the passages. This app logs the time, the cost and which passages were found,
  not the question.

## Setting it up on a server

`/mcp` answers only to host names it's told about. With nothing set, that's this machine, and every other request to `/mcp`
gets a 421. The rest of the API isn't affected.

`MCP_ALLOWED_HOSTS` takes a comma-separated list. **It needs the name the request arrives with, which isn't the public
address:** `infra/setup.sh` has CloudFront replace the `Host` header with its origin's name, the EC2 instance's public
DNS name. In CloudShell, with the values from `infra/config.sh`:

```bash
# the name CloudFront sends
HOST_NAME=$(aws cloudfront list-distributions \
  --query "DistributionList.Items[?Comment=='docintel-api'].Origins.Items[0].DomainName | [0]" --output text)

# the app reads everything under /docintel/ when it starts
aws ssm put-parameter --name /docintel/MCP_ALLOWED_HOSTS --type SecureString --overwrite --value "$HOST_NAME"
```

Then deploy, or restart the container (`docker restart api`), so the app reads it.

**If the instance's DNS name changes, update this too.** Stopping and starting an instance changes the name unless it has
a fixed address. CloudFront's origin has to change with it, so run the two commands again after that.

To check it from anywhere, this should print the two tools' names:

```bash
curl -s https://d2lsz7byx8f9wk.cloudfront.net/mcp -H 'Content-Type: application/json' \
  -H 'Accept: application/json, text/event-stream' \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}' | grep -o '"name":"[a-z_]*"'
```

| It says | Why |
|---|---|
| `Invalid Host header` (421) | The name isn't in `MCP_ALLOWED_HOSTS`. The app's log has a line with the name it got |
| `Invalid Origin header` (403) | A website sent the request. Add its address, such as `https://site.example`, to `MCP_ALLOWED_ORIGINS` |

## On this machine

Start the API as in the README, then:

```
claude mcp add --transport http doc-intel-local http://localhost:8000/mcp
```
