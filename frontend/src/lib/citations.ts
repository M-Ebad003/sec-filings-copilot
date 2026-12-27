import type { ChatMessage } from '@/lib/chat'
import { api } from '@/lib/api'

/** One source behind an answer; `index` is the n in its [n] marker. */
export type Citation = {
  index: number
  chunkId: string
  quote: string
  ticker: string
  companyName: string | null
  form: string
  fiscalYear: number | null
  filingDate: string
  page: string | null
  section: string | null
}

export type Passage = {
  id: string
  text: string
  sourceUrl: string
}

export function getPassage(chunkId: string): Promise<Passage> {
  return api.get<Passage>(`/passages/${encodeURIComponent(chunkId)}`)
}

export function messageCitations(message: ChatMessage): Citation[] {
  return message.parts.flatMap((part) =>
    part.type === 'data-citations' ? part.data.citations : [],
  )
}

/** "10-K FY2024", or just "10-K" when the year is unknown. */
export function filingName({ form, fiscalYear }: Citation): string {
  return fiscalYear ? `${form} FY${fiscalYear}` : form
}

/** Short chip text, e.g. "AAPL · 10-K FY2024 · p. 24". */
export function citationLabel(citation: Citation): string {
  const parts = [citation.ticker, filingName(citation)]
  if (citation.page) parts.push(`p. ${citation.page}`)
  return parts.join(' · ')
}

/** A filing date like "2024-11-01" as "Nov 1, 2024". */
export function formatFilingDate(isoDate: string): string {
  // Read as UTC and shown as UTC, so no time zone can shift it to the day before.
  return new Intl.DateTimeFormat('en-US', { dateStyle: 'medium', timeZone: 'UTC' }).format(
    new Date(isoDate),
  )
}

function quotePattern(quote: string): RegExp | null {
  const words = quote.split(/[\s|]+/).filter(Boolean)
  if (words.length === 0) return null
  const escaped = words.map((word) =>
    word
      .replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
      .replace(/['‘’]/g, "['‘’]")
      .replace(/["“”]/g, '["“”]'),
  )
  return new RegExp(escaped.join('[\\s|]+'))
}

/**
 * Finds the quote inside its passage. Ignores spacing, table pipes and curly quotes,
 * because the backend's citation check allows those differences too.
 */
export function splitAtQuote(
  text: string,
  quote: string,
): { before: string; match: string; after: string } | null {
  const found = quotePattern(quote)?.exec(text)
  if (!found) return null
  const [match] = found
  return {
    before: text.slice(0, found.index),
    match,
    after: text.slice(found.index + match.length),
  }
}
