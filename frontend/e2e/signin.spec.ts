import { expect, test, type Page } from '@playwright/test'

/** The steps of signing in, against a simulated API. The rules themselves are tested in the backend. */
const token = `x.${Buffer.from(JSON.stringify({ sub: 'ana', is_admin: false })).toString('base64url')}.x`
const step = (more: object) => ({ next: 'done', access_token: '', ticket: '', ways: [], recovery_codes: [], ...more })
const CODES = ['AAAA-BBBB-CCCC-DDDD-EEEE-FFFF']

async function api(page: Page, answers: Record<string, unknown>) {
  const sent: Record<string, any> = {}
  await page.route('**/api/v1/**', async (route) => {
    const path = new URL(route.request().url()).pathname.replace('/api/v1', '')
    if (route.request().method() === 'POST') sent[path] = route.request().postDataJSON()
    if (path === '/auth/config') return route.fulfill({ json: { signup: true, mail: true, two_step_required: true, passkeys: false, min_password: 12 } })
    if (path === '/analysis') return route.fulfill({ json: { cases: [] } })
    const answer = answers[path] as any
    if (answer === undefined) return route.fulfill({ status: 401, json: { detail: 'Not signed in' } })
    return route.fulfill(typeof answer === 'function' ? answer() : { json: answer })
  })
  return sent
}

test('password, then the code of the app', async ({ page }) => {
  let tries = 0
  const sent = await api(page, {
    '/auth/token': step({ next: 'second_step', ticket: 't'.repeat(43), ways: ['app', 'recovery'] }),
    '/auth/second-step/app': () => (tries++ ? { json: step({ access_token: token }) } : { status: 401, json: { detail: 'This code is wrong or no longer valid' } }),
  })
  await page.goto('/app')
  await page.getByLabel('Username or e-mail').fill('ana')
  await page.getByLabel('Password', { exact: true }).fill('four unrelated words here')
  await page.getByRole('button', { name: 'Sign in', exact: true }).click()
  const code = page.getByLabel('Six-digit code')
  await expect(code).toBeFocused()
  await code.fill('111111')
  await page.getByRole('button', { name: 'Continue' }).click()
  await expect(page.getByRole('alert')).toHaveText('This code is wrong or no longer valid')
  await expect(code).toHaveValue('')
  await code.fill('222222')
  await page.getByRole('button', { name: 'Continue' }).click()
  await expect(page.getByRole('heading', { name: 'New case' })).toBeVisible()
  expect(sent['/auth/second-step/app']).toEqual({ ticket: 't'.repeat(43), code: '222222' })
})

test('sign-up: address, code, name, second step, recovery codes', async ({ page }) => {
  const sent = await api(page, {
    '/auth/signup': { request: 'r'.repeat(32) }, '/auth/signup/verify': { ticket: 's'.repeat(43) },
    '/auth/signup/finish': step({ next: 'set_up', ticket: 'u'.repeat(43) }),
    '/account/app/start': { setup: 'a'.repeat(43), secret: 'ABCDEFGH', picture: 'data:image/svg+xml;base64,PHN2Zy8+' },
    '/account/app/confirm': step({ access_token: token, recovery_codes: CODES }),
  })
  await page.goto('/app')
  await page.getByRole('button', { name: 'Create an account' }).click()
  await page.getByLabel('E-mail').fill('ana@example.com')
  await page.getByRole('button', { name: 'Send the code' }).click()
  await page.getByLabel('Six-digit code').fill('123456')
  await page.getByRole('button', { name: 'Continue' }).click()
  await page.getByLabel('Username').fill('Ana')
  await page.getByLabel('New password').fill('four unrelated words here')
  await page.getByRole('button', { name: 'Continue' }).click()
  await page.getByRole('button', { name: /^Authenticator app/ }).click()
  await page.getByLabel('Six-digit code').fill('654321')
  await page.screenshot({ path: 'test-results/set-up.png' })
  await page.getByRole('button', { name: 'Confirm' }).click()
  await expect(page.getByText(CODES[0])).toBeVisible()
  await expect(page.getByRole('button', { name: 'Continue' })).toBeDisabled()
  await page.screenshot({ path: 'test-results/codes.png' })
  await page.getByLabel('I have stored them').check()
  await page.getByRole('button', { name: 'Continue' }).click()
  await expect(page.getByRole('heading', { name: 'New case' })).toBeVisible()
  expect(sent['/auth/signup/finish'].username).toBe('ana')
})

test('an activation link does not leave its code in the address bar', async ({ page }) => {
  const sent = await api(page, { '/auth/activate': step({ next: 'set_up', ticket: 'u'.repeat(43) }) })
  await page.goto(`/activate#${'c'.repeat(43)}`)
  await expect(page.getByRole('heading', { name: 'Choose your password' })).toBeVisible()
  expect(page.url()).not.toContain('c'.repeat(43))
  await page.getByLabel('New password').fill('four unrelated words here')
  await page.getByRole('button', { name: 'Continue' }).click()
  await expect(page.getByRole('heading', { name: 'Add a second step' })).toBeVisible()
  expect(sent['/auth/activate'].ticket).toBe('c'.repeat(43))
})

test('a sensitive change asks to sign in again and then goes on', async ({ page }) => {
  let recent = false
  await api(page, {
    '/auth/refresh': step({ access_token: token }),
    '/account': { username: 'ana', email: 'ana@example.com', app: true, passkeys: [], codes_left: 2, sessions: [{ id: 'x', seen: 1, ip: '10.0.0.1', device: 'Mozilla Windows Chrome/1', how: 'app', here: true }] },
    '/account/recovery-codes': () => (recent ? { json: { recovery_codes: CODES } } : { status: 403, json: { detail: { code: 'sign_in_again', message: 'Sign in again' } } }),
    '/auth/token': () => { recent = true; return { json: step({ access_token: token }) } },
  })
  await page.goto('/account')
  await expect(page.getByText('Chrome on Windows')).toBeVisible()
  await page.screenshot({ path: 'test-results/account.png', fullPage: true })
  await page.getByRole('button', { name: 'Make new ones' }).click()
  const dialog = page.getByRole('dialog', { name: 'Confirm it is you' })
  await dialog.getByLabel('Password', { exact: true }).fill('four unrelated words here')
  await dialog.getByRole('button', { name: 'Continue' }).click()
  await expect(page.getByText(CODES[0])).toBeVisible()
})
