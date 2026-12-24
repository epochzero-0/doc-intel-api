# Demo API

Four routes, no login. They only reach documents owned by the demo account. The answers and numbers in the examples are
made up to show the shape.

## `GET /demo/documents`

The documents to choose from, in display order: a US tax guide and seven travel policies.

```json
[
  {
    "id": "singtel",
    "title": "Singtel Trip Protect",
    "publisher": "Singtel",
    "pages": 10,
    "pdf_url": "https://singtel.com/content/dam/singtel/personal/products-services/lifestyle-services/travelprotect/trip-protect-policy-wording.pdf"
  }
]
```

`id`, `title`, `publisher`, `pages` and `pdf_url` come from `data/corpus.csv`, rows with `demo` = `yes`. The demo account
uploads each one as `<id>.pdf`, which is how a row finds its document. One that isn't uploaded yet is left out.

## `POST /demo/chat`

```json
{"document": "singtel", "query": "I rented a scooter in Bali and crashed. Does my travel insurance pay?"}
```

`query` is 1 to 500 characters.

### 200, an answer

The same body as `POST /documents/chat`, plus `request_id` and `remaining_today`.

```json
{
  "request_id": "5f0c2a9be1d84c0c9b1f6a7d3e2b4c58",
  "remaining_today": 9,
  "refused": false,
  "answer": "No. Singtel Trip Protect excludes claims arising from motorcycling, with no exception for having a licence [1].",
  "metadata": {
    "total_chunks_found": 1,
    "sources": [{"document_id": 12, "filename": "singtel.pdf"}],
    "chunks": [
      {
        "id": 3481,
        "document_id": 12,
        "chunk_index": 20,
        "content": "This Policy does not cover any claims arising… 14. Motorcycling",
        "reason": "match",
        "page": 6,
        "section": "General Exclusions"
      }
    ]
  }
}
```

- `[n]` in `answer` is `chunks[n-1]`. An answer can cite several, as `[1][3]`.
- A citation's link is the document's `pdf_url` + `#page=` + `page`.
- `page` and `section` can each be `null`. Without a page, link to the PDF with no `#page`.
- `reason` is `opening` or `match` today. More values may be added; treat an unknown one as `match`.

### 200, a refusal

The document doesn't settle the question. `answer` opens with the sentence below, and can go on to a related rule or to
the nearest sections. It can cite passages: `[n]` still means `chunks[n-1]`. `chunks` holds what was searched, and can be
empty.

```json
{
  "request_id": "a1b7c3d9e5f04b6a8c2d1e0f9a8b7c6d",
  "remaining_today": 8,
  "refused": true,
  "answer": "I don't have enough information in your documents to settle this. Nearest sections: Schedule of Benefits (p. 2); Premium (p. 9).",
  "metadata": {
    "total_chunks_found": 1,
    "sources": [{"document_id": 12, "filename": "singtel.pdf"}],
    "chunks": [
      {"id": 3466, "document_id": 12, "chunk_index": 5, "content": "Schedule of Benefits…", "reason": "match", "page": 2, "section": "Schedule of Benefits"}
    ]
  }
}
```

### Errors

Every one has `detail`, a sentence to show as it is. Limits and outages also have `code`.

| Status | `code` | When |
|---|---|---|
| 404 | none | No such document |
| 422 | none | `query` empty or too long. FastAPI's shape: `detail` is a list |
| 429 | `visitor_limit` | 10 questions today from this visitor |
| 429 | `demo_limit` | The demo's spending for today is used up |
| 503 | `answer_unavailable` | OpenAI is slow or down |

```json
{"code": "visitor_limit", "detail": "You've asked today's 10 questions. The count resets at midnight UTC."}
```

```json
{"code": "demo_limit", "detail": "The demo has used its budget for today. It resets at midnight UTC."}
```

```json
{"code": "answer_unavailable", "detail": "The answer service isn't responding. Try again in a minute."}
```

A 503 doesn't use up one of the visitor's questions. The whole request ends within 45 seconds.

## `POST /demo/feedback`

```json
{"request_id": "5f0c2a9be1d84c0c9b1f6a7d3e2b4c58", "thumbs": 1}
```

`thumbs` is `1` or `-1`. Sending it again replaces the first. Returns 204 with no body, or 404 for an unknown
`request_id`.

## `GET /stats?days=30`

`days` is 1 to 90, 30 if left out. It counts questions from the demo and from signed-in users, and holds no question text.
Any share, time or cost is `null` when there's nothing to compute it from.

```json
{
  "days": 30,
  "totals": {
    "questions": 412,
    "refused": 61,
    "errors": 3,
    "grounded_checked": 80,
    "grounded": 74,
    "p50_ms": 2300,
    "p95_ms": 5900,
    "cost_per_question_usd": 0.0041,
    "thumbs_up": 38,
    "thumbs_down": 7
  },
  "daily": [
    {
      "date": "2026-12-24",
      "questions": 18,
      "refused": 3,
      "errors": 0,
      "grounded_checked": 4,
      "grounded": 4,
      "p50_ms": 2210,
      "p95_ms": 5400,
      "cost_per_question_usd": 0.004,
      "thumbs_up": 2,
      "thumbs_down": 0
    }
  ],
  "last_hour": {"questions": 5, "errors": 0}
}
```

- `daily` is oldest first with one row per UTC day, including days with no questions.
- `questions` counts every one that got an answer, a refusal or an error. One stopped by a limit isn't counted.
- `errors` are 5xx responses. The uptime check reads `last_hour`.
- The grounded share is `grounded / grounded_checked`: 1 in 5 demo answers that aren't plain refusals is checked, in the
  background.
