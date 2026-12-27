import { useEffect, useRef, useState } from 'react'
import { ExternalLink } from 'lucide-react'

import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { getPassage, splitAtQuote, type Citation, type Passage } from '@/lib/citations'
import { errorText } from '@/lib/http'

type PassageState =
  | { status: 'loading' }
  | { status: 'error'; message: string }
  | { status: 'ready'; passage: Passage }

/** Loads a citation's full passage. The saved quote shows even if that fails. */
export function CitedPassage({ citation }: { citation: Citation }) {
  const { chunkId, quote } = citation
  const [state, setState] = useState<PassageState>({ status: 'loading' })
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    let ignore = false
    getPassage(chunkId)
      .then((passage) => {
        if (!ignore) setState({ status: 'ready', passage })
      })
      .catch((error: unknown) => {
        if (ignore) return
        setState({ status: 'error', message: errorText(error, 'Could not load the passage.') })
      })
    return () => {
      ignore = true
    }
  }, [chunkId, attempt])

  function retry() {
    setState({ status: 'loading' })
    setAttempt((count) => count + 1)
  }

  if (state.status === 'ready') return <PassageText passage={state.passage} quote={quote} />

  return (
    <div className="space-y-4">
      <Quote text={quote} />
      {state.status === 'loading' ? (
        <div role="status" aria-label="Loading passage" className="space-y-2">
          <Skeleton className="h-4 w-full" />
          <Skeleton className="h-4 w-11/12" />
          <Skeleton className="h-4 w-4/5" />
        </div>
      ) : (
        <div className="space-y-2">
          <p className="text-sm text-destructive" role="alert">
            {state.message}
          </p>
          <Button variant="outline" size="sm" onClick={retry}>
            Try again
          </Button>
        </div>
      )}
    </div>
  )
}

function Quote({ text }: { text: string }) {
  return (
    <blockquote className="border-l-2 border-primary pl-3 leading-relaxed whitespace-pre-wrap">
      {text}
    </blockquote>
  )
}

function PassageText({ passage, quote }: { passage: Passage; quote: string }) {
  const markRef = useRef<HTMLElement>(null)
  const parts = splitAtQuote(passage.text, quote)

  // Long passages: bring the quoted words into view.
  useEffect(() => {
    markRef.current?.scrollIntoView({ block: 'center' })
  }, [])

  return (
    <div className="space-y-4">
      {!parts && <Quote text={quote} />}
      {/* Shown as stored: filing tables have uneven rows, so drawing columns could misplace numbers. */}
      <p className="leading-relaxed break-words whitespace-pre-wrap">
        {parts ? (
          <>
            {parts.before}
            <mark
              ref={markRef}
              className="rounded-sm bg-yellow-200 text-foreground dark:bg-yellow-500/30"
            >
              {parts.match}
            </mark>
            {parts.after}
          </>
        ) : (
          passage.text
        )}
      </p>
      <a
        href={passage.sourceUrl}
        target="_blank"
        rel="noopener noreferrer"
        className="inline-flex items-center gap-1.5 font-medium underline underline-offset-4"
      >
        Open the filing on SEC.gov
        <ExternalLink className="size-3.5" aria-hidden />
      </a>
    </div>
  )
}
