import { expect, type Page } from '@playwright/test'

/** A fresh, unique account per test keeps tests independent and parallel-safe. */
export async function registerNewUser(page: Page, name = 'E2E Tester') {
  const email = `e2e-${Date.now()}-${Math.random().toString(36).slice(2, 8)}@example.com`
  const password = 'correct-horse-42'
  await page.goto('/')
  await page.getByRole('button', { name: 'Create account' }).first().click()
  await page.getByLabel('Name').fill(name)
  await page.getByLabel('Email').fill(email)
  await page.getByLabel('Password').fill(password)
  await page.locator('form').getByRole('button', { name: 'Create account' }).click()
  await expect(page.getByRole('heading', { name: 'Financial overview' })).toBeVisible()
  return { email, password }
}

export const today = new Date()
const iso = (d: Date) => d.toISOString().slice(0, 10)
const daysAgo = (n: number) => iso(new Date(today.getTime() - n * 86_400_000))

/** A small statement dated this month, so it shows up on the dashboard. */
export const SAMPLE_CSV = [
  'Date,Description,Amount',
  `${daysAgo(1)},SWIGGY ORDER 1234,450.00`,
  `${daysAgo(1)},BLUE TOKAI ROASTERS,320.00`,
  `${daysAgo(2)},UBER TRIP,210.50`,
  `${daysAgo(2)},SALARY ACME CORP,-85000.00`,
].join('\n')

export async function importCsv(page: Page, csv = SAMPLE_CSV, account = 'E2E Bank') {
  await page.getByRole('button', { name: 'Import', exact: true }).click()
  const dialog = page.getByRole('dialog', { name: 'Import a bank statement' })
  await dialog.locator('input[type=file]').setInputFiles({ name: 'statement.csv', mimeType: 'text/csv', buffer: Buffer.from(csv) })
  await expect(dialog.getByText(/rows detected/)).toBeVisible()
  await dialog.getByLabel('Account name', { exact: true }).fill(account)
  await dialog.getByRole('button', { name: 'Import transactions' }).click()
  await expect(dialog.locator('.stat-row')).toContainText('imported')
  return dialog
}

/** Click an item in the sidebar navigation. */
export async function navTo(page: Page, name: string) {
  await page.getByRole('navigation').getByRole('link', { name, exact: true }).click()
}
