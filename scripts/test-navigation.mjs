// Run against a built site served alongside the content backend, with Playwright installed.
import { createRequire } from 'node:module'
import assert from 'node:assert/strict'

const { chromium } = createRequire(import.meta.url)('playwright')
const base = process.argv[2] ?? 'http://localhost:8000'
const browser = await chromium.launch({ channel: process.env.BROWSER_CHANNEL })
try {
  const page = await browser.newPage({ colorScheme: 'dark' })
  page.setDefaultTimeout(7000)
  const errors = []
  page.on('pageerror', error => { errors.push(error.message); console.error(error.message) })
  for (const start of ['/', '/notes']) {
    await page.goto(base + start)
    await page.locator('header button.theme').waitFor()
    const header = await page.locator('header.header').elementHandle()
    const check = async (path, selector) => {
      await page.waitForURL(url => url.pathname === path)
      await page.locator(selector).first().waitFor()
      assert.ok(await header.evaluate(el => el === document.querySelector('header.header')), path)
      assert.equal(await page.locator('main').count(), 1)
      assert.equal(await page.locator('html').getAttribute('data-theme'), 'dark')
      console.log('PASS', start, '→', path)
    }
    const menu = async (group, label) => {
      await page.locator('.group > button').filter({ hasText: group }).hover()
      await page.getByRole('menuitem').filter({ hasText: label }).click()
    }
    await menu('Read', 'Articles')
    await check('/posts', 'main.reading-main')
    await page.locator('footer a[href="/notes"]').click()
    await check('/notes', 'main.reading-main')
    if (await page.locator('a.note-card').count()) {
      const first = page.locator('a.note-card').first()
      const href = await first.getAttribute('href')
      await first.click()
      await check(href, '.prose')
      await page.goBack()
      await check('/notes', '#notes-query')
      await page.locator('#notes-query').fill('missing-note-test-xxx')
      await page.locator('.notes-empty').waitFor()
    }
    await page.locator('header .account').click()
    await check('/account', '.account-page')
    await menu('Make', 'Games')
    await check('/games', '.games-page')
    await menu('Read', 'SCUT')
    await check('/scut', 'main#top')
    await page.goBack()
    await check('/games', '.games-page')
    await page.goForward()
    await check('/scut', 'main#top')
    await menu('Make', 'Projects')
    await check('/', '#projects')
    await page.waitForFunction(() => Math.abs(document.querySelector('#projects').getBoundingClientRect().top) < 130)
    await page.locator('header .brand').click()
    await page.waitForFunction(() => window.scrollY < 4)
    await page.locator('footer a[href="/privacy"]').click()
    await check('/privacy', 'main.reading-main')
    await page.locator('header .brand').click()
    await check('/', '#projects')
  }
  assert.deepEqual(errors, [])
} finally {
  await browser.close()
}
