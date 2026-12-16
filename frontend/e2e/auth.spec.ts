import { expect, test } from '@playwright/test'
import { registerNewUser } from './helpers'

test('a new user lands on an empty dashboard', async ({ page }) => {
  await registerNewUser(page)
  await expect(page.getByText('Import your first statement')).toBeVisible()
})

test('the session survives a reload via the httpOnly refresh cookie', async ({ page, context }) => {
  await registerNewUser(page)

  // The refresh token must not be readable by JavaScript.
  const cookie = (await context.cookies()).find(c => c.name === 'sw_refresh')
  expect(cookie, 'refresh cookie set').toBeTruthy()
  expect(cookie!.httpOnly).toBe(true)
  expect(cookie!.sameSite).toBe('Strict')
  expect(await page.evaluate(() => document.cookie)).not.toContain('sw_refresh')
  expect(await page.evaluate(() => JSON.stringify(localStorage))).not.toMatch(/eyJ/) // no JWT in storage

  await page.reload()
  await expect(page.getByRole('heading', { name: 'Financial overview' })).toBeVisible()
})

test('signing out ends the session for good', async ({ page }) => {
  await registerNewUser(page)
  await page.getByRole('button', { name: 'Sign out' }).click()
  await expect(page.getByRole('button', { name: 'Sign in' }).first()).toBeVisible()
  await page.reload()
  await expect(page.getByRole('button', { name: 'Sign in' }).first()).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Financial overview' })).toHaveCount(0)
})

test('wrong password shows an error', async ({ page }) => {
  const { email } = await registerNewUser(page)
  await page.getByRole('button', { name: 'Sign out' }).click()
  await page.getByLabel('Email').fill(email)
  await page.getByLabel('Password').fill('not-the-password')
  await page.locator('form').getByRole('button', { name: 'Sign in' }).click()
  await expect(page.locator('.hint.danger, .error, [role=alert]').first()).toBeVisible()
})
