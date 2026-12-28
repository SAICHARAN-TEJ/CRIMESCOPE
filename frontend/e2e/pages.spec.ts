import { expect, test } from '@playwright/test'

const PAGES = ['/', '/test-results', '/pricing', '/security', '/law-firms', '/investigators', '/insurance', '/timeline-maker', '/guides',
  '/guides/ai-attorney-client-privilege', '/guides/compare-witness-statements', '/guides/case-chronology', '/guides/prior-inconsistent-statement', '/install', '/privacy']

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

test('the timeline maker orders times from several texts and sends nothing', async ({ page, context }) => {
  await page.goto('/timeline-maker')
  await expect(page.getByRole('button', { name: 'Fill in an example' })).toBeVisible()
  await context.setOffline(true)
  await page.getByRole('button', { name: 'Fill in an example' }).click()
  await expect(page.locator('.out .time')).toHaveText(['21:28', '22:04', '22:10', '22:26', '22:26'])
  await expect(page.locator('.out .day')).toHaveText('14 March 2026')
  await expect(page.getByText('Lee, line 1')).toBeVisible()
  await page.getByLabel('Text of Lee').fill('I left at half past nine.')
  await expect(page.locator('.out .time').first()).toHaveText('09:30')
  await page.getByRole('button', { name: /Morning or evening/ }).click()
  await expect(page.locator('.out .time').first()).toHaveText('21:30')
  const [file] = await Promise.all([page.waitForEvent('download'), page.getByRole('button', { name: 'Save for Excel or Word' }).click()])
  expect(file.suggestedFilename()).toBe('timeline.csv')
})

test('times and dates are understood the way people write them', async ({ page }) => {
  await page.goto('/timeline-maker')
  const box = page.getByLabel('Text of Statement 1')
  const cases: [string, string | null][] = [
    ['At 22:04 it left.', '22:04'], ['At 9.30 pm.', '21:30'], ['At 9:30 in the morning.', '09:30'], ['A quarter to one at night.', '00:45'],
    ['Five past twelve in the afternoon.', '12:05'], ['Around noon.', '12:00'], ['At midnight.', '00:00'], ['At 7 p.m. sharp.', '19:00'],
    ['Route 12, bus 4417.', null], ['I am 42.', null],
  ]
  for (const [text, time] of cases) {
    await box.fill(text)
    if (time) await expect(page.locator('.out .time'), text).toHaveText(time)
    else await expect(page.locator('.out .time'), text).toHaveCount(0)
  }
})

test('without a PayPal link, the pricing page offers contact instead of a dead button', async ({ page }) => {
  test.skip(!!process.env.VITE_PAYPAL_LINK, 'this build takes payments')
  await page.goto('/pricing')
  await expect(page.getByRole('link', { name: 'Ask for a licence' })).toHaveAttribute('href', /^(mailto:|https:\/\/github\.com\/)/)
  await expect(page.getByText('PayPal')).toHaveCount(0)
})
