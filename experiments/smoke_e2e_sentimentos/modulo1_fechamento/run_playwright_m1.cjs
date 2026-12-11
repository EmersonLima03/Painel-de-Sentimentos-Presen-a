/**
 * Playwright — Fechamento Módulo 1 (emoções + dashboard pedagógico).
 * node experiments/smoke_e2e_sentimentos/modulo1_fechamento/run_playwright_m1.cjs
 */
const { chromium } = require("playwright");
const { readFileSync, mkdirSync, writeFileSync, existsSync } = require("node:fs");
const { join } = require("node:path");

const OUT = __dirname;
const ROOT = join(__dirname, "../../..");
const SHOTS = join(OUT, "ui");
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
const FE = process.env.M1_FE_URL || "http://127.0.0.1:5173";
const EDGE = process.env.M1_EDGE_URL || "http://127.0.0.1:8000";

const TRI_JARGON = /\b(yolo|bytetrack|embedding|threshold|fusionengine|hsemotion|phone_yolo|fer_onnx|onnx)\b/i;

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
  await page.waitForTimeout(2200);
}

async function main() {
  const report = {
    started_at: new Date().toISOString(),
    fe: FE,
    edge: EDGE,
    cases: [],
  };
  const push = (name, ok, extra = {}) =>
    report.cases.push({ name, ok, result: ok ? "PASS" : "FAIL", ...extra });

  try {
    const r = await fetch(`${EDGE}/health`);
    const j = await r.json();
    push("edge_health", r.ok, { cameras_online: j.cameras_online });
  } catch (e) {
    push("edge_health", false, { error: String(e) });
  }

  try {
    const tok = smoke.API_TOKEN || smoke.DEVICE_TOKEN || "";
    const st = await (
      await fetch(`${EDGE}/api/v1/live/status`, { headers: { "X-API-Token": tok } })
    ).json();
    push("live_status_kpis", !!st.kpis, {
      present: st.kpis?.present,
      climate: st.kpis?.climate,
      session: st.session?.session_id,
    });
  } catch (e) {
    push("live_status_kpis", false, { error: String(e) });
  }

  const browser = await chromium.launch({ headless: true });
  const page = await (
    await browser.newContext({ viewport: { width: 1440, height: 900 } })
  ).newPage();

  try {
    await login(page, smoke.SMOKE_GESTOR_EMAIL || smoke.SMOKE_PROFESSOR_EMAIL, smoke.SMOKE_GESTOR_PASSWORD || smoke.SMOKE_PROFESSOR_PASSWORD);
    await shot(page, "01_after_login");

    const aoVivo = page.getByRole("button", { name: /Ao vivo|Ao Vivo/i }).first();
    if ((await aoVivo.count()) > 0) {
      await aoVivo.click();
      await page.waitForTimeout(2500);
    }
    await shot(page, "02_ao_vivo");

    const bodyText = await page.locator("body").innerText();
    push("ui_expressoes_aparentes", /Express[õo]es aparentes/i.test(bodyText), {
      snippet: bodyText.match(/Express[^\n]{0,80}/)?.[0],
    });
    push("ui_atencao_agora", /Aten[cç][aã]o agora/i.test(bodyText));
    push("ui_emocao_buckets", /Neutra|Positiva/i.test(bodyText), {
      hasNegativaBucket: /Negativa/i.test(bodyText),
    });
    push("ui_cenarios_separados", /Celular|cabe[cç]a baixa|olhos fechados|Aten[cç][aã]o agora|sinal/i.test(bodyText));
    push("ui_sem_jargao_tri", !TRI_JARGON.test(bodyText), {
      hit: bodyText.match(TRI_JARGON)?.[0] || null,
    });
    push("ui_debug_vision_link_present", /vis[aã]o t[eé]cnica|\/debug\/vision/i.test(bodyText));

    const rel = page.getByRole("button", { name: /Relat[oó]rio/i }).first();
    if ((await rel.count()) > 0) {
      await rel.click();
      await page.waitForTimeout(2000);
      await shot(page, "03_relatorio");
      const rText = await page.locator("body").innerText();
      push("ui_relatorio_clima", /Clima aparente|Express[õo]es aparentes/i.test(rText));
      push("ui_relatorio_sinais", /Sinais|comportamental|Celular|Olhos/i.test(rText));
      push("ui_relatorio_sem_jargao_tri", !TRI_JARGON.test(rText));
    } else {
      push("ui_relatorio_clima", false, { error: "botao relatorio nao encontrado" });
    }

    const hist = page.getByRole("button", { name: /Hist[oó]rico/i }).first();
    if ((await hist.count()) > 0) {
      await hist.click();
      await page.waitForTimeout(2000);
      await shot(page, "04_historico");
      push("ui_historico_abre", true);
    } else {
      push("ui_historico_abre", false);
    }

    // Timeline pedagogical labels (no raw event_opened)
    await aoVivo.click().catch(() => {});
    await page.waitForTimeout(1500);
    const live2 = await page.locator("body").innerText();
    push("ui_timeline_sem_event_opened", !/\bevent_opened\b/i.test(live2), {
      hasPossibleRaw: /\bpossible_drowsiness\b|\bpossible_phone_interaction\b/i.test(live2),
    });
  } catch (e) {
    push("playwright_flow", false, { error: String(e) });
    await shot(page, "zz_error").catch(() => {});
  }

  await browser.close();
  report.ended_at = new Date().toISOString();
  report.summary = {
    pass: report.cases.filter((c) => c.ok).length,
    fail: report.cases.filter((c) => !c.ok).length,
    total: report.cases.length,
  };
  writeFileSync(join(OUT, "playwright_m1.json"), JSON.stringify(report, null, 2), "utf8");
  console.log(JSON.stringify(report.summary, null, 2));
  process.exit(report.summary.fail > 0 ? 1 : 0);
}

main().catch((e) => {
  console.error(e);
  process.exit(2);
});
