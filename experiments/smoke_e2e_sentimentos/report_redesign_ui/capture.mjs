import { chromium } from "playwright";
import { mkdirSync } from "node:fs";
import { join } from "node:path";

const OUT = join(
  "c:/Users/dulin/OneDrive/Documentos/Teste de monitoramento/Presenca",
  "experiments/smoke_e2e_sentimentos/report_redesign_ui"
);
mkdirSync(OUT, { recursive: true });

const base = process.env.FE_URL || "http://127.0.0.1:5173/dashboard";

const browser = await chromium.launch({ headless: true });
const page = await browser.newPage({ viewport: { width: 1440, height: 1100 } });

await page.goto(base, { waitUntil: "networkidle", timeout: 60000 });
await page.waitForTimeout(1500);

const relBtn = page.getByRole("button", { name: "Relatórios" });
await relBtn.click();
await page.waitForTimeout(2000);

await page.screenshot({ path: join(OUT, "01_full_page.png"), fullPage: true });
await page.screenshot({ path: join(OUT, "02_viewport_top.png") });

const header = page.locator(".rpt-page-header");
if (await header.count()) {
  await header.screenshot({ path: join(OUT, "03_header.png") });
}

const kpis = page.locator(".rpt-kpi-grid").first();
if (await kpis.count()) {
  await kpis.screenshot({ path: join(OUT, "04_kpis.png") });
}

const charts = page.locator(".rpt-grid-2").first();
if (await charts.count()) {
  await charts.screenshot({ path: join(OUT, "05_attention_expression.png") });
}

const timeline = page.locator(".timeline-card").first();
if (await timeline.count()) {
  await timeline.screenshot({ path: join(OUT, "06_timeline.png") });
}

const signals = page.locator(".signals-card").first();
if (await signals.count()) {
  await signals.screenshot({ path: join(OUT, "07_signals.png") });
}

const students = page.locator(".students-card").first();
if (await students.count()) {
  await students.screenshot({ path: join(OUT, "08_students.png") });
  await students.scrollIntoViewIfNeeded();
  await page.screenshot({ path: join(OUT, "09_viewport_students.png") });
}

await page.screenshot({ path: join(OUT, "10_viewport_bottom.png"), fullPage: false });

console.log(JSON.stringify({ ok: true, out: OUT, title: await page.title() }, null, 2));
await browser.close();
