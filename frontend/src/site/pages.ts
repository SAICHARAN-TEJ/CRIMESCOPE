/** The public pages: address, title, description and structured data. Used by the router and the prerender step. */
import { BRAND, SOURCE_URL } from '@/brand'
import { FAQ, PLANS } from './plans'

export const SITE_URL = (import.meta.env.VITE_SITE_URL || 'https://crimescope-beta.vercel.app').replace(/\/+$/, '')

export interface Page { path: string; title: string; description: string; data?: object[] }

const software = {
  '@context': 'https://schema.org',
  '@type': 'SoftwareApplication',
  name: BRAND,
  applicationCategory: 'BusinessApplication',
  operatingSystem: 'Linux, Windows, macOS (Docker)',
  description: 'Evidence analysis that runs on your own servers and shows the exact words behind every finding.',
  url: `${SITE_URL}/`,
  license: `${SOURCE_URL}/blob/main/LICENSE`,
  offers: PLANS.filter((p) => p.yearly !== undefined).map((p) => ({
    '@type': 'Offer', name: p.name, price: p.yearly, priceCurrency: 'USD', url: `${SITE_URL}/pricing`,
    description: p.priceNote,
  })),
}
const faq = {
  '@context': 'https://schema.org',
  '@type': 'FAQPage',
  mainEntity: FAQ.map(([q, a]) => ({ '@type': 'Question', name: q, acceptedAnswer: { '@type': 'Answer', text: a } })),
}

export const PAGES: Page[] = [
  {
    path: '/',
    title: `${BRAND}: evidence analysis on your own servers`,
    description: 'Reads statements, scans, photos and video, finds contradictions, and shows the exact words behind every finding. Runs on your own servers, even without internet.',
    data: [software],
  },
  {
    path: '/pricing',
    title: `Pricing | ${BRAND}`,
    description: 'Free for up to 3 people. Team and Enterprise add shared cases, Word reports, an activity log and offline installation. Always on your own servers.',
    data: [software, faq],
  },
  {
    path: '/security',
    title: `Security and where your data goes | ${BRAND}`,
    description: 'What is stored, what leaves your server and how to check it yourself. With local AI, the containers that hold evidence have no route to the internet.',
  },
  {
    path: '/law-firms',
    title: `Evidence review for law firms, without sending client files away | ${BRAND}`,
    description: 'Read a new case file faster. Every contradiction and finding comes with the quote and page it rests on, and client files stay on the firm’s own server.',
  },
  {
    path: '/investigators',
    title: `Case analysis for private investigators | ${BRAND}`,
    description: 'Turn statements, photos, logs and video from a job into a timeline, a map of connections and a report your client can check line by line.',
  },
  {
    path: '/insurance',
    title: `Claims investigation: compare statements with the evidence | ${BRAND}`,
    description: 'Place what claimants, witnesses and records say side by side. For fraud and special investigation teams that must keep claim files in-house.',
  },
  {
    path: '/install',
    title: `Install on your own server | ${BRAND}`,
    description: 'Hardware, one command, HTTPS, local AI, backups and updates. What an administrator needs to run it on a Linux server with Docker.',
  },
  {
    path: '/privacy',
    title: `Privacy | ${BRAND}`,
    description: 'This website sets no cookies and has no tracking. The software you install sends us nothing.',
  },
]
export const pageAt = (path: string) => PAGES.find((p) => p.path === (path.replace(/\/+$/, '') || '/'))

const esc = (s: string) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/"/g, '&quot;')

/** The part of <head> that differs from page to page. */
export function headOf(page: Page): string {
  const url = SITE_URL + page.path
  return [
    `<title>${esc(page.title)}</title>`,
    `<meta name="description" content="${esc(page.description)}" />`,
    `<link rel="canonical" href="${url}" />`,
    `<meta property="og:type" content="website" />`,
    `<meta property="og:site_name" content="${BRAND}" />`,
    `<meta property="og:title" content="${esc(page.title)}" />`,
    `<meta property="og:description" content="${esc(page.description)}" />`,
    `<meta property="og:url" content="${url}" />`,
    `<meta property="og:image" content="${SITE_URL}/og.png" />`,
    `<meta property="og:image:width" content="1200" />`,
    `<meta property="og:image:height" content="630" />`,
    `<meta property="og:image:alt" content="A witness statement with one sentence highlighted" />`,
    `<meta name="twitter:card" content="summary_large_image" />`,
    ...(page.data ?? []).map((d) => `<script type="application/ld+json">${JSON.stringify(d).replace(/</g, '\\u003c')}</script>`),
  ].join('\n  ')
}
