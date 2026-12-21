import { describe, expect, it } from 'vitest'
import { filterQuery } from './savedViewQuery'

describe('filterQuery', () => {
  it('keeps only filters, sorted, without the page number', () => {
    expect(filterQuery('page=3&status=open&q=gate&junk=1', ['q', 'status', 'sort'])).toBe('q=gate&status=open')
    expect(filterQuery('', ['q'])).toBe('')
    expect(filterQuery('sort=due_date%3Aasc', ['sort'])).toBe('sort=due_date%3Aasc')
  })
})
