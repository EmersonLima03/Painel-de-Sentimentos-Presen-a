/**
 * Playwright AO VIVO â€” reconhecimento COM Ã“CULOS (~2m).
 * node live_glasses_aligned_v2.cjs
 *
 * PrÃ©: UI :8765, lab01 em facenet_aligned_v2, pessoa com Ã³culos na USB #2.
 */
const { chromium } = require("playwright");
const { mkdirSync, writeFileSync } = require("node:fs");
const { join } = require("node:path");

const BASE = process.env.M2_UI_URL || "http://127.0.0.1:8765";
const OUT = join(__dirname, "results", "aligned_v2", "glasses_type2_retry");
mkdirSync(OUT, { recursive: true });
const NEED = 5;
const DIST = 2;
const EXPECTED = "lab01";

async function main() {
  console.log("[GLASSES2] Abrindo Chromium headed â€” lab01 COM Ã“CULOS a ~2m na USB #2");
  const browser = await chromium.launch({ headless: false, args: ["--start-maximized"] });
  const page = await (await browser.newContext({ viewport: null })).newPage();
  await page.goto(BASE + "/?glasses=" + Date.now(), { waitUntil: "domcontentloaded", timeout: 60000 });
  await page.waitForSelector("#btnDistance", { timeout: 15000 });

  await page.evaluate(() => {
    const sel = document.querySelector("#webcam");
    if (sel) sel.value = "2";
  });
  await page.locator("#distanceSelect").selectOption(String(DIST));
  await page.locator("#btnDistance").click();
  await page.waitForTimeout(2500);
  await page.screenshot({ path: join(OUT, "01_after_click.png"), fullPage: true });

  console.log("[GLASSES2] Aguardando 8s para posicionamento com Ã³culosâ€¦");
  for (let w = 0; w < 4; w++) {
    const st = await page.evaluate(async () => (await fetch("/api/state")).json());
    console.log(
      `[GLASSES2] prep face_px=${JSON.stringify(st.face_px)} q=${st.quality_label} align=${st.alignment_mode || "-"}`
    );
    await page.waitForTimeout(2000);
  }

  const samples = [];
  let passStreak = 0;
  for (let i = 0; i < 30; i++) {
    const row = await page.evaluate(async (dist) => {
      await fetch("/api/mode/distance", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ distance_m: dist, webcam: 2 }),
      });
      const st = await (await fetch("/api/state")).json();
      const m = await (
        await fetch("/api/match", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ expected: "lab01", threshold: 0.7, margin: 0.1 }),
        })
      ).json();
      return {
        t: new Date().toISOString(),
        phase: st.phase,
        face_px: st.face_px,
        q_state: st.quality_score,
        alignment_mode: m.alignment_mode || st.alignment_mode,
        alignment_error: m.alignment_error || st.alignment_error,
        decision: m.decision,
        top1_id: m.top1_id,
        score: m.top1_score,
        margin: m.margin,
        quality: m.quality,
        bbox_w: m.bbox_w,
        bbox_h: m.bbox_h,
        face_score: m.face_score,
        det_score: m.det_score,
        n_faces_raw: m.n_faces_raw,
        human: m.human,
        fail_test: m.fail_test,
        gallery_size: m.gallery_size,
        reason: m.reason,
      };
    }, DIST);

    samples.push(row);
    const ok =
      row.decision === EXPECTED &&
      Number(row.score) >= 0.7 &&
      row.alignment_mode === "product_crop_aligned_face" &&
      Number(row.bbox_h) > 40 &&
      Number(row.bbox_h) < 280 &&
      Number(row.face_score || 0) >= 0.55;
    const pass = ok && row.fail_test !== true;
    passStreak = pass ? passStreak + 1 : 0;
    console.log(
      `[GLASSES2] #${i + 1} decision=${row.decision} score=${row.score} margin=${row.margin} bbox=${row.bbox_w}x${row.bbox_h} face_score=${row.face_score} align=${row.alignment_mode || row.reason || "-"} streak=${passStreak}/${NEED}${pass ? "" : " (reject)"}`
    );
    await page.screenshot({ path: join(OUT, `sample_${String(i + 1).padStart(2, "0")}.png`) });
    if (passStreak >= NEED) break;
    await page.waitForTimeout(1100);
  }

  const summary = {
    ts: new Date().toISOString(),
    condition: "glasses_type2_retry",
    expected: EXPECTED,
    distance_m: DIST,
    webcam: 2,
    camera: "XWF cam-web",
    gallery_version: "facenet_aligned_v2",
    alignment_required: "product_crop_aligned_face",
    need_consecutive_pass: NEED,
    achieved_streak: passStreak,
    result: passStreak >= NEED ? "PASS" : samples.some((s) => s.decision === EXPECTED) ? "FAIL" : "NÃƒO TESTADO",
    samples,
    note: "PASS = 5x lab01@>=0.70 com Ã³culos + product alignment a ~2m.",
  };
  writeFileSync(join(OUT, "SUMMARY_glasses_type2_retry.json"), JSON.stringify(summary, null, 2));
  console.log("[GLASSES2] RESULTADO", summary.result, `streak=${passStreak}/${NEED}`);
  console.log("========================================");
  console.log(" Browser aberto. Feche quando quiser.");
  console.log("========================================");
  await new Promise((resolve) => browser.on("disconnected", resolve));
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});


