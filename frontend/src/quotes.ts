/** Finds quoted words in the evidence, tolerating other spacing, quote marks and dashes. */
import type { Section } from '@/types'

const LOOSE: [RegExp, string][] = [
  [/["“”]/g, '["“”]'],
  [/['‘’]/g, "['‘’]"],
  [/[-–—]/g, '[-–—]'],
]

export function quotePattern(quote: string): RegExp | null {
  const words = quote.trim().replace(/^["“'‘]+|["”'’.]+$/g, '').split(/\s+/).filter(Boolean)
  if (!words.length) return null
  const source = words
    .map((w) => {
      let escaped = w.replace(/[.*+?^${}()|[\]\\/]/g, '\\$&')
      for (const [from, to] of LOOSE) escaped = escaped.replace(from, to)
      return escaped
    })
    .join('\\s+')
  return new RegExp(source, 'i')
}

/** Index of the section with the quote. The named source is tried first. */
export function findQuote(sections: Section[], quote: string, source = ''): number {
  const pattern = quotePattern(quote)
  if (!pattern) return -1
  const label = source.replace(/^\[?Source:\s*|\]$/gi, '').trim().toLowerCase()
  const named = sections.findIndex((s) => label && s.source.toLowerCase() === label && pattern.test(s.text))
  return named >= 0 ? named : sections.findIndex((s) => pattern.test(s.text))
}

/** The text split into [before, quoted words, after]. */
export function splitAtQuote(text: string, quote: string): [string, string, string] {
  const match = quote ? quotePattern(quote)?.exec(text) : null
  if (!match) return [text, '', '']
  const end = match.index + match[0].length
  return [text.slice(0, match.index), match[0], text.slice(end)]
}
