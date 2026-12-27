/** One source for the pricing page and the structured data that search engines read. */
export const PRICE_PER_PERSON = 59 // US dollars a month, billed yearly
export const TEAM_MIN = 3
export const ENTERPRISE_FROM = 12_000 // US dollars a year

export const PLANS = [
  {
    id: 'community', name: 'Community', price: 'Free', yearly: 0, priceNote: 'for up to 3 people',
    text: 'The full analysis for one person or a very small office.',
  },
  {
    id: 'team', name: 'Team', price: `$${PRICE_PER_PERSON}`, yearly: PRICE_PER_PERSON * 12 * TEAM_MIN,
    priceNote: `per person a month, billed yearly, from ${TEAM_MIN} people`,
    text: 'For offices where several people work on the same case.',
  },
  {
    id: 'enterprise', name: 'Enterprise', price: 'From $12,000', yearly: ENTERPRISE_FROM, priceNote: 'a year',
    text: 'For organisations that must show who opened what, or have no internet on site.',
  },
] as const

type Cell = boolean | string
export const COMPARE: [string, Cell, Cell, Cell][] = [
  ['People', '3', 'As licensed', 'As agreed'],
  ['Every kind of evidence, all checks, no limit on accuracy', true, true, true],
  ['Local AI, so evidence stays in the building', true, true, true],
  ['Passkeys, two-step sign-in and all other security', true, true, true],
  ['Security updates', true, true, true],
  ['Share a case with colleagues', false, true, true],
  ['Report as a Word file, with quotes highlighted', false, true, true],
  ['Activity log that shows later changes', false, false, true],
  ['Package for servers without internet', false, false, true],
  ['Help', 'Public issues', 'E-mail', 'A named contact'],
]

export const FAQ: [string, string][] = [
  ['Do you ever see our evidence?', 'No. You install the software on your own server, and it sends us nothing: no files, no usage numbers, no licence check. If you choose a cloud AI service instead of local AI, the evidence text goes to that service, not to us.'],
  ['Does it need the internet?', 'Not with local AI. The licence is a signed text that your server checks by itself. The Enterprise plan includes a package for servers that have never been online.'],
  ['What happens when a licence ends?', 'Paid features keep working for 30 more days and then pause. Nobody is locked out, no case is deleted, and the free plan continues.'],
  ['Which hardware does local AI need?', 'A server with an NVIDIA graphics card with 8 GB of memory runs the model we tuned. On a laptop with that card, a small case with two documents, a photo and a short video took about 7 minutes.'],
  ['How reliable are the findings?', 'Every quote is looked up in the evidence by ordinary code, so an invented quote is marked as not found. The reasoning around it can still be wrong. In our own test with made-up cases, the local model found 6 of 6 planted contradictions and added 10 weak ones in 12 runs. An earlier run missed one. Treat findings as leads and check them.'],
  ['Can police use it?', 'Talk to your legal department first. In the European Union, AI that judges evidence for law enforcement counts as high-risk and has its own duties. We hold no police or government certificate.'],
]
