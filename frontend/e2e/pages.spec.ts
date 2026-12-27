import { expect, test } from '@playwright/test'

const PAGES = ['/', '/pricing', '/security', '/law-firms', '/investigators', '/insurance', '/install', '/privacy']

test('every public page has its own title, one main heading, and fits a phone', async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 740 })
  const titles = new Set<string>()
  const problems: string[] = []
  page.on('pageerror', (e) => problems.push(e.message))
  for (const path of PAGES) {
    await page.goto(path)
    await expect(page.getByRole('heading', { level: 1 })).toHaveCount(1)
    titles.add(await page.title())
    expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth), path).toBeLessThanOrEqual(0)
  }
  expect(titles.size).toBe(PAGES.length)
  expect(problems).toEqual([])
})

test('prices follow the number of people', async ({ page }) => {
  await page.goto('/pricing')
  await page.getByLabel('Team for').fill('10')
  await expect(page.getByText('people is $7,080 a year')).toBeVisible()
  await page.getByLabel('Team for').fill('1')
  await expect(page.getByText('people is $2,124 a year')).toBeVisible()
})

test('all links between pages lead somewhere', async ({ page }) => {
  const seen = new Set<string>()
  for (const path of PAGES) {
    await page.goto(path)
    for (const href of await page.locator('a[href^="/"]').evaluateAll((all) => all.map((a) => a.getAttribute('href')!))) seen.add(href)
  }
  for (const href of seen) {
    await page.goto(href)
    await expect(page.getByRole('heading', { name: 'This page does not exist' }), href).toHaveCount(0)
  }
})
