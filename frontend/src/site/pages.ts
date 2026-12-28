/** The public pages: address, title, description and structured data. Used by the router and the prerender step. */
import { BRAND, SOURCE_URL } from '@/brand'
import { FAQ, PLANS, PRICE_PER_PERSON } from './plans'

export const SITE_URL = (import.meta.env.VITE_SITE_URL || 'https://markedline.pages.dev').replace(/\/+$/, '')

export interface Page { path: string; title: string; description: string; data?: object[] }

/** Articles. "changed" is the day somebody last checked them, not the day of the build. */
export const GUIDES = [
  {
    path: '/guides/ai-attorney-client-privilege', changed: '2026-12-28',
    heading: 'Does using AI waive attorney-client privilege?',
    title: 'United States v. Heppner: does AI waive privilege?',
    description: 'What Heppner decided in February 2026, why Warner and Morgan went the other way, what ABA Opinion 512 asks for, and five questions before you use AI.',
  },
  {
    path: '/guides/prior-inconsistent-statement', changed: '2026-12-28',
    heading: 'How to impeach a witness with a prior inconsistent statement',
    title: 'How to impeach a witness: prior inconsistent statements',
    description: 'Three steps with an example, what Rule 613(b) asks for, and what changed on 1 December 2026: earlier statements no longer need an oath to count as proof.',
  },
  {
    path: '/guides/compare-witness-statements', changed: '2026-12-28',
    heading: 'How to compare witness statements',
    title: 'How to compare witness statements, step by step',
    description: 'Number the lines, split statements into claims, compare by question, and tell a real contradiction from a gap, an estimate or a mix-up.',
  },
  {
    path: '/guides/case-chronology', changed: '2026-12-28',
    heading: 'How to build a case chronology',
    title: 'How to build a case chronology, with a free template',
    description: 'A free template for Excel, the five columns you need, six rules that make a chronology hold up, an example, and when a spreadsheet is enough.',
  },
]

const maker = { '@type': 'Organization', '@id': `${SITE_URL}/#maker`, name: BRAND, url: `${SITE_URL}/`, logo: `${SITE_URL}/logo.png`, sameAs: [SOURCE_URL] }
const software = {
  '@context': 'https://schema.org',
  '@type': 'SoftwareApplication',
  name: BRAND,
  applicationCategory: 'BusinessApplication',
  operatingSystem: 'Linux, Windows, macOS (Docker)',
  description: 'Evidence analysis software that runs on your own server, finds where accounts differ and shows the line behind every finding.',
  url: `${SITE_URL}/`,
  image: `${SITE_URL}/og.png`,
  publisher: maker,
  license: `${SOURCE_URL}/blob/main/LICENSE`,
  offers: PLANS.filter((p) => p.yearly !== undefined).map((p) => ({
    '@type': 'Offer', name: p.name, price: p.yearly, priceCurrency: 'USD', url: `${SITE_URL}/pricing`,
    description: p.priceNote,
  })),
}
const crumbs = (...steps: [string, string][]) => ({
  '@context': 'https://schema.org',
  '@type': 'BreadcrumbList',
  itemListElement: steps.map(([name, path], i) => ({ '@type': 'ListItem', position: i + 1, name, item: SITE_URL + path })),
})
const website = { '@context': 'https://schema.org', '@type': 'WebSite', name: BRAND, url: `${SITE_URL}/`, publisher: maker }
const faq = {
  '@context': 'https://schema.org',
  '@type': 'FAQPage',
  mainEntity: FAQ.map(([q, a]) => ({ '@type': 'Question', name: q, acceptedAnswer: { '@type': 'Answer', text: a } })),
}

export const PAGES: Page[] = [
  {
    path: '/',
    title: `${BRAND}: evidence analysis software for your own server`,
    description: 'Reads statements, scans, photos and video, finds where accounts differ, builds the timeline, and shows the line behind every finding. Free for 3 people.',
    data: [website, software],
  },
  {
    path: '/test-results',
    title: `How accurate is ${BRAND}? Test results`,
    description: 'It found 6 of 6 planted contradictions, and listed 10 weak ones in 12 runs. All results, also for speech and speed, with the scripts to repeat them.',
  },
  {
    path: '/pricing',
    title: `Pricing: free for 3 people, then $${PRICE_PER_PERSON} each | ${BRAND}`,
    description: 'Free for up to 3 people. Team and Enterprise add shared cases, Word reports, an activity log and offline installation. Always on your own servers.',
    data: [software, faq],
  },
  {
    path: '/security',
    title: `Security: where your evidence goes | ${BRAND}`,
    description: 'What is stored, what leaves your server and how to check it yourself. Passkeys, two-step sign-in, and with local AI no route to the internet.',
  },
  {
    path: '/law-firms',
    title: `Evidence review for law firms, on your own server | ${BRAND}`,
    description: 'Know where a new case file contradicts itself, with the quote and page. Client files stay on the firm’s own server, also for the AI.',
  },
  {
    path: '/investigators',
    title: `Private investigator software for evidence | ${BRAND}`,
    description: 'Turn statements, photos, logs and video from a job into a timeline, a map of connections and a report your client can check line by line.',
  },
  {
    path: '/insurance',
    title: `Claims investigation software for your own server | ${BRAND}`,
    description: 'Place what claimants, witnesses and records say side by side. For fraud and special investigation teams that must keep claim files in-house.',
  },
  {
    path: '/timeline-maker',
    title: 'Free legal timeline software, no upload or sign-up',
    description: 'Paste statements and logs and get one case timeline with the source of every line. Runs in your browser, sends nothing, saves for Excel or Word.',
    data: [{
      '@context': 'https://schema.org', '@type': 'WebApplication', name: 'Legal timeline maker', url: `${SITE_URL}/timeline-maker`,
      applicationCategory: 'BusinessApplication', operatingSystem: 'Any browser', publisher: maker,
      offers: { '@type': 'Offer', price: 0, priceCurrency: 'USD' },
    }],
  },
  {
    path: '/guides',
    title: `Guides for people who work with evidence | ${BRAND}`,
    description: 'How to compare witness statements, impeach with an earlier statement, build a case chronology, and use AI without giving up confidentiality.',
  },
  ...GUIDES.map((g) => ({
    path: g.path, title: g.title, description: g.description,
    data: [
      { '@context': 'https://schema.org', '@type': 'Article', headline: g.heading, description: g.description, datePublished: '2026-12-28', dateModified: g.changed,
        image: `${SITE_URL}/og.png`, author: maker, publisher: maker, mainEntityOfPage: SITE_URL + g.path },
      crumbs(['Guides', '/guides'], [g.heading, g.path]),
    ],
  })),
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
  const google = import.meta.env.VITE_GOOGLE_SITE_VERIFICATION
  const bing = import.meta.env.VITE_BING_SITE_VERIFICATION
  return [
    ...(google && page.path === '/' ? [`<meta name="google-site-verification" content="${esc(google)}" />`] : []),
    ...(bing && page.path === '/' ? [`<meta name="msvalidate.01" content="${esc(bing)}" />`] : []),
    `<title>${esc(page.title)}</title>`,
    `<meta name="description" content="${esc(page.description)}" />`,
    `<link rel="canonical" href="${url}" />`,
    `<meta property="og:type" content="${GUIDES.some((g) => g.path === page.path) ? 'article' : 'website'}" />`,
    `<meta property="og:site_name" content="${BRAND}" />`,
    `<meta property="og:title" content="${esc(page.title)}" />`,
    `<meta property="og:description" content="${esc(page.description)}" />`,
    `<meta property="og:url" content="${url}" />`,
    `<meta property="og:image" content="${SITE_URL}/og.png" />`,
    `<meta property="og:image:width" content="1200" />`,
    `<meta property="og:image:height" content="630" />`,
    `<meta property="og:image:alt" content="Two witness statements with the lines that differ highlighted" />`,
    `<meta name="twitter:card" content="summary_large_image" />`,
    ...(page.data ?? []).map((d) => `<script type="application/ld+json">${JSON.stringify(d).replace(/</g, '\\u003c')}</script>`),
  ].join('\n  ')
}
