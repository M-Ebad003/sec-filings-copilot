import type { FormEvent, KeyboardEvent } from 'react'
import { ArrowUp, Square } from 'lucide-react'

import { Button } from '@/components/ui/button'
import { Textarea } from '@/components/ui/textarea'
import { MAX_MESSAGE_CHARS } from '@/lib/chat'

type ChatInputProps = {
  value: string
  onChange: (value: string) => void
  onSend: (text: string) => void
  /** True while a reply is on its way; Send is replaced by Stop when `onStop` is given. */
  isBusy: boolean
  onStop?: () => void
}

/** Controlled, so the page decides when to clear it (e.g. keep the text if sending fails). */
export function ChatInput({ value, onChange, onSend, isBusy, onStop }: ChatInputProps) {
  const text = value.trim()
  const canSend = text !== '' && !isBusy

  function submit(event?: FormEvent) {
    event?.preventDefault()
    if (canSend) onSend(text)
  }

  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    // Enter sends, Shift+Enter adds a line; skip while an IME is composing a character.
    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault()
      submit()
    }
  }

  return (
    <form onSubmit={submit} className="mx-auto w-full max-w-3xl px-4 pb-4">
      <div className="flex items-end gap-2 rounded-2xl border bg-background p-2 shadow-xs focus-within:ring-3 focus-within:ring-ring/50">
        <label htmlFor="chat-input" className="sr-only">
          Message
        </label>
        <Textarea
          id="chat-input"
          value={value}
          onChange={(event) => onChange(event.target.value)}
          onKeyDown={handleKeyDown}
          placeholder="Ask about SEC filings…"
          maxLength={MAX_MESSAGE_CHARS}
          rows={1}
          className="max-h-48 min-h-10 resize-none border-0 bg-transparent shadow-none focus-visible:ring-0 dark:bg-transparent"
        />
        {isBusy && onStop ? (
          <Button
            type="button"
            size="icon"
            className="rounded-full"
            onClick={onStop}
            aria-label="Stop answering"
          >
            <Square className="fill-current" aria-hidden />
          </Button>
        ) : (
          <Button
            type="submit"
            size="icon"
            className="rounded-full"
            disabled={!canSend}
            aria-label="Send message"
          >
            <ArrowUp aria-hidden />
          </Button>
        )}
      </div>
    </form>
  )
}
