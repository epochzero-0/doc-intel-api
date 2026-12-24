import React from 'react'
import ReactDOM from 'react-dom/client'
import { BrowserRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { Toaster } from 'react-hot-toast'
import { Analytics } from '@vercel/analytics/react'
import App from './App'
import './index.css'

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      refetchOnWindowFocus: false,
    },
  },
})

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <App />
        <Analytics />
        <Toaster
          position="top-center"
          containerStyle={{ top: 64 }}
          toastOptions={{
            className: '!rounded !bg-ink !text-paper !text-sm !font-sans !shadow-float !max-w-sm',
            success: { icon: null },
            error: { icon: null, className: '!rounded !bg-bad !text-paper !text-sm !font-sans !shadow-float !max-w-sm' },
          }}
        />
      </BrowserRouter>
    </QueryClientProvider>
  </React.StrictMode>,
)
