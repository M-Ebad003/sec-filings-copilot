import { createContext, useContext, type ComponentProps } from 'react'
import Markdown, { type Components } from 'react-markdown'
import remarkGfm from 'remark-gfm'

import type { Citation } from '@/lib/citations'

const CITATION_HREF = '#citation-'

const OpenCitationContext = createContext<(index: number) => void>(() => {})

/** Turns "[1]" into a link that AnswerLink draws as a button, if source 1 exists. */
function linkMarkers(text: string, citations: Citation[]): string {
  const known = new Set(citations.map((citation) => citation.index))
  return text.replace(/\[(\d+)\]/g, (marker, digits: string) =>
    known.has(Number(digits)) ? `[${digits}](${CITATION_HREF}${digits})` : marker,
  )
}

function AnswerLink({ href, children }: ComponentProps<'a'>) {
  const openCitation = useContext(OpenCitationContext)
  // Any other link was written by the AI, not checked by us, so show only its text.
  if (!href?.startsWith(CITATION_HREF)) return <>{children}</>

  const index = Number(href.slice(CITATION_HREF.length))
  return (
    <button
      type="button"
      onClick={() => openCitation(index)}
      aria-label={`Show source ${index}`}
      className="mx-0.5 inline-flex h-4.5 min-w-4.5 cursor-pointer items-center justify-center rounded bg-muted px-1 align-text-top text-[0.7rem] font-semibold text-muted-foreground tabular-nums hover:bg-primary hover:text-primary-foreground focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
    >
      {index}
    </button>
  )
}

function AnswerTable({ children }: ComponentProps<'table'>) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left tabular-nums">{children}</table>
    </div>
  )
}

// Defined once: new component functions on every render would rebuild the buttons and lose focus.
const COMPONENTS: Components = { a: AnswerLink, table: AnswerTable }

const MARKDOWN_CLASSES = [
  'space-y-3 text-sm leading-relaxed break-words',
  '[&_ul]:list-disc [&_ul]:pl-5 [&_ol]:list-decimal [&_ol]:pl-5 [&_li]:my-1',
  '[&_h1]:font-semibold [&_h2]:font-semibold [&_h3]:font-semibold [&_h4]:font-semibold',
  '[&_th]:border-b [&_th]:py-1.5 [&_th]:pr-4 [&_th]:font-semibold',
  '[&_td]:border-b [&_td]:py-1.5 [&_td]:pr-4 [&_td]:align-top',
  '[&_code]:rounded [&_code]:bg-muted [&_code]:px-1 [&_pre]:overflow-x-auto',
].join(' ')

type AnswerMarkdownProps = {
  text: string
  citations: Citation[]
  onOpenCitation: (index: number) => void
}

export function AnswerMarkdown({ text, citations, onOpenCitation }: AnswerMarkdownProps) {
  return (
    <OpenCitationContext value={onOpenCitation}>
      <div className={MARKDOWN_CLASSES}>
        {/* No images: loading one the AI wrote would send a request to a site we don't control. */}
        <Markdown remarkPlugins={[remarkGfm]} components={COMPONENTS} disallowedElements={['img']}>
          {linkMarkers(text, citations)}
        </Markdown>
      </div>
    </OpenCitationContext>
  )
}
