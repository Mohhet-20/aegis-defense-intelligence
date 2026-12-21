import { describe, expect, it } from 'vitest'
import { monthGrid, shiftMonth, thisMonth, todayIso } from './calendarDates'

describe('calendar dates', () => {
  it('builds whole Monday-first weeks around the month', () => {
    const { weeks, start, end } = monthGrid('2030-03') // 1 March 2030 is a Friday
    expect(start).toBe('2030-02-25')
    expect(end).toBe('2030-03-31')
    expect(weeks).toHaveLength(5)
    expect(weeks[0].map((d) => d.inMonth)).toEqual([false, false, false, false, true, true, true])
    expect(weeks.flat().filter((d) => d.inMonth)).toHaveLength(31)
  })

  it('covers a month that ends mid-week and leap February', () => {
    const { start, end, weeks } = monthGrid('2028-02') // 1 Feb 2028 is a Tuesday, 29 days
    expect(start).toBe('2028-01-31')
    expect(end).toBe('2028-03-05')
    expect(weeks.flat().filter((d) => d.inMonth)).toHaveLength(29)
  })

  it('moves between months across years and reads today locally', () => {
    expect(shiftMonth('2030-01', -1)).toBe('2029-12')
    expect(shiftMonth('2030-12', 1)).toBe('2031-01')
    expect(todayIso(new Date(2030, 2, 9, 23, 30))).toBe('2030-03-09')
    expect(thisMonth(new Date(2030, 2, 9))).toBe('2030-03')
  })
})
