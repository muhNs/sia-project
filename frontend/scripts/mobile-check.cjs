// Smoke test mobile: cek horizontal overflow & ambil screenshot
const { chromium } = require('playwright')

const EXECUTABLE =
  process.env.CHROME_EXEC ||
  process.env.HOME +
    '/Library/Caches/ms-playwright/chromium-1243/chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing'

;(async () => {
  const browser = await chromium.launch({ executablePath: EXECUTABLE })
  const page = await browser.newPage({
    viewport: { width: 390, height: 844 },
    deviceScaleFactor: 2,
    isMobile: true,
    hasTouch: true,
  })

  const report = []
  const routes = ['/', '/dashboard', '/kelola-coa', '/saldo-awal', '/jurnal/manual', '/ai-agent', '/ledger', '/laporan/neraca', '/laporan/laba-rugi', '/laporan/arus-kas']

  for (const route of routes) {
    await page.goto(`http://localhost:4173${route}`, { waitUntil: 'networkidle' })
    const m = await page.evaluate(() => ({
      scrollW: document.documentElement.scrollWidth,
      viewW: window.innerWidth,
    }))
    report.push(`${route}: scrollW=${m.scrollW} viewport=${m.viewW} horizontalOverflow=${m.scrollW > m.viewW}`)
  }

  // Screenshot: halaman jurnal manual + drawer terbuka
  await page.goto('http://localhost:4173/jurnal/manual', { waitUntil: 'networkidle' })
  await page.screenshot({ path: 'shots/mobile-jurnal-manual.png' })

  await page.click('button[aria-label="Buka menu navigasi"]')
  await page.waitForTimeout(400)
  await page.screenshot({ path: 'shots/mobile-drawer.png' })

  // Klik Dashboard di drawer → harus navigasi & drawer tertutup
  await page.click('text=Dashboard')
  await page.waitForTimeout(600)
  await page.screenshot({ path: 'shots/mobile-dashboard.png' })

  // Right drawer riwayat chat
  await page.click('button[aria-label="Buka riwayat chat"]')
  await page.waitForTimeout(400)
  await page.screenshot({ path: 'shots/mobile-chat-history.png' })

  await browser.close()
  console.log(report.join('\n'))
  console.log('Screenshots saved in shots/')
})()
