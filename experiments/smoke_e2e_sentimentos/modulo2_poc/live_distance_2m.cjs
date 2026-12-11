/**
 * Playwright AO VIVO — teste de distância 2m com correção de FP torso.
 * node live_distance_2m.cjs
 *
 * Pré: UI em :8765, XWF no índice 2, pessoa a ~2m (lab01 cadastrado).
 */
const { chromium } = require("playwright");
const { mkdirSync, writeFileSync } = require("node:fs");
const { join } = require("node:path");

const BASE = process.env.M2_UI_URL || "http://127.0.0.1:8765";
const OUT = join(__dirname, "results", "distance_probe");
mkdirSync(OUT, { recursive: true });

async function main() {
  console.log("[2m] Abrindo Chromium headed — fique a ~2m na XWF (#2)");
  const browser = await chromium.launch({ headless: false, args: ["--start-maximized"] });
  const page = await (await browser.newContext({ viewport: null })).newPage();
  await page.goto(BASE + "/?d2m=" + Date.now(), { waitUntil: "domcontentloaded", timeout: 60000 });
  await page.waitForSelector("#btnDistance", { timeout: 15000 });

  // Forçar USB #2
  await page.evaluate(() => {
    const sel = document.querySelector("#webcam");
    if (sel) {
      // garantir option 2
      if (![...sel.options].some((o) => o.value === "2")) {
        const o = document.createElement("option");
        o.value = "2";
        o.textContent = "#2 USB XWF";
        sel.appendChild(o);
      }
      sel.value = "2";
    }
    const d = document.querySelector("#distanceSelect");
    if (d) d.value = "2";
  });

  console.log("[2m] Clicando Teste de distância…");
  await page.locator("#distanceSelect").selectOption("2");
  await page.locator("#btnDistance").click();
  await page.waitForTimeout(2500);
  await page.screenshot({ path: join(OUT, "pw_2m_after_click.png"), fullPage: true });

  const samples = [];
  let passStreak = 0;
  const NEED = 5;
  for (let i = 0; i < 20; i++) {
    const row = await page.evaluate(async () => {
      // reafirma modo distância
      await fetch("/api/mode/distance", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ distance_m: 2, webcam: 2 }),
      });
      const st = await (await fetch("/api/state")).json();
      const m = await (
        await fetch("/api/match", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ expected: "lab01" }),
        })
      ).json();
      return {
        t: new Date().toISOString(),
        phase: st.phase,
        face_px: st.face_px,
        q_state: st.quality_score,
        decision: m.decision,
        score: m.top1_score,
        quality: m.quality,
        bbox_w: m.bbox_w,
        bbox_h: m.bbox_h,
        face_score: m.face_score,
        det_score: m.det_score,
        n_faces_raw: m.n_faces_raw,
        human: m.human,
        fail_test: m.fail_test,
      };
    });
    samples.push(row);
    const ok =
      row.decision === "lab01" &&
      Number(row.score) >= 0.7 &&
      Number(row.bbox_h) > 40 &&
      Number(row.bbox_h) < 280 && // rosto a ~2m; corpo FP era ~400+
      Number(row.face_score || 0) >= 0.55;
    // se houver 2 deteccoes raw, a selecionada ainda precisa ser o rosto pequeno
    const noBody =
      !row.n_faces_raw ||
      row.n_faces_raw <= 1 ||
      Number(row.bbox_h) < 280;
    const pass = ok && noBody;
    passStreak = pass ? passStreak + 1 : 0;
    console.log(
      `[2m] #${i + 1} decision=${row.decision} score=${row.score} bbox=${row.bbox_w}x${row.bbox_h} face_score=${row.face_score} n_raw=${row.n_faces_raw} streak=${passStreak}/${NEED}${pass ? "" : " (reject)"}`
    );
    await page.screenshot({ path: join(OUT, `pw_2m_sample_${String(i + 1).padStart(2, "0")}.png`) });
    if (passStreak >= NEED) break;
    await page.waitForTimeout(1200);
  }

  const summary = {
    distance_m: 2,
    webcam: 2,
    need_consecutive_pass: NEED,
    achieved_streak: passStreak,
    result: passStreak >= NEED ? "PASS" : "FAIL",
    samples,
    note:
      "PASS = 5 matches consecutivos lab01@>=0.70 com bbox_h<320 (rejeita FP torso). Correcao: select_primary_face.",
  };
  writeFileSync(join(OUT, "SUMMARY_2m_playwright.json"), JSON.stringify(summary, null, 2));
  console.log("[2m] RESULTADO", summary.result, `streak=${passStreak}`);

  console.log("========================================");
  console.log(" Browser aberto. Feche quando quiser.");
  console.log("========================================");
  await new Promise((resolve) => browser.on("disconnected", resolve));
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
