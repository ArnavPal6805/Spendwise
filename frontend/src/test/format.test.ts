import { describe, expect, it } from 'vitest'
import { buildQuery } from '../lib/api'
import { currentMonth, daysUntil, formatMoney, monthEnd, shiftMonth } from '../lib/format'

describe('formatMoney', () => {
  it('uses the user currency and locale', () => {
    expect(formatMoney(150000, { currency: 'INR', locale: 'en-IN' })).toBe('₹1,50,000')
    expect(formatMoney(1234.5, { currency: 'USD', locale: 'en-US', decimals: true })).toBe('$1,234.50')
  })
  it('falls back gracefully for unknown currencies', () => {
    expect(formatMoney(10, { currency: 'XXXX', locale: 'en-US' })).toBe('XXXX 10')
  })
})

describe('month helpers', () => {
  it('shifts across year boundaries', () => {
    expect(shiftMonth('2026-01', -1)).toBe('2025-12')
    expect(shiftMonth('2026-12', 1)).toBe('2027-01')
  })
  it('finds the last day of a month', () => {
    expect(monthEnd('2028-02')).toBe('2028-02-29')
    expect(monthEnd('2026-04')).toBe('2026-04-30')
  })
  it('formats the current month and counts days', () => {
    const today = new Date(2026, 9, 5)
    expect(currentMonth(today)).toBe('2026-10')
    expect(daysUntil('2026-10-12', today)).toBe(7)
  })
})

describe('buildQuery', () => {
  it('drops empty values', () => {
    expect(buildQuery({ a: 1, b: '', c: undefined, d: null, e: false })).toBe('?a=1&e=false')
    expect(buildQuery({})).toBe('')
  })
})
