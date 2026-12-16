import { expect, test } from '@playwright/test'
import { navTo } from './helpers'

test('the demo account shows a populated dashboard and insights', async ({ page }) => {
  await page.goto('/')
  // Wait for the sign-in form before deciding whether this build has a demo button.
  await expect(page.locator('form').getByRole('button', { name: 'Sign in' })).toBeVisible()
  const demo = page.getByRole('button', { name: 'Explore the demo account' })
  test.skip(!(await demo.isVisible()), 'demo login is not enabled in this build')
  await demo.click()
  await expect(page.getByRole('heading', { name: 'Financial overview' })).toBeVisible()
  await expect(page.getByText('Recent transactions')).toBeVisible()
  await expect(page.locator('.recharts-surface').first()).toBeVisible()

  await navTo(page, 'Insights')
  await expect(page.getByRole('heading', { name: 'Insights' })).toBeVisible()
  await page.getByRole('button', { name: '12 months' }).click()
  await expect(page.getByRole('heading', { name: 'Month by month' })).toBeVisible()

  await navTo(page, 'Subscriptions')
  await expect(page.getByText(/Netflix/i)).toBeVisible()
})

test('unknown routes fall back to the app (SPA deep links work)', async ({ page }) => {
  const res = await page.goto('/transactions?category=dining')
  expect(res?.status()).toBe(200)
  await expect(page.getByRole('button', { name: 'Sign in' }).first()).toBeVisible()
})
