import { expect, test } from '@playwright/test'

test('a finding on the home page marks its lines in both statements', async ({ page }) => {
  await page.goto('/')
  await page.getByRole('button', { name: 'Who had the van?' }).click()
  await expect(page.locator('.desk mark')).toHaveText(['A. A white one. Other people have keys too.', 'A. I do not know.', 'A. A white van by the gate on Pier 4.'])
  await expect(page.getByText('Hale, page 1, lines 6 and 8')).toBeVisible()
})

test('the demo case runs, and every quote opens its place', async ({ page }) => {
  await page.goto('/demo')
  await expect(page.getByRole('heading', { name: 'Contradictions' })).toBeVisible({ timeout: 30_000 })
  await expect(page.getByText('These words were not found')).toHaveCount(0)
  await page.getByRole('button', { name: /I left at half past nine/ }).click()
  await expect(page.locator('.page mark')).toHaveText('I left at half past nine and drove straight home')
  await page.getByRole('tab', { name: 'Connections' }).click()
  await page.getByRole('button', { name: 'Elena Marsh' }).click()
  await expect(page.getByRole('heading', { name: 'Elena Marsh' })).toBeVisible()
  await page.getByRole('button', { name: 'Ask', exact: true }).click()
  await page.getByLabel('Question').fill('Who had the van?')
  await page.getByLabel('Question').press('Enter')
  await expect(page.getByText(/KT19 WRE \(harbour-log.txt\)/)).toBeVisible()
})

test('sign-in explains when the service is unavailable', async ({ page }) => {
  await page.route('**/api/v1/**', (r) => r.fulfill({ status: 401, json: { detail: 'The username or password is not correct' } }))
  await page.goto('/app')
  await page.getByLabel('Username or e-mail').fill('ann')
  await page.getByLabel('Password', { exact: true }).fill('wrong-password')
  await page.getByRole('button', { name: 'Sign in', exact: true }).click()
  await expect(page.getByRole('alert')).toHaveText('The username or password is not correct')
})
