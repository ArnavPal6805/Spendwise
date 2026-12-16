import { expect, test } from '@playwright/test'
import { importCsv, registerNewUser, navTo } from './helpers'

test('navigation works through the mobile menu', async ({ page }) => {
  await registerNewUser(page)
  await (await importCsv(page)).getByRole('button', { name: 'Done' }).click()
  await page.getByRole('button', { name: 'Open menu' }).click()
  await navTo(page, 'Transactions')
  await expect(page.getByRole('heading', { name: 'Transactions' })).toBeVisible()

  // Nothing should overflow the viewport horizontally.
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
  expect(overflow).toBeLessThanOrEqual(1)
})
