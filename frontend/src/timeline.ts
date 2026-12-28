/** Finds times and dates in plain text. Runs in the browser only: the text is never sent anywhere. */
export interface Entry {
  id: number
  source: string
  line: number
  text: string
  /** Minutes after midnight. */
  minutes: number | null
  /** True when "half past nine" could be morning or evening. */
  halfDay: boolean
  /** ISO date, or empty when the text names none. */
  date: string
}

const NUMBERS = ['twelve', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine', 'ten', 'eleven', 'twelve']
const PAST: Record<string, number> = { five: 5, ten: 10, quarter: 15, twenty: 20, 'twenty-five': 25, 'twenty five': 25, half: 30 }
const MONTHS = ['january', 'february', 'march', 'april', 'may', 'june', 'july', 'august', 'september', 'october', 'november', 'december']
const MONTH = MONTHS.map((m) => `${m.slice(0, 3)}(?:${m.slice(3)})?`).join('|')

const hour = (word: string) => (/^\d+$/.test(word) ? Number(word) : NUMBERS.lastIndexOf(word))
const HOUR = `(${NUMBERS.slice(1).join('|')}|1[0-2]|[1-9])`

/** The first time in a sentence. */
export function findTime(sentence: string): { minutes: number; halfDay: boolean } | null {
  const s = sentence.toLowerCase().replace(/[’]/g, "'")
  const evening = /\b(p\.?m\.?|evening|night|afternoon)\b/.test(s)
  const morning = /\b(a\.?m\.?|morning)\b/.test(s)
  const settle = (h: number, m: number) => {
    if (h > 12 || h === 0) return { minutes: h * 60 + m, halfDay: false }
    const base = (h % 12) * 60 + m
    return { minutes: evening && !(h === 12 && /night/.test(s)) ? base + 720 : base, halfDay: !evening && !morning }
  }
  let m = /\b([01]?\d|2[0-3])[:.]([0-5]\d)(?!\d|[.]\d)\b/.exec(s)
  if (m) {
    // "08:15" and "22:04" are 24-hour times, "9:30" may be either.
    if (m[1].length === 2 && !evening) return { minutes: Number(m[1]) * 60 + Number(m[2]), halfDay: false }
    return settle(Number(m[1]), Number(m[2]))
  }
  m = new RegExp(`\\b(quarter|half|twenty[- ]five|twenty|ten|five)(?: minutes)? (past|to) ${HOUR}\\b`).exec(s)
  if (m) {
    const minutes = PAST[m[1]]
    const h = hour(m[3])
    return m[2] === 'past' ? settle(h, minutes) : settle(h === 1 ? 12 : h - 1, 60 - minutes)
  }
  m = new RegExp(`\\b${HOUR}\\s*(?:a\\.?m\\b|p\\.?m\\b|o'clock)`).exec(s)
  if (m) return settle(hour(m[1]), 0)
  if (/\bnoon\b|\bmidday\b/.test(s)) return { minutes: 720, halfDay: false }
  if (/\bmidnight\b/.test(s)) return { minutes: 0, halfDay: false }
  return null
}

const iso = (y: number, m: number, d: number) => {
  const date = new Date(Date.UTC(y, m - 1, d))
  return date.getUTCMonth() === m - 1 && date.getUTCDate() === d ? date.toISOString().slice(0, 10) : ''
}

/** The first full date in a sentence. 03/04/2026 is left out: it is a different day in London and New York. */
export function findDate(sentence: string): string {
  let m = /\b(\d{4})-(\d{2})-(\d{2})\b/.exec(sentence)
  if (m) return iso(+m[1], +m[2], +m[3])
  const month = (name: string) => MONTHS.findIndex((x) => x.startsWith(name.slice(0, 3).toLowerCase())) + 1
  m = new RegExp(`\\b(\\d{1,2})(?:st|nd|rd|th)?\\s+(${MONTH})\\.?,?\\s+(\\d{4})\\b`, 'i').exec(sentence)
  if (m) return iso(+m[3], month(m[2]), +m[1])
  m = new RegExp(`\\b(${MONTH})\\.?\\s+(\\d{1,2})(?:st|nd|rd|th)?,?\\s+(\\d{4})\\b`, 'i').exec(sentence)
  return m ? iso(+m[3], month(m[1]), +m[2]) : ''
}

export function readStatement(source: string, text: string, firstId = 0): Entry[] {
  const found: Entry[] = []
  let date = ''
  text.split(/\r?\n/).forEach((line, i) => {
    for (const sentence of line.match(/(?:[^.!?]|[.](?=\d|\S))+[.!?]*/g) ?? []) {
      date = findDate(sentence) || date // a date holds until the next one
      const time = findTime(sentence)
      if (!time) continue
      found.push({ id: firstId + found.length, source, line: i + 1, text: sentence.trim(), minutes: time.minutes, halfDay: time.halfDay, date })
    }
  })
  return found
}

export const inOrder = (entries: Entry[]) =>
  [...entries].sort((a, b) => a.date.localeCompare(b.date) || (a.minutes ?? 0) - (b.minutes ?? 0) || a.id - b.id)

export const clock = (minutes: number) => `${String(Math.floor(minutes / 60) % 24).padStart(2, '0')}:${String(minutes % 60).padStart(2, '0')}`

/** For Excel and Word. A cell that starts like a formula gets a quote, so it is not run. */
export function asCsv(entries: Entry[]): string {
  const cell = (v: string | number) => `"${String(v).replace(/^([=+\-@])/, "'$1").replace(/"/g, '""')}"`
  return [['Date', 'Time', 'What was said', 'Source', 'Line'], ...entries.map((e) => [e.date, clock(e.minutes ?? 0), e.text, e.source, e.line])]
    .map((row) => row.map(cell).join(',')).join('\r\n')
}
