/**
 * Playwright AO VIVO — distância 4m (galeria aligned_v2).
 * node live_distance_4m.cjs
 */
const { chromium } = require("playwright");
const { mkdirSync, writeFileSync } = require("node:fs");
const { join } = require("node:path");

const BASE = process.env.M2_UI_URL || "http://127.0.0.1:8765";
const OUT = join(__dirname, "results", "aligned_v2", "distance_4m");
mkdirSync(OUT, { recursive: true });
const NEED = 5;
const DIST = 4;

async function main() {
  console.log("[4m] Abrindo Chromium headed — posicione-se a ~4m na USB XWF (#2)");
  const browser = await chromium.launch({ headless: false, args: ["--start-maximized"] });
  const page = await (await browser.newContext({ viewport: null })).newPage();
  await page.goto(BASE + "/?d4m=" + Date.now(), { waitUntil: "domcontentloaded", timeout: 60000 });
  await page.waitForSelector("#btnDistance", { timeout: 15000 });

  await page.evaluate(() => {
    const sel = document.querySelector("#webcam");
    if (sel) {
      if (![...sel.options].some((o) => o.value === "2")) {
        const o = document.createElement("option");
        o.value = "2";
        o.textContent = "#2 USB XWF";
        sel.appendChild(o);
      }
      sel.value = "2";
    }
  });

  // UI select tem 1–5; garantir 4
  await page.locator("#distanceSelect").selectOption("4");
  console.log("[4m] Ativando modo distância 4m…");
  await page.locator("#btnDistance").click();
  await page.waitForTimeout(3000);
  await page.screenshot({ path: join(OUT, "01_after_click.png"), fullPage: true });

  console.log("[4m] Aguardando 8s para posicionamento…");
  for (let w = 0; w < 4; w++) {
    const st = await page.evaluate(async () => (await fetch("/api/state")).json());
    console.log(
      `[4m] prep face_px=${JSON.stringify(st.face_px)} q=${st.quality_label} align=${st.alignment_mode || "-"} yaw=${st.yaw}`
    );
    await page.waitForTimeout(2000);
  }

  const samples = [];
  let passStreak = 0;
  for (let i = 0; i < 24; i++) {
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
    // A ~4m rosto ainda menor; FP torso = bbox grande
    const ok =
      row.decision === "lab01" &&
      Number(row.score) >= 0.7 &&
      row.alignment_mode === "product_crop_aligned_face" &&
      Number(row.bbox_h) > 22 &&
      Number(row.bbox_h) < 180 &&
      Number(row.face_score || 0) >= 0.50;
    const noBody = !row.n_faces_raw || row.n_faces_raw <= 1 || Number(row.bbox_h) < 180;
    const pass = ok && noBody;
    passStreak = pass ? passStreak + 1 : 0;
    console.log(
      `[4m] #${i + 1} decision=${row.decision} score=${row.score} bbox=${row.bbox_w}x${row.bbox_h} face_score=${row.face_score} n_raw=${row.n_faces_raw} align=${row.alignment_mode || row.reason || "-"} streak=${passStreak}/${NEED}${pass ? "" : " (reject)"}`
    );
    await page.screenshot({ path: join(OUT, `sample_${String(i + 1).padStart(2, "0")}.png`) });
    if (passStreak >= NEED) break;
    await page.waitForTimeout(1100);
  }

  const summary = {
    ts: new Date().toISOString(),
    distance_m: DIST,
    webcam: 2,
    camera: "XWF cam-web",
    gallery_version: "facenet_aligned_v2",
    alignment_required: "product_crop_aligned_face",
    need_consecutive_pass: NEED,
    achieved_streak: passStreak,
    result: passStreak >= NEED ? "PASS" : samples.some((s) => s.decision === "lab01") ? "FAIL" : "NÃO TESTADO",
    samples,
    note:
      "PASS = 5x consecutivos lab01@>=0.70 + product alignment + bbox_h 22–180 (rosto a ~4m).",
  };
  writeFileSync(join(OUT, "SUMMARY_4m.json"), JSON.stringify(summary, null, 2));
  console.log("[4m] RESULTADO", summary.result, `streak=${passStreak}/${NEED}`);
  console.log("========================================");
  console.log(" Browser aberto. Feche quando quiser.");
  console.log("========================================");
  await new Promise((resolve) => browser.on("disconnected", resolve));
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
