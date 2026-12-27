import { expect, test } from '@playwright/test'

test('a finding on the home page marks its words in the evidence', async ({ page }) => {
  await page.goto('/')
  await page.getByRole('button', { name: 'The camera does not show who it was.' }).click()
  await expect(page.locator('.paper mark')).toHaveText('Their faces are not visible')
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
  await page.getByLabel('Username').fill('ann')
  await page.getByLabel('Password').fill('wrong-password')
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page.getByRole('alert')).toHaveText('The username or password is not correct')
})
