# The site

The React site for Doc Intel, live at https://doc-intel-api.vercel.app. What the project does and how to run the API are in the
[main README](../README.md).

| Page | What it's for |
|---|---|
| `/` | Zooms from a 62-page guide to the line that answers, then shows the 40 test questions with their real answers |
| `/demo` | Ask a US tax guide or one of seven travel policies. No account needed |
| `/stats` | The test results as 40 dots that move: right answers, skills, cost and wait |
| `/login`, `/register` | Accounts |
| `/app` | Upload your own files and ask one or all of them. Each citation opens the passage it came from |

`/app` can also show the passages it finds without writing an answer. Chat history is kept in the browser, for each account.

## Run it

Node 18 or newer.

```bash
npm install
echo "VITE_API_URL=http://localhost:8000" > .env
npm run dev                # http://localhost:3000
```

Without `.env`, it uses the live API named in `index.html`.

| Command | What it does |
|---|---|
| `npm run build` | Checks types, then builds to `dist/` |
| `npm run lint` | ESLint, no warnings allowed |
| `npm run preview` | Serves the build |

### The demo page without an API

Put this in `.env.development.local`:

```
VITE_API_URL=http://localhost:8000
VITE_FAKE_API=1
```

`/demo` then answers from `src/api/demoFake.ts`. A question containing "cost" gets a refusal. `/demo?fake=visitor_limit` shows what
a visitor sees at the daily limit, and the other cases are listed at the top of that file. A production build leaves all of it out.

## Where things are

```
src/
├── pages/           one file per page, and the questions and answers they show
├── components/
│   ├── Landing/     the zoom, and the 40 test questions
│   ├── Stats/       the dots
│   ├── Demo/        a demo question with its answer, sources and thumbs
│   ├── Chat/        the thread and its citations
│   └── ui/          buttons, fields, logo
├── context/         the chat thread
├── hooks/           data and upload hooks
└── api/             one file per part of the API
```

- **Colours and fonts** are in `tailwind.config.js`, which replaces Tailwind's own palette: `bg-blue-600` doesn't exist here.
- **The numbers on `/` and `/stats`** are in `src/pages/testQuestions.ts` and `statsTimings.ts`, copied from the logs in `runs/`.
- **The page pictures** in `public/tax-guide/` are from IRS Publication 463, a US government work.

Built with React 18, TypeScript, Vite, Tailwind CSS, TanStack Query and React Router.

## Deploy

Vercel builds `frontend/` on every push to `main`. `VITE_API_URL` is set there to the API's address, and `vercel.json` sends every
path to `index.html`.
