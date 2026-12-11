/**
 * Sessão AO VIVO com o usuário — browser headed, fica aberto.
 * node live_playwright_m2.cjs
 */
const { chromium } = require("playwright");
const { writeFileSync, mkdirSync } = require("node:fs");
const { join } = require("node:path");

const BASE = process.env.M2_UI_URL || "http://127.0.0.1:8765";
const OUT = join(__dirname, "results", "ui_live");
mkdirSync(OUT, { recursive: true });

async function dump(page, tag) {
  const state = await page.evaluate(async () => {
    const [st, cams] = await Promise.all([
      fetch("/api/state").then((r) => r.json()),
      fetch("/api/cameras").then((r) => r.json()),
    ]);
    return {
      webcam: document.querySelector("#webcam")?.value,
      camHint: document.querySelector("#camHint")?.textContent,
      instruction: document.querySelector("#instruction")?.textContent,
      status: document.querySelector("#statusHuman")?.textContent,
      state: st,
      cams,
    };
  });
  const path = join(OUT, `${tag}.json`);
  writeFileSync(path, JSON.stringify(state, null, 2), "utf8");
  await page.screenshot({ path: join(OUT, `${tag}.png`), fullPage: true });
  console.log(`[live] dump ${tag}`, JSON.stringify({
    webcam: state.webcam,
    camera_ok: state.state?.camera_ok,
    camera_error: state.state?.camera_error,
    frame_shape: state.state?.frame_shape,
    phase: state.state?.phase,
    recommended: state.cams?.recommended,
    cameras: state.cams?.cameras,
  }));
  return state;
}

async function main() {
  console.log("[live] Abrindo Chromium headed em", BASE);
  const browser = await chromium.launch({
    headless: false,
    args: ["--start-maximized"],
  });
  const context = await browser.newContext({
    viewport: null,
    ignoreHTTPSErrors: true,
  });
  const page = await context.newPage();

  // Expor helpers no console do Node a cada passo
  page.on("console", (msg) => console.log("[page]", msg.type(), msg.text()));
  page.on("pageerror", (err) => console.log("[pageerror]", err.message));

  await page.goto(BASE + "/?live=" + Date.now(), { waitUntil: "domcontentloaded", timeout: 60000 });
  await page.waitForSelector("#btnStart", { timeout: 15000 });
  await page.waitForTimeout(800);
  await dump(page, "01_open");

  // Detectar (cache) sem trocar escolha
  console.log("[live] Clicando Detectar cameras…");
  await page.locator("#btnDetectCams").click();
  await page.waitForTimeout(2000);
  await dump(page, "02_after_detect");

  // Forçar USB cam-web (config.yaml index 2) — NÃO notebook
  await page.evaluate(() => {
    const sel = document.querySelector("#webcam");
    if (sel) sel.value = "2";
  });
  console.log("[live] Forçando webcam index=2 (USB XWF / cam-web)");
  await dump(page, "03_selected");

  console.log("[live] Iniciar captura na USB #2…");
  const respP = page.waitForResponse((r) => r.url().includes("/api/session/start"), { timeout: 30000 }).catch(() => null);
  await page.locator("#btnStart").click();
  const resp = await respP;
  const body = resp ? await resp.json().catch(() => null) : null;
  console.log("[live] start response", body && { ok: body.ok, error: body.error });
  await page.waitForTimeout(2500);
  await dump(page, "04_after_start");

  // Nao completar enrollment sozinho — usuario precisa virar o rosto de verdade
  console.log("[live] Aguardando VOCE: frente → DIREITA → ESQUERDA → validacao.");
  for (let i = 0; i < 90; i++) {
    await page.waitForTimeout(2000);
    const snap = await page.evaluate(async () => {
      const st = await (await fetch("/api/state")).json();
      return {
        phase: st.phase,
        yaw: st.yaw,
        pose_ok: st.pose_ok,
        pose_hint: st.pose_hint,
        stable: st.stable,
        stable_needed: st.stable_needed,
        samples: (st.samples || []).map((s) => s.step),
        status: st.status_human,
      };
    });
    console.log(`[live] t+${(i + 1) * 2}s`, snap);
    if (i % 5 === 4) await dump(page, `tick_${String(i + 1).padStart(2, "0")}`);
    if (snap.phase === "done") {
      console.log("[live] Enrollment concluido pelo usuario.");
      await dump(page, "06_done");
      break;
    }
  }

  console.log("");
  console.log("========================================");
  console.log(" Browser ABERTO — use a UI aí na tela.");
  console.log(" Fluxo: FRENTE → DIREITA (~45°) → ESQUERDA (~45°) → FRENTE (validar).");
  console.log(" Feche a janela do Chromium quando quiser encerrar.");
  console.log("========================================");

  // Fica vivo até o usuário fechar a janela
  await new Promise((resolve) => {
    browser.on("disconnected", resolve);
  });
  console.log("[live] Browser fechado.");
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
