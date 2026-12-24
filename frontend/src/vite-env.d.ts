/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_API_URL: string
  // '1' answers the /demo routes and /stats from src/api/demoFake.ts. Ignored outside `npm run dev`.
  readonly VITE_FAKE_API?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}
