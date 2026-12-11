/**
 * Verificação live: login → Sala ao vivo → amostragem de tracks + screenshots.
 * node scripts/playwright_sala_live_verify.cjs
 */
const { chromium } = require("playwright");
const { readFileSync, mkdirSync, writeFileSync, existsSync } = require("node:fs");
const { join } = require("node:path");

const ROOT = join(__dirname, "..");
const OUT = join(ROOT, "results", "sala_live_verify");
mkdirSync(OUT, { recursive: true });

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

const smoke = {
  ...loadEnv(join(ROOT, "..", "Presenca", ".env")),
  ...loadEnv(join(ROOT, "..", "Presenca", ".env.smoke.local")),
  ...loadEnv(join("c:/Users/dulin/OneDrive/Documentos/Teste de monitoramento/Presenca", ".env.smoke.local")),
};

const EDGE = process.env.EDGE_URL || "http://127.0.0.1:8000";
const DURATION_MS = Number(process.env.VERIFY_MS || 90000);
const INTERVAL_MS = 5000;
const EXPECT_N = Number(process.env.EXPECT_N || 3);

async function fetchTracks() {
  const r = await fetch(`${EDGE}/api/v1/live/tracks`);
  if (!r.ok) throw new Error(`tracks ${r.status}`);
  return r.json();
}

async function fetchStatus() {
  const r = await fetch(`${EDGE}/api/v1/live/status`);
  if (!r.ok) throw new Error(`status ${r.status}`);
  return r.json();
}

function isRealIdentity(t) {
  const name = String(t.full_name || "").trim();
  const sid = t.student_id || (t.identity && t.identity.student_id);
  if (!sid) return false;
  if (!name || /^pessoa não identificada$/i.test(name)) return false;
  return true;
}

function summarizeTracks(payload) {
  const tracks = payload.tracks || [];
  const identifiedTracks = tracks.filter(isRealIdentity);
  return {
    n: tracks.length,
    // slots com qualquer rótulo (inclui placeholder) — compatível com runs antigos
    named: tracks.filter((t) => t.full_name || t.student_id).length,
    // só alunos de verdade (critério para N=6/10)
    identified: identifiedTracks.length,
    names: tracks.map((t) => t.full_name || t.student_id || t.person_track_id || "?"),
    real_names: identifiedTracks.map((t) => t.full_name || t.student_id),
    present: tracks.filter((t) => t.present !== false).length,
    attention: tracks.filter((t) => (t.active_events || []).length > 0 || t.alert_type).length,
  };
}

async function main() {
  const report = {
    started_at: new Date().toISOString(),
    edge: EDGE,
    samples: [],
    ui: {},
  };

  const st0 = await fetchStatus();
  const tr0 = await fetchTracks();
  report.baseline = {
    runtime_mode: st0.runtime_mode,
    camera_status: st0.camera_status,
    kpis: st0.kpis,
    tracks: summarizeTracks(tr0),
  };
  console.log("BASELINE", JSON.stringify(report.baseline));

  const browser = await chromium.launch({
    headless: false,
    args: ["--start-maximized"],
  });
  const context = await browser.newContext({
    viewport: { width: 1440, height: 900 },
  });
  const page = await context.newPage();

  try {
    await page.goto(`${EDGE}/dashboard`, { waitUntil: "domcontentloaded", timeout: 60000 });
    await page.waitForTimeout(1200);

    const email = smoke.SMOKE_GESTOR_EMAIL || process.env.SMOKE_GESTOR_EMAIL;
    const password = smoke.SMOKE_GESTOR_PASSWORD || process.env.SMOKE_GESTOR_PASSWORD;
    if (!email || !password) throw new Error("missing SMOKE_GESTOR credentials");

    // Login wall or Configurações
    const emailField = page.getByLabel(/E-?mail/i).first();
    if ((await emailField.count()) > 0 && (await emailField.isVisible().catch(() => false))) {
      await emailField.fill(email);
      await page.getByLabel(/Senha/i).first().fill(password);
      await page.getByRole("button", { name: /Entrar/i }).first().click();
      await page.waitForTimeout(2500);
    } else {
      const cfg = page.getByRole("button", { name: /Configura/i }).first();
      if ((await cfg.count()) > 0) {
        await cfg.click();
        await page.waitForTimeout(600);
        const ef = page.getByLabel(/E-?mail/i).first();
        if ((await ef.count()) > 0) {
          await ef.fill(email);
          await page.getByLabel(/Senha/i).first().fill(password);
          await page.getByRole("button", { name: /Entrar/i }).first().click();
          await page.waitForTimeout(2500);
        }
      }
    }

    await page.screenshot({ path: join(OUT, "01_after_login.png"), fullPage: true });

    const salaBtn = page.getByRole("button", { name: /Sala ao vivo/i }).first();
    if ((await salaBtn.count()) === 0) {
      report.ui.sala_tab = false;
      // fallback Ao vivo
      await page.getByRole("button", { name: /^Ao vivo/i }).first().click();
    } else {
      report.ui.sala_tab = true;
      await salaBtn.click();
    }
    await page.waitForTimeout(2000);

    // Ensure video visible if toggle exists
    const showVid = page.getByRole("button", { name: /Mostrar vídeo/i }).first();
    if ((await showVid.count()) > 0 && (await showVid.isVisible().catch(() => false))) {
      await showVid.click();
      await page.waitForTimeout(800);
    }

    await page.screenshot({ path: join(OUT, "02_sala_t0.png") });

    const tEnd = Date.now() + DURATION_MS;
    let i = 0;
    let maxNamed = 0;
    let maxIdentified = 0;
    let samplesFullReal = 0;
    while (Date.now() < tEnd) {
      i += 1;
      let apiSum = null;
      try {
        const tr = await fetchTracks();
        apiSum = summarizeTracks(tr);
        maxNamed = Math.max(maxNamed, apiSum.named);
        maxIdentified = Math.max(maxIdentified, apiSum.identified || 0);
        if ((apiSum.identified || 0) >= EXPECT_N) samplesFullReal += 1;
      } catch (e) {
        apiSum = { error: String(e) };
      }

      let rosterText = "";
      try {
        const root = page.locator(".classroom-live-view, .classroom-roster, .live-class-view, .app-main").first();
        rosterText = (await root.innerText({ timeout: 2000 })).slice(0, 500);
      } catch (_) {
        rosterText = "";
      }

      const sample = {
        t: new Date().toISOString(),
        i,
        api: apiSum,
        roster_snip: rosterText.replace(/\s+/g, " ").slice(0, 280),
      };
      report.samples.push(sample);
      console.log(`SAMPLE ${i}`, JSON.stringify(apiSum));

      await page.screenshot({ path: join(OUT, `03_sala_s${String(i).padStart(2, "0")}.png`) });
      await page.waitForTimeout(INTERVAL_MS);
    }

    report.expect_n = EXPECT_N;
    report.max_named = maxNamed;
    report.max_identified = maxIdentified;
    report.samples_full_real = samplesFullReal;
    report.samples_total = (report.samples || []).length;
    const lastNames = [...new Set((report.samples || []).flatMap((s) => (s.api && s.api.names) || []))];
    const realNames = [
      ...new Set((report.samples || []).flatMap((s) => (s.api && s.api.real_names) || [])),
    ];
    report.unique_names_seen = lastNames;
    report.unique_real_names = realNames;
    // Veredito por IDs reais (não conta "Pessoa não identificada").
    report.verdict =
      maxIdentified >= EXPECT_N
        ? "MULTI_OK"
        : maxIdentified >= Math.max(2, Math.ceil(EXPECT_N * 0.7))
          ? "MULTI_PARTIAL"
          : maxIdentified === 1
            ? "ONLY_ONE_TRACK"
            : maxNamed >= 1
              ? "TRACKS_WITHOUT_STABLE_ID"
              : "NO_TRACKS";
    report.ended_at = new Date().toISOString();
    writeFileSync(join(OUT, "REPORT.json"), JSON.stringify(report, null, 2));
    console.log(
      "VERDICT",
      report.verdict,
      "max_identified",
      maxIdentified,
      "max_named",
      maxNamed,
      "full_real_samples",
      `${samplesFullReal}/${report.samples_total}`,
      "expect",
      EXPECT_N
    );
    console.log("REAL_NAMES", realNames.join(" | "));
    console.log("OUT", OUT);
  } finally {
    await browser.close();
  }
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
