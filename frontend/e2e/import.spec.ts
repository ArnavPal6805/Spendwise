import { expect, test } from '@playwright/test'
import { importCsv, registerNewUser, navTo } from './helpers'

test('import a CSV statement and see it categorised', async ({ page }) => {
  await registerNewUser(page)
  const dialog = await importCsv(page)
  await expect(dialog.locator('.stat-row strong').first()).toHaveText('4')
  await dialog.getByRole('button', { name: 'Done' }).click()

  // Built-in rules categorise known merchants straight away.
  await navTo(page, 'Transactions')
  const swiggy = page.getByRole('row', { name: /Swiggy/i })
  await expect(swiggy).toContainText('Dining')
  await expect(page.getByRole('row', { name: /Salary/i })).toContainText('Income')
})

test('importing the same file twice skips duplicates', async ({ page }) => {
  await registerNewUser(page)
  await (await importCsv(page)).getByRole('button', { name: 'Done' }).click()
  const again = await importCsv(page)
  await expect(again.locator('.stat-row strong').nth(0)).toHaveText('0')
  await expect(again.locator('.stat-row strong').nth(1)).toHaveText('4')
})

test('recategorise a transaction and turn it into a rule', async ({ page }) => {
  await registerNewUser(page)
  await (await importCsv(page)).getByRole('button', { name: 'Done' }).click()
  await navTo(page, 'Transactions')

  await page.getByRole('row', { name: /Blue Tokai/i }).click()
  const editor = page.getByRole('dialog')
  await editor.getByLabel('Category').selectOption({ label: 'Dining' })
  await editor.getByLabel(/Always categorise/).check()
  await editor.getByRole('button', { name: 'Save' }).click()
  await expect(page.locator('.toast').last()).toContainText(/Saved|updated/)
  await expect(page.getByRole('row', { name: /Blue Tokai/i })).toContainText('Dining')

  await navTo(page, 'Categories & rules')
  await expect(page.getByRole('row', { name: /blue tokai/i })).toBeVisible()
})

test('create a budget and see progress against it', async ({ page }) => {
  await registerNewUser(page)
  await (await importCsv(page)).getByRole('button', { name: 'Done' }).click()
  await navTo(page, 'Budgets')
  await page.getByRole('button', { name: 'Add budget' }).click()
  const dialog = page.getByRole('dialog', { name: 'Create a budget' })
  await dialog.getByLabel('Category').selectOption({ label: 'Dining' })
  await dialog.getByLabel(/Limit/).fill('2000')
  await dialog.getByRole('button', { name: 'Save budget' }).click()
  await expect(page.getByText(/left · \d+(\.\d+)?% used/).first()).toBeVisible()
})
