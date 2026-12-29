// Build first, then run with Playwright available (npm i --no-save --package-lock=false playwright).
// Serve the build in an isolated browser under the real hostnames without contacting production.
import { createRequire } from 'node:module'
import { readFileSync } from 'node:fs'
import assert from 'node:assert/strict'

const { chromium } = createRequire(import.meta.url)('playwright')
const browser = await chromium.launch({ channel: process.env.BROWSER_CHANNEL })
try {
  const context = await browser.newContext({ colorScheme: 'light' })
  context.setDefaultTimeout(5000)
  await context.route('**/*', route => {
    const { pathname } = new URL(route.request().url())
    if (pathname.startsWith('/assets/')) return route.fulfill({ path: 'dist' + pathname })
    if (route.request().isNavigationRequest()) return route.fulfill({ path: 'dist/index.html' })
    if (pathname === '/api/site') return route.fulfill({ json: { site: JSON.parse(readFileSync('backend/seed/site.json', 'utf8')) } })
    return route.fulfill({ json: { items: [] } })
  })
  context.on('page', page => page.on('pageerror', error => console.error(error.message)))
  const home = await context.newPage()
  const account = await context.newPage()
  const cloud = await context.newPage()
  const expectTheme = (page, theme) => page.locator('html[data-theme="' + theme + '"]').waitFor()
  await home.goto('https://copylee.cn/')
  await home.locator('button.theme').waitFor()
  await home.emulateMedia({ colorScheme: 'dark' })
  await expectTheme(home, 'dark')
  assert.equal((await context.cookies()).length, 0)
  await home.emulateMedia({ colorScheme: 'light' })
  await expectTheme(home, 'light')
  await account.goto('https://copylee.cn/account')
  await account.locator('button.theme').waitFor()
  await home.locator('button.theme').click()
  await expectTheme(account, 'dark')
  await cloud.goto('https://cloud.copylee.cn/')
  await expectTheme(cloud, 'dark')
  await cloud.reload()
  await expectTheme(cloud, 'dark')
  await cloud.locator('button.theme').click()
  await expectTheme(home, 'light')
  await expectTheme(account, 'light')
  await home.reload()
  await expectTheme(home, 'light')
  // Reading pages run their own bootstrap before Vue mounts.
  await home.evaluate(() => localStorage.setItem('theme', 'dark'))
  await home.addScriptTag({ content: readFileSync('backend/app/static/theme.js', 'utf8') })
  assert.equal(await home.locator('html').getAttribute('data-theme'), 'light')
  console.log('PASS system, tabs, cloud, reload, reading bootstrap')
} finally {
  await browser.close()
}
