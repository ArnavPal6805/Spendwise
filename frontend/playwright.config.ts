import { defineConfig, devices } from '@playwright/test'

// End-to-end tests drive a real browser against a running SpendWise stack.
// Start it first (`docker compose up -d` from the repo root), then `npm run e2e`.
// A deployed site (E2E_BASE_URL) may run on a small free instance: go one test at a time and wait longer.
const remote = Boolean(process.env.E2E_BASE_URL)

export default defineConfig({
  testDir: './e2e',
  timeout: remote ? 90_000 : 30_000,
  expect: { timeout: remote ? 30_000 : 10_000 },
  fullyParallel: !remote,
  workers: remote ? 1 : undefined,
  forbidOnly: Boolean(process.env.CI),
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [['github'], ['html', { open: 'never' }]] : 'list',
  use: {
    baseURL: process.env.E2E_BASE_URL ?? 'http://localhost:8080',
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
  },
  projects: [
    { name: 'desktop', use: { ...devices['Desktop Chrome'] }, testIgnore: /mobile\.spec/ },
    { name: 'mobile', use: { ...devices['Pixel 7'] }, testMatch: /mobile\.spec/ },
  ],
})
