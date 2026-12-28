import { expect, test } from '@playwright/test'

/** Needs a running stack. Add a person under "People", and pass the code of their link:
 *  E2E_STACK=1 E2E_ACTIVATION=<what stands behind activate#> npx playwright test app */
test.skip(!process.env.E2E_STACK, 'Set E2E_STACK=1 with a running stack')

test('a person works through a whole case', async ({ page }) => {
  test.setTimeout(120_000)
  const problems: string[] = []
  page.on('pageerror', (e) => problems.push(e.message))
  page.on('console', (m) => m.type() === 'error' && !m.text().includes('401') && problems.push(m.text()))

  await page.goto('/app')
  // An administrator makes the account. The device is Chrome's own software security key.
  const devtools = await page.context().newCDPSession(page)
  await devtools.send('WebAuthn.enable')
  await devtools.send('WebAuthn.addVirtualAuthenticator', { options: { protocol: 'ctap2', transport: 'internal', hasResidentKey: true, hasUserVerification: true, isUserVerified: true, automaticPresenceSimulation: true } })
  await page.goto(`/activate#${process.env.E2E_ACTIVATION}`)
  await page.getByLabel('New password').fill('four unrelated words here')
  await page.getByRole('button', { name: 'Continue' }).click()
  await page.getByRole('button', { name: /^Passkey/ }).click()
  await page.getByLabel('I have stored them').check()
  await page.getByRole('button', { name: 'Continue' }).click()

  await page.getByLabel('What do you want to find out?').fill('Who was at the pier?')
  await page.locator('input[type=file]').setInputFiles([
    { name: 'lee.txt', mimeType: 'text/plain', buffer: Buffer.from('Statement of Jordan Lee.\nAt about ten past ten Jordan Lee saw Marcus Hale at Pier 4.') },
    { name: 'hale.txt', mimeType: 'text/plain', buffer: Buffer.from('Statement of Marcus Hale.\nI left at half past nine, says Marcus Hale at Pier 4.') },
    { name: 'tool.exe', mimeType: 'application/octet-stream', buffer: Buffer.from('MZ') },
  ])
  await expect(page.getByRole('alert')).toContainText('tool.exe: this file type cannot be read')
  await page.getByRole('button', { name: 'Start case' }).click()
  await expect(page.getByText('Receive files')).toBeVisible({ timeout: 20_000 })

  await expect(page.getByRole('heading', { name: 'Findings' })).toBeVisible({ timeout: 60_000 })
  await expect(page.getByText('These words were not found in the evidence')).toHaveCount(1)
  await page.getByRole('button', { name: /I left at half past nine/ }).first().click()
  await expect(page.locator('.page mark')).toHaveText('I left at half past nine')

  await page.getByRole('tab', { name: 'Connections' }).click()
  await page.getByRole('button', { name: 'Marcus Hale', exact: true }).click()
  await expect(page.getByText('Backed by an exact quote').first()).toBeVisible()
  await page.screenshot({ path: 'test-results/connections.png', fullPage: true })

  await page.getByRole('button', { name: 'Ask', exact: true }).click()
  await page.getByLabel('Question').fill('Who?')
  await page.getByLabel('Question').press('Enter')
  await expect(page.locator('.assistant').first()).toBeVisible({ timeout: 20_000 })
  await page.screenshot({ path: 'test-results/ask.png' })
  await page.getByRole('button', { name: 'Close', exact: true }).click()

  await page.getByRole('tab', { name: 'What if' }).click()
  await page.getByLabel('What if').last().fill('two vans were there?')
  await page.getByRole('button', { name: 'Test this idea' }).click()
  await expect(page.getByRole('heading', { name: 'The evidence does not settle this' })).toBeVisible({ timeout: 30_000 })
  await page.screenshot({ path: 'test-results/whatif.png' })

  // The session survives a reload, and so does the conversation.
  await page.reload()
  await expect(page.getByRole('heading', { name: 'Findings' })).toBeVisible({ timeout: 20_000 })
  await page.getByRole('button', { name: 'Ask', exact: true }).click()
  await expect(page.locator('.assistant').first()).toBeVisible()

  await page.getByRole('button', { name: 'Delete', exact: true }).click()
  await page.getByRole('button', { name: 'Delete case' }).click()
  await expect(page.getByRole('heading', { name: 'New case' })).toBeVisible({ timeout: 20_000 })
  await page.goto('/account')
  await page.getByRole('button', { name: 'Sign out', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Sign in' })).toBeVisible()
  await page.reload()
  await expect(page.getByRole('heading', { name: 'Sign in' })).toBeVisible()
  expect(problems).toEqual([])
})
