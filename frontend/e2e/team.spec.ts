import { expect, test, type Page } from '@playwright/test'

/** The team screens against a simulated API, so no server is needed. */
const token = (admin: boolean) =>
  `x.${Buffer.from(JSON.stringify({ sub: 'ana', is_admin: admin })).toString('base64url')}.x`

async function api(page: Page, features: string[]) {
  const people = [{ username: 'ana', is_admin: true, cases: 1, two_step: true }, { username: 'ben', is_admin: false, cases: 4, two_step: true }]
  const shared: string[] = []
  const calls: string[] = []
  await page.route('**/api/v1/**', async (route) => {
    const request = route.request()
    const path = new URL(request.url()).pathname.replace('/api/v1', '')
    const call = `${request.method()} ${path}`
    if (request.method() !== 'GET') calls.push(call)
    const reply = (json: unknown, status = 200) => route.fulfill({ status, json })
    if (path === '/auth/refresh') return reply({ next: 'done', access_token: token(true), ticket: '', ways: [], recovery_codes: [] })
    if (call === 'GET /analysis') return reply({ cases: [{ job_id: 'c1', owner: 'ana', status: 'completed', question: 'Who was there?', files: [], created_at: '2026-12-01T10:00:00Z' }] })
    if (call === 'GET /analysis/c1') return reply({ job_id: 'c1', owner: 'ana', mine: true, shared_with: [...shared], status: 'completed', question: 'Who was there?', files: [], error: null, conversation: null, result: { evidence: [], entities: [], relationships: [], perspectives: [], contradictions: [], warnings: [], stages: [], report: { question: '', summary: 'Two accounts differ.', timeline: [], key_findings: [], evidence_gaps: [], recommended_actions: [] } } })
    if (call === 'POST /analysis/c1/share') {
      const name = request.postDataJSON().username
      if (name !== 'ben') return reply({ detail: 'There is no such person' }, 404)
      shared.push(name)
      return route.fulfill({ status: 204 })
    }
    if (call === 'DELETE /analysis/c1/share/ben') return route.fulfill({ status: 204 })
    if (path === '/analysis/c1/report.docx') return features.includes('export') ? route.fulfill({ body: 'word' }) : reply({ detail: 'Word reports are part of the Team plan' }, 402)
    if (path === '/auth/config') return reply({ signup: false, mail: true, two_step_required: true, passkeys: true, min_password: 12 })
    if (call === 'GET /account') return reply({ username: 'ana', email: null, app: true, passkeys: [], codes_left: 8, sessions: [] })
    if (call === 'GET /team') return reply({ plan: features.length ? 'enterprise' : 'community', state: 'active', customer: 'Example & Partners', expires: features.length ? '2027-12-01' : null, problem: '', seats: 3, features, people })
    if (call === 'POST /team') { const username = request.postDataJSON().username; people.push({ username, is_admin: false, cases: 0, two_step: false }); return reply({ username, code: 'one-time-code-123456' }, 201) }
    if (call === 'DELETE /team/ben') { people.splice(1, 1); return route.fulfill({ status: 204 }) }
    if (path === '/team/activity') return reply({ rows: [{ id: 1, at: '2026-12-27T10:00:00.000+00:00', actor: 'ben', action: 'case_opened', target: 'c1', detail: '', ip: '' }] })
    if (path === '/team/activity/check') return reply({ rows: 1, intact: true, broken_at: null, latest_seal: '' })
    return reply({ detail: `unexpected ${call}` }, 500)
  })
  return calls
}

test('an administrator manages people and checks the activity log', async ({ page }) => {
  const calls = await api(page, ['sharing', 'export', 'activity'])
  await page.goto('/app')
  await page.getByRole('link', { name: 'ana' }).click()
  await page.getByRole('link', { name: 'People, plan and activity' }).click()
  await expect(page.getByText(/Licensed to Example & Partners until .*2027/)).toBeVisible()
  await expect(page.getByText('ben opened a case')).toBeVisible()
  await page.getByRole('button', { name: 'Check for changes' }).click()
  await expect(page.getByText('The log is unchanged. Lines checked: 1')).toBeVisible()

  await page.getByRole('button', { name: 'Add a person' }).click()
  await page.getByRole('textbox', { name: 'Username' }).fill('Cleo')
  await page.getByRole('button', { name: 'Add person', exact: true }).click()
  await expect(page.getByText(/activate#one-time-code-123456/)).toBeVisible()
  await expect(page.getByText('has not set up sign-in yet')).toBeVisible()
  await expect(page.getByRole('button', { name: 'Add a person' })).toBeDisabled() // the plan is full

  await page.getByRole('button', { name: 'Remove ben' }).click()
  await page.getByRole('button', { name: 'Remove person' }).click()
  await expect(page.getByText('ben was removed. Their cases are now yours.')).toBeVisible()
  expect(calls).toContain('DELETE /team/ben')
  await page.screenshot({ path: 'test-results/team.png', fullPage: true })
})

test('a case is shared, unshared and saved as a Word file', async ({ page }) => {
  await api(page, ['sharing', 'export'])
  await page.goto('/app/c1')
  await page.getByRole('button', { name: 'Share', exact: true }).click()
  const dialog = page.getByRole('dialog', { name: 'Share this case' })
  await dialog.getByLabel('Username').fill('nobody')
  await dialog.getByRole('button', { name: 'Share', exact: true }).click()
  await expect(dialog.getByRole('alert')).toHaveText('There is no such person')
  await dialog.getByLabel('Username').fill('ben')
  await dialog.getByRole('button', { name: 'Share', exact: true }).click()
  await page.screenshot({ path: 'test-results/share.png' })
  await dialog.getByRole('button', { name: 'Stop sharing with ben' }).click()
  await expect(dialog.getByText('ben')).toHaveCount(0)
  await dialog.getByRole('button', { name: 'Close' }).click()
  const [file] = await Promise.all([page.waitForEvent('download'), page.getByRole('button', { name: 'Word file' }).click()])
  expect(file.suggestedFilename()).toBe('case-c1.docx')
})

test('the free plan says what a paid feature needs', async ({ page }) => {
  await api(page, [])
  await page.goto('/app/c1')
  await page.getByRole('button', { name: 'Word file' }).click()
  await expect(page.getByRole('alert')).toHaveText('Word reports are part of the Team plan')
  await page.goto('/team')
  await expect(page.getByText('Part of the Enterprise plan.')).toBeVisible()
})
