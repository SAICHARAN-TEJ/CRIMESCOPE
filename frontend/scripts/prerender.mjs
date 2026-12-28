/** Writes each public page as finished HTML, plus sitemap.xml, robots.txt, llms.txt and the settings for Cloudflare Pages. Runs after both vite builds. */
import { mkdir, readFile, rename, rm, writeFile } from 'node:fs/promises'
import { BRAND, GUIDES, headOf, PAGES, render, SITE_URL } from '../dist-server/entry-server.js'

const manifest = JSON.parse(await readFile('dist/.vite/ssr-manifest.json', 'utf8'))
const shell = await readFile('dist/index.html', 'utf8')
const fill = (head, body, noindex) => {
  const page = shell
    .replace(/<title>.*<\/title>/, () => (noindex ? '<meta name="robots" content="noindex" />\n  ' : '') + head)
    .replace(/\s*<meta name="description"[^>]*>/, '')
    .replace('<div id="app"></div>', () => `<div id="app">${body}</div>`)
  if (page === shell) throw new Error('index.html no longer has the parts to fill in')
  return page
}
const styles = (modules) =>
  [...new Set(modules.flatMap((m) => manifest[m] ?? []))]
    .filter((f) => f.endsWith('.css'))
    .map((f) => `\n  <link rel="stylesheet" href="${f}" />`).join('')

await mkdir('dist/guides', { recursive: true })
for (const page of PAGES) {
  const { html, modules } = await render(page.path)
  if (html.length < 2000) throw new Error(`${page.path} is nearly empty`)
  await writeFile(`dist/${page.path === '/' ? 'home' : page.path.slice(1)}.html`, fill(headOf(page) + styles(modules), html))
}
const missing = await render('/no-such-page')
await writeFile('dist/404.html', fill('<title>Page not found</title>' + styles(missing.modules), missing.html, true))
// The app and the demo have no content of their own to find.
await writeFile('dist/shell.html', shell.replace('</title>', '</title>\n  <meta name="robots" content="noindex" />'))
await rename('dist/home.html', 'dist/index.html')

// Only a date that means something: Google ignores dates that change with every build.
const changed = (path) => {
  const guide = GUIDES.find((g) => g.path === path)
  return guide ? `<lastmod>${guide.changed}</lastmod>` : ''
}
await writeFile('dist/sitemap.xml', `<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
${PAGES.map((p) => `  <url><loc>${SITE_URL}${p.path}</loc>${changed(p.path)}</url>`).join('\n')}
</urlset>
`)
await writeFile('dist/robots.txt', `User-agent: *\nAllow: /\n\nSitemap: ${SITE_URL}/sitemap.xml\n`)
// A plain list of the pages for AI tools that look for one. Search engines do not need it.
await writeFile('dist/llms.txt', `# ${BRAND}\n\n> ${PAGES[0].description}\n\n## Pages\n\n${PAGES.map((p) => `- [${p.title}](${SITE_URL}${p.path}): ${p.description}`).join('\n')}\n`)
// The website needs no server, so the browser may only talk to this address.
await writeFile('dist/_headers', `/*
  Content-Security-Policy: default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'
  X-Content-Type-Options: nosniff
  Referrer-Policy: no-referrer
  Permissions-Policy: camera=(), microphone=(), geolocation=()
/assets/*
  Cache-Control: public, max-age=31536000, immutable
`)
await writeFile('dist/_redirects', `/demo /shell 200
/demo/* /shell 200
/app /install 302
/app/* /install 302
`)
await rm('dist-server', { recursive: true })
await rm('dist/.vite', { recursive: true })
console.log(`${PAGES.length} pages written`)
