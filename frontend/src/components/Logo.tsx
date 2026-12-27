import { FileText } from 'lucide-react'

export function Logo() {
  return (
    <div className="flex items-center gap-2.5">
      <span className="flex size-8 items-center justify-center rounded-lg bg-primary text-primary-foreground">
        <FileText className="size-4" aria-hidden />
      </span>
      <div className="flex flex-col leading-none">
        <span className="text-sm font-semibold tracking-tight">Document Copilot</span>
        <span className="text-xs text-muted-foreground">SEC filing assistant</span>
      </div>
    </div>
  )
}
