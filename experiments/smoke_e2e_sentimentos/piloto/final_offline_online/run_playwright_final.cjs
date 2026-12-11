/**
 * Playwright — validação dashboard piloto (final offline/online).
 */
const { chromium } = require("playwright");
const { readFileSync, mkdirSync, writeFileSync, existsSync } = require("node:fs");
const { join } = require("node:path");

const OUT = __dirname;
const ROOT = join(__dirname, "../../../../");
const SHOTS = join(OUT, "screenshots");
mkdirSync(SHOTS, { recursive: true });

function loadEnv(path) {
  const env = {};
  if (!existsSync(path)) return env;
  for (const line of readFileSync(path, "utf8").split(/\r?\n/)) {
    if (!line || line.startsWith("#") || !line.includes("=")) continue;
    const i = line.indexOf("=");
    env[line.slice(0, i).trim()] = line.slice(i + 1).trim();
  }
  return env;
}

const smoke = { ...loadEnv(join(ROOT, ".env")), ...loadEnv(join(ROOT, ".env.smoke.local")) };
const FE = process.env.PILOTO_FE_URL || "http://127.0.0.1:5173";
const jargon = [/\byolo\b/i, /\bfusion\b/i, /\bphone_yolo\b/i, /\bhsemotion\b/i, /\bvgaf\b/i, /\bembedding\b/i];

async function shot(page, name) {
  await page.screenshot({ path: join(SHOTS, `${name}.png`), fullPage: true });
}

async function login(page, email, password) {
  await page.goto(FE, { waitUntil: "domcontentloaded", timeout: 60000 });
  await page.waitForTimeout(800);
  const cfg = page.getByRole("button", { name: /Configura/i }).first();
  if ((await cfg.count()) > 0) await cfg.click();
  await page.waitForTimeout(400);
  await page.getByLabel(/E-?mail/i).first().fill(email);
  await page.getByLabel(/Senha/i).first().fill(password);
  await page.getByRole("button", { name: /Entrar/i }).first().click();
  await page.waitForTimeout(2000);
}

async function main() {
  const report = { started_at: new Date().toISOString(), cases: [] };
  const push = (name, ok, extra = {}) => report.cases.push({ name, ok, result: ok ? "PASS" : "FAIL", ...extra });

  try {
    const r = await fetch("http://127.0.0.1:8000/health");
    push("edge_health", r.ok);
  } catch (e) {
    push("edge_health", false, { error: String(e) });
  }

  const browser = await chromium.launch({ headless: true });
  const page = await (await browser.newContext({ viewport: { width: 1440, height: 900 } })).newPage();

  try {
    await login(page, smoke.SMOKE_PROFESSOR_EMAIL, smoke.SMOKE_PROFESSOR_PASSWORD);
    await shot(page, "01_prof");
    const live = page.getByRole("button", { name: /Ao vivo/i }).first();
    if ((await live.count()) > 0) await live.click();
    await page.waitForTimeout(1500);
    await shot(page, "02_live");
    const liveBody = await page.locator("body").innerText();
    push("live_context", /Piloto|Matematica|8o Ano/i.test(liveBody), { snippet: liveBody.slice(0, 280) });
    push("live_no_raw_http_error", !/HTTP\/1\.|status_code|Traceback|Internal Server Error/i.test(liveBody));
    push("live_no_tri_jargon", !jargon.some((re) => re.test(liveBody)));
    push("live_presence_signal", /presente|Presença|AO VIVO|visível|aluno/i.test(liveBody));

    const hist = page.getByRole("button", { name: /Histórico/i }).first();
    if ((await hist.count()) > 0) {
      await hist.click();
      await page.waitForTimeout(1200);
      await shot(page, "03_history");
      const hb = await page.locator("body").innerText();
      push("history_ok", /Histórico|sessão|sincroniz/i.test(hb));
    } else push("history_ok", false);

    const rep = page.getByRole("button", { name: /Relatório/i }).first();
    if ((await rep.count()) > 0) {
      await rep.click();
      await page.waitForTimeout(1200);
      await shot(page, "04_report");
      push("report_ok", true);
    } else push("report_ok", false, { result: "NÃO OBSERVADO" });
  } catch (e) {
    push("ui_flow", false, { error: String(e) });
  }

  await browser.close();
  report.ended_at = new Date().toISOString();
  report.passed = report.cases.filter((c) => c.ok).length;
  report.total = report.cases.length;
  writeFileSync(join(OUT, "15_playwright.json"), JSON.stringify(report, null, 2));
  console.log(JSON.stringify({ passed: report.passed, total: report.total }, null, 2));
  process.exit(report.passed === report.total ? 0 : 1);
}

main().catch((e) => {
  console.error(e);
  process.exit(2);
});
