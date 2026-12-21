import { describe, expect, it } from 'vitest'
import { activeMention, insertMention, splitMentions } from './mentions'

describe('activeMention', () => {
  it('finds the @word the caret is in', () => {
    expect(activeMention('hello @an', 9)).toEqual({ start: 6, query: 'an' })
    expect(activeMention('@', 1)).toEqual({ start: 0, query: '' })
    expect(activeMention('(@Vi', 4)).toEqual({ start: 1, query: 'vi' })
  })
  it('ignores e-mail addresses and finished words', () => {
    expect(activeMention('mail bob@ex', 11)).toBeNull()
    expect(activeMention('@ana done', 9)).toBeNull()
  })
})

describe('insertMention', () => {
  it('replaces the partial name and puts the caret after it', () => {
    expect(insertMention('ask @an please', 4, 7, 'analyst')).toEqual({ text: 'ask @analyst please', caret: 13 })
    expect(insertMention('@vi', 0, 3, 'viewer')).toEqual({ text: '@viewer ', caret: 8 })
  })
})

describe('splitMentions', () => {
  const known = new Set(['analyst', 'jo.doe'])
  it('marks known usernames only, case-insensitively, without trailing punctuation', () => {
    expect(splitMentions('Thanks @Analyst. Also @nobody and @jo.doe.', known)).toEqual([
      { text: 'Thanks ', mention: false },
      { text: '@Analyst', mention: true },
      { text: '. Also @nobody and ', mention: false },
      { text: '@jo.doe', mention: true },
      { text: '.', mention: false },
    ])
  })
  it('leaves e-mail addresses alone', () => {
    expect(splitMentions('write to x@analyst', known)).toEqual([{ text: 'write to x@analyst', mention: false }])
  })
})
