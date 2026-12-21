// @mentions in investigation notes. The server (collaboration_notice_service.mentioned_usernames)
// decides who is notified; these helpers only suggest names while typing and highlight them.

/** The `@partial` word the caret is in, if any: `start` is the index of the "@". */
export function activeMention(text: string, caret: number): { start: number; query: string } | null {
  const before = text.slice(0, caret)
  const m = /(^|[^\w@.])@([A-Za-z0-9_.-]{0,99})$/.exec(before)
  if (!m) return null
  return { start: caret - m[2].length - 1, query: m[2].toLowerCase() }
}

/** Replaces the `@partial` at `start..caret` with `@username ` and returns the new caret. */
export function insertMention(text: string, start: number, caret: number, username: string): { text: string; caret: number } {
  const inserted = `@${username} `
  const rest = text.slice(caret).replace(/^[A-Za-z0-9_.-]*/, '') // drop the rest of a word being replaced
  const next = text.slice(0, start) + inserted + rest.replace(/^ /, '')
  return { text: next, caret: start + inserted.length }
}

export type MentionPart = { text: string; mention: boolean }

/** Splits a note body so mentions of known usernames can be highlighted. Same rules as the server:
 *  not after a word character, "@" or "." (e-mail addresses), trailing "." or "-" is punctuation. */
export function splitMentions(body: string, known: Set<string>): MentionPart[] {
  const parts: MentionPart[] = []
  const re = /(^|[^\w@.])@([A-Za-z0-9_][A-Za-z0-9_.-]{1,99})/g
  let last = 0
  for (let m = re.exec(body); m; m = re.exec(body)) {
    const name = m[2].replace(/[.-]+$/, '')
    if (!known.has(name.toLowerCase())) continue
    const at = m.index + m[1].length
    if (at > last) parts.push({ text: body.slice(last, at), mention: false })
    parts.push({ text: `@${name}`, mention: true })
    last = at + 1 + name.length
  }
  if (last < body.length) parts.push({ text: body.slice(last), mention: false })
  return parts
}
