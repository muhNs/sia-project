// Verifikasi: Riwayat Chat hanya di /ai-agent
const { chromium } = require('playwright')

const EXECUTABLE =
  process.env.HOME +
  '/Library/Caches/ms-playwright/chromium-1243/chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing'

;(async () => {
  const browser = await chromium.launch({ executablePath: EXECUTABLE })
  const desktop = await browser.newPage({ viewport: { width: 1440, height: 900 } })
  const mobile = await browser.newPage({
    viewport: { width: 390, height: 844 },
    isMobile: true,
    hasTouch: true,
  })

  const report = []

  // Desktop: dashboard harus TANPA right sidebar
  await desktop.goto('http://localhost:4173/dashboard', { waitUntil: 'networkidle' })
  report.push('Desktop /dashboard — ada "Riwayat Chat"? ' + await desktop.evaluate(() => document.body.innerText.includes('Riwayat Chat')))

  // Desktop: ai-agent harus PUNYA right sidebar
  await desktop.goto('http://localhost:4173/ai-agent', { waitUntil: 'networkidle' })
  report.push('Desktop /ai-agent — ada "Riwayat Chat"? ' + await desktop.evaluate(() => document.body.innerText.includes('Riwayat Chat')))
  await desktop.screenshot({ path: 'shots/v2-ai-agent-desktop.png' })
  await desktop.screenshot({ path: 'shots/v2-dashboard-desktop.png' })
  await desktop.goto('http://localhost:4173/dashboard', { waitUntil: 'networkidle' })
  await desktop.screenshot({ path: 'shots/v2-dashboard-desktop.png' })

  // Mobile: dashboard tidak boleh punya tombol 💬 riwayat chat
  await mobile.goto('http://localhost:4173/dashboard', { waitUntil: 'networkidle' })
  const toggleCount = await mobile.locator('button[aria-label="Buka riwayat chat"]').count()
  report.push('Mobile /dashboard — tombol 💬: ' + toggleCount)

  // Mobile: ai-agent punya tombol & overflow dicek
  await mobile.goto('http://localhost:4173/ai-agent', { waitUntil: 'networkidle' })
  const toggleCount2 = await mobile.locator('button[aria-label="Buka riwayat chat"]').count()
  const overflow = await mobile.evaluate(() => document.documentElement.scrollWidth > window.innerWidth)
  report.push('Mobile /ai-agent — tombol 💬: ' + toggleCount2 + ', overflow: ' + overflow)
  await mobile.screenshot({ path: 'shots/v2-ai-agent-mobile.png' })

  await browser.close()
  console.log(report.join('\n'))
})()
