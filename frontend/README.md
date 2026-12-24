# Doc Intel Frontend

React + Vite frontend for the Doc Intel API. Deployed on Vercel at https://doc-intel-api.vercel.app. The root [README](../README.md) covers the backend, the API contract and deployment.

## Features

- Landing page at `/`; the app at `/app`, behind login
- Public demo at `/demo`, no login: pick a travel insurance policy, ask, and open the insurer's PDF at the cited page
- Public numbers at `/stats`: questions, refusals, answers backed by the document, waits, cost and thumbs, by day
- JWT login and registration
- Upload PDF, DOCX or TXT; the library polls until each document is ready or failed
- Answer mode: a written answer whose `[n]` citations open the passages it was written from
- Passages only mode: search results, no model call
- Scope a question to one document or ask across all of them
- Chat history and per-document usage counts saved in `localStorage`, per account

## Tech stack

React 18, TypeScript, Vite, TailwindCSS, TanStack Query, React Router, Axios, react-hot-toast.

Design tokens (colours, fonts, radius, shadow, motion) are in `tailwind.config.js`, which replaces Tailwind's palette, so stock classes like `bg-blue-600` don't exist.

## Setup

Node 18+.

```bash
npm install
echo "VITE_API_URL=http://localhost:8000" > .env
npm run dev
```

The app runs at http://localhost:3000.

Without `.env`, the API URL comes from `<meta name="api-url">` in `index.html`, which is the production API.

### The demo and stats without a backend

Put this in `.env.development.local` and run `npm run dev`:

```
VITE_API_URL=http://localhost:8000
VITE_FAKE_API=1
```

`/demo` then answers from `src/api/demoFake.ts`, which holds the examples in [demo-api.md](../docs/demo-api.md). A question containing "cost" is refused; any other is answered. `/demo?fake=visitor_limit` and the other cases listed at the top of that file show each error and missing field. `/stats` shows a made-up month; `/stats?fake=stats-quiet`, `stats-empty`, `stats-error`, `stats-offline` and `stats-slow` show the rest. A production build leaves the fake data out, even with the variable set.

## Scripts

| Command | What it does |
|---|---|
| `npm run dev` | Dev server on port 3000 |
| `npm run build` | Type-check, then build to `dist/` |
| `npm run lint` | ESLint, zero warnings allowed |
| `npm run preview` | Serve the built `dist/` |

## Deploy

Vercel, with `frontend` as the root directory. Set `VITE_API_URL` to the CloudFront URL, `https://d2lsz7byx8f9wk.cloudfront.net`. `vercel.json` rewrites every path to `index.html` so client routes load directly.

## API endpoints used

| Method | Endpoint | Used for |
|--------|----------|----------|
| POST | /auth/register | Create an account |
| POST | /auth/login | Sign in (form data, returns a JWT) |
| GET | /users/me | The signed-in user |
| POST | /documents/upload | Upload a file |
| GET | /documents | The library |
| GET | /documents/{id}/status | Poll a new upload |
| DELETE | /documents/{id} | Delete a document |
| POST | /documents/chat | Answer mode |
| POST | /documents/search | Passages only mode |
| GET | /demo/documents | The policies on `/demo` |
| POST | /demo/chat | A demo question |
| POST | /demo/feedback | Thumbs up or down on a demo answer |
| GET | /stats | The numbers on `/stats` |

## Project structure

```
src/
├── api/                  # Axios client and one module per API area
├── components/
│   ├── Chat/             # ChatSection, AnswerText (citations and highlights)
│   ├── Demo/             # A demo question with its answer, sources and thumbs
│   ├── Layout/           # Sidebar (library), AuthLayout
│   ├── Passages/         # Highlighted (query terms in a passage)
│   ├── Stats/            # DayChart (SVG bars and lines by day), number formats
│   ├── Upload/
│   ├── ui/               # Button, Field, Logo, StatusPill, Working
│   └── RetrievalInspector.tsx   # Passages panel
├── context/              # ChatProvider: the thread, ask/retry, saved history
├── hooks/                # useAuth, useChat, useDemo, useDocuments, useUpload
├── pages/                # Landing (its example is in landingExample.ts), Demo, Stats, Login, Register, Dashboard
├── types/
├── App.tsx               # Routes
└── main.tsx              # Entry point
```
