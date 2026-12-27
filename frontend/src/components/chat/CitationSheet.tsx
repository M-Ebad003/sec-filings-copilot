import { CitedPassage } from '@/components/chat/CitedPassage'
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from '@/components/ui/sheet'
import { filingName, formatFilingDate, type Citation } from '@/lib/citations'

type CitationSheetProps = {
  citation: Citation
  open: boolean
  onOpenChange: (open: boolean) => void
}

/** Side panel that shows the filing passage behind one citation. */
export function CitationSheet({ citation, open, onOpenChange }: CitationSheetProps) {
  const details = [`Filed ${formatFilingDate(citation.filingDate)}`]
  if (citation.page) details.push(`Page ${citation.page}`)
  if (citation.section) details.push(citation.section)

  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent className="gap-0 data-[side=right]:w-full data-[side=right]:sm:max-w-xl">
        <SheetHeader className="border-b pr-12">
          <SheetTitle>
            [{citation.index}] {citation.companyName ?? citation.ticker} · {filingName(citation)}
          </SheetTitle>
          <SheetDescription>{details.join(' · ')}</SheetDescription>
        </SheetHeader>
        <div className="min-h-0 flex-1 overflow-y-auto p-4">
          {/* Keyed by citation, not passage: two can quote one passage, and each must scroll to its own. */}
          <CitedPassage key={citation.index} citation={citation} />
        </div>
      </SheetContent>
    </Sheet>
  )
}
