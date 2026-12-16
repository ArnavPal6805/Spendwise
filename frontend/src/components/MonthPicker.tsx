import { ChevronLeft, ChevronRight } from 'lucide-react'
import { currentMonth, monthLabel, shiftMonth } from '../lib/format'
import { useMoney } from '../auth/AuthContext'

export function MonthPicker({ month, onChange }: { month: string; onChange: (m: string) => void }) {
  const { locale } = useMoney()
  const isCurrent = month >= currentMonth()
  return (
    <div className="month-picker">
      <button className="icon-button ghost" onClick={() => onChange(shiftMonth(month, -1))} aria-label="Previous month"><ChevronLeft size={16} /></button>
      <label>
        <span>{monthLabel(month, locale)}</span>
        <input type="month" aria-label="Choose month" value={month} onChange={e => e.target.value && onChange(e.target.value)} />
      </label>
      <button className="icon-button ghost" onClick={() => onChange(shiftMonth(month, 1))} disabled={isCurrent} aria-label="Next month"><ChevronRight size={16} /></button>
    </div>
  )
}
