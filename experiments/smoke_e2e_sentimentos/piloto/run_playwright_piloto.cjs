/**
 * Playwright — validação piloto MVP (gestor + professor + mapa).
 * node experiments/smoke_e2e_sentimentos/piloto/run_playwright_piloto.cjs
 */
const { chromium } = require("playwright");
const { readFileSync, mkdirSync, writeFileSync, existsSync } = require("node:fs");
const { join } = require("node:path");

const OUT = __dirname;
const ROOT = join(__dirname, "../../..");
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
const EDGE = process.env.PILOTO_EDGE_URL || "http://127.0.0.1:8000";

async function shot(page, name) {
  await page.screenshot({ path: join(SHOTS, `${name}.png`), fullPage: true });
}

async function login(page, email, password) {
  await page.goto(FE, { waitUntil: "domcontentloaded", timeout: 60000 });
  await page.waitForTimeout(800);
  const cfg = page.getByRole("button", { name: /Configura/i }).first();
  if ((await cfg.count()) > 0) await cfg.click();
  await page.waitForTimeout(500);
  await page.getByLabel(/E-?mail/i).first().fill(email);
  await page.getByLabel(/Senha/i).first().fill(password);
  await page.getByRole("button", { name: /Entrar/i }).first().click();
  await page.waitForTimeout(2000);
}

async function selectSchoolIfNeeded(page, nameRe) {
  // Se houver seletor de escola / membership
  const school = page.getByText(nameRe).first();
  if ((await school.count()) > 0) {
    try {
      await school.click({ timeout: 3000 });
      await page.waitForTimeout(800);
      return true;
    } catch (_) {}
  }
  return false;
}

async function main() {
  const report = { started_at: new Date().toISOString(), fe: FE, edge: EDGE, cases: [] };
  const push = (name, ok, extra = {}) =>
    report.cases.push({ name, ok, result: ok ? "PASS" : "FAIL", ...extra });

  try {
    const r = await fetch(`${EDGE}/health`);
    const j = await r.json();
    push("edge_health", r.ok && j.cameras_online >= 0, j);
  } catch (e) {
    push("edge_health", false, { error: String(e) });
  }

  const browser = await chromium.launch({ headless: true });
  const page = await (await browser.newContext({ viewport: { width: 1440, height: 900 } })).newPage();

  // --- Gestor ---
  try {
    await login(page, smoke.SMOKE_GESTOR_EMAIL, smoke.SMOKE_GESTOR_PASSWORD);
    await shot(page, "01_gestor_login");
    await selectSchoolIfNeeded(page, /Escola Piloto MVP/i);
    await shot(page, "02_gestor_school");
    const admin = page.getByRole("button", { name: /Administração/i }).first();
    push("gestor_admin_nav", (await admin.count()) > 0);
    if ((await admin.count()) > 0) {
      await admin.click();
      await page.waitForTimeout(1000);
      await shot(page, "03_admin");
      for (const [label, key] of [
        [/Aluno/i, "alunos"],
        [/Turma/i, "turmas"],
        [/Aula/i, "aulas"],
        [/Câmera|Camera/i, "cameras"],
        [/Device|Dispositivo/i, "devices"],
      ]) {
        const btn = page.getByRole("button", { name: label }).first();
        if ((await btn.count()) > 0) {
          await btn.click();
          await page.waitForTimeout(700);
          await shot(page, `04_${key}`);
          const body = await page.locator("body").innerText();
          push(`gestor_${key}`, true, {
            has_piloto_map:
              /p01|ext-stu-001|Homolog Edge p01|Piloto/i.test(body),
            snippet: body.slice(0, 200),
          });
        } else {
          push(`gestor_${key}`, false, { error: "nav missing" });
        }
      }
    }
  } catch (e) {
    push("gestor_flow", false, { error: String(e) });
  }

  // logout best-effort
  try {
    const out = page.getByRole("button", { name: /Sair|Logout/i }).first();
    if ((await out.count()) > 0) await out.click();
    await page.waitForTimeout(800);
  } catch (_) {}

  // --- Professor ---
  try {
    await login(page, smoke.SMOKE_PROFESSOR_EMAIL, smoke.SMOKE_PROFESSOR_PASSWORD);
    await shot(page, "10_prof_login");
    await selectSchoolIfNeeded(page, /Escola Piloto MVP/i);
    const my = page.getByRole("button", { name: /Minhas aulas|Administração|Minhas turmas/i }).first();
    push("professor_nav", (await my.count()) > 0);
    if ((await my.count()) > 0) {
      await my.click();
      await page.waitForTimeout(1000);
    }
    await shot(page, "11_prof_lessons");
    const body = await page.locator("body").innerText();
    push("professor_sees_piloto_lesson", /Piloto|Matematica|8o Ano Piloto/i.test(body), {
      snippet: body.slice(0, 300),
    });
    const start = page.getByRole("button", { name: /Iniciar/i }).first();
    if ((await start.count()) > 0) {
      await start.click();
      await page.waitForTimeout(2000);
      await shot(page, "12_prof_started");
      push("professor_start", true);
    } else {
      push("professor_start", false, { result: "NÃO OBSERVADO", note: "botão Iniciar não encontrado" });
    }
    const live = page.getByRole("button", { name: /Ao vivo|Dashboard/i }).first();
    if ((await live.count()) > 0) {
      await live.click();
      await page.waitForTimeout(1500);
    }
    await shot(page, "13_live");
    const liveBody = await page.locator("body").innerText();
    push("live_context_pedagogico", /Piloto|Matematica|Sala Piloto|8o Ano/i.test(liveBody), {
      snippet: liveBody.slice(0, 300),
    });
    push("live_session_id_exposed_p2", /Sessão:|session_id|Detalhes técnicos/i.test(liveBody), {
      note: "P2 se IDs técnicos visíveis",
    });

    const hist = page.getByRole("button", { name: /Histórico/i }).first();
    if ((await hist.count()) > 0) {
      await hist.click();
      await page.waitForTimeout(1200);
      await shot(page, "14_history");
      const hb = await page.locator("body").innerText();
      push("history_panel", /Histórico|sessão|sincroniz/i.test(hb), { snippet: hb.slice(0, 240) });
    } else {
      push("history_panel", false, { error: "nav missing" });
    }

    const rep = page.getByRole("button", { name: /Relatório/i }).first();
    if ((await rep.count()) > 0) {
      await rep.click();
      await page.waitForTimeout(1200);
      await shot(page, "15_report");
      push("report_panel", true);
    } else {
      push("report_panel", false, { result: "NÃO OBSERVADO" });
    }
  } catch (e) {
    push("professor_flow", false, { error: String(e) });
  }

  await browser.close();
  report.ended_at = new Date().toISOString();
  report.passed = report.cases.filter((c) => c.ok).length;
  report.total = report.cases.length;
  writeFileSync(join(OUT, "PLAYWRIGHT_PILOTO.json"), JSON.stringify(report, null, 2));
  console.log(JSON.stringify({ passed: report.passed, total: report.total, out: join(OUT, "PLAYWRIGHT_PILOTO.json") }, null, 2));
  process.exit(report.passed === report.total ? 0 : 1);
}

main().catch((e) => {
  console.error(e);
  process.exit(2);
});
