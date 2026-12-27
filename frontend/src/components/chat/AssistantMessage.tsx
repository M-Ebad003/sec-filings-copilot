import { useState } from 'react'

import { AnswerMarkdown } from '@/components/chat/AnswerMarkdown'
import { CitationSheet } from '@/components/chat/CitationSheet'
import { Button } from '@/components/ui/button'
import { messageText, type ChatMessage } from '@/lib/chat'
import { citationLabel, messageCitations, type Citation } from '@/lib/citations'

type AssistantMessageProps = {
  message: ChatMessage
  /** True while this answer's words are still arriving. */
  isStreaming: boolean
}

export function AssistantMessage({ message, isStreaming }: AssistantMessageProps) {
  // Kept after closing, so the panel still has content while it slides out.
  const [citation, setCitation] = useState<Citation | null>(null)
  const [isOpen, setIsOpen] = useState(false)
  const citations = messageCitations(message)

  function openCitation(index: number) {
    const next = citations.find((item) => item.index === index)
    if (!next) return
    setCitation(next)
    setIsOpen(true)
  }

  return (
    <div className="min-w-0 space-y-3">
      <span className="sr-only">Assistant: </span>
      <AnswerMarkdown
        text={messageText(message)}
        citations={citations}
        onOpenCitation={openCitation}
      />

      {!isStreaming && citations.length > 0 && (
        <ul aria-label="Sources" className="flex flex-wrap gap-1.5">
          {citations.map((item) => (
            <li key={item.index} className="max-w-full">
              <Button
                variant="outline"
                size="sm"
                className="max-w-full"
                onClick={() => openCitation(item.index)}
              >
                <span className="text-muted-foreground tabular-nums">{item.index}</span>
                <span className="truncate">{citationLabel(item)}</span>
              </Button>
            </li>
          ))}
        </ul>
      )}

      {!isStreaming && citations.length === 0 && (
        <p className="rounded-lg border border-dashed px-3 py-2 text-xs text-muted-foreground">
          No filing passage backs this answer. The filings loaded so far may not cover it.
        </p>
      )}

      {citation && <CitationSheet citation={citation} open={isOpen} onOpenChange={setIsOpen} />}
    </div>
  )
}
