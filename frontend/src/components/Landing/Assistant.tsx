import { useEffect, useState } from 'react'
import css from './Landing.module.css'

const ADDRESS = 'https://d2lsz7byx8f9wk.cloudfront.net/mcp'
const STEPS = 'https://github.com/epochzero-0/doc-intel-api/blob/main/docs/mcp.md'
const POLICY =
  'https://singtel.com/content/dam/singtel/personal/products-services/lifestyle-services/travelprotect/trip-protect-policy-wording.pdf#page=5'

// Doc Intel as an MCP server. The exchange is a real one, from the live address on 24 Dec 2026, cut to its first sentences.
export default function Assistant() {
  const [copied, setCopied] = useState(false)

  useEffect(() => {
    if (!copied) return
    const timer = setTimeout(() => setCopied(false), 2000)
    return () => clearTimeout(timer)
  }, [copied])

  const copy = () =>
    navigator.clipboard.writeText(ADDRESS).then(
      () => setCopied(true),
      () => setCopied(false),
    )

  return (
    <section className={css.assistant} aria-labelledby="assistant">
      <div className={`${css.wrap} ${css.endGrid}`}>
        <div>
          <h2 id="assistant">Use it from your AI assistant.</h2>
          <p>Add this address as an MCP server. Your assistant can then search the demo's documents. No account needed.</p>
          <div className={css.address}>
            <code>{ADDRESS}</code>
            <button type="button" onClick={copy}>
              <span aria-live="polite">{copied ? 'Copied' : 'Copy'}</span>
            </button>
          </div>
          <a className={css.src} href={STEPS} target="_blank" rel="noopener noreferrer">
            How to add it <span aria-hidden>↗</span>
          </a>
        </div>

        <figure className={css.chat}>
          <blockquote>I rented a scooter in Bali and crashed. Does my Singtel travel policy pay?</blockquote>
          <small>Searched Singtel Trip Protect with Doc Intel</small>
          <p>
            No, most likely not. Singtel Trip Protect's general exclusions rule out any claim{' '}
            <mark>“arising directly or indirectly from, caused by or in connection with … Motorcycling”</mark>.
          </p>
          <a className={css.src} href={POLICY} target="_blank" rel="noopener noreferrer">
            General exclusions, from page 5 <span aria-hidden>↗</span>
          </a>
          <figcaption>A real reply from an assistant, shortened.</figcaption>
        </figure>
      </div>
    </section>
  )
}
