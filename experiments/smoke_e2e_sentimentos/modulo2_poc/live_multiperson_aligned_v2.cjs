/**
 * Multi-pessoa AO VIVO — lab01 + lab02 no mesmo frame (~2m+).
 * node live_multiperson_aligned_v2.cjs
 *
 * Pré: UI :8765 com /api/match_all, galeria com lab01+lab02,
 *      ambas as pessoas na USB #2.
 */
const { chromium } = require("playwright");
const { mkdirSync, writeFileSync } = require("node:fs");
const { join } = require("node:path");

const BASE = process.env.M2_UI_URL || "http://127.0.0.1:8765";
const OUT = join(__dirname, "results", "aligned_v2", "multiperson");
mkdirSync(OUT, { recursive: true });
const NEED = 5;
const EXPECTED = new Set(["lab01", "lab02"]);

async function main() {
  console.log("[MULTI] Abrindo Chromium headed — lab01 + lab02 a ~2m+ na USB #2");
  const browser = await chromium.launch({ headless: false, args: ["--start-maximized"] });
  const page = await (await browser.newContext({ viewport: null })).newPage();
  await page.goto(BASE + "/?multi=" + Date.now(), { waitUntil: "domcontentloaded", timeout: 60000 });
  await page.waitForSelector("#btnDistance", { timeout: 15000 });

  await page.evaluate(() => {
    const sel = document.querySelector("#webcam");
    if (sel) sel.value = "2";
  });
  await page.locator("#distanceSelect").selectOption("2");
  await page.locator("#btnDistance").click();
  await page.waitForTimeout(3000);
  await page.screenshot({ path: join(OUT, "01_start.png"), fullPage: true });

  console.log("[MULTI] Aguardando 8s — ambos no enquadramento…");
  for (let w = 0; w < 4; w++) {
    const st = await page.evaluate(async () => (await fetch("/api/state")).json());
    console.log(`[MULTI] prep n_raw=${st.n_faces_raw} face_px=${JSON.stringify(st.face_px)} q=${st.quality_label}`);
    await page.waitForTimeout(2000);
  }

  const samples = [];
  let passStreak = 0;
  for (let i = 0; i < 30; i++) {
    const row = await page.evaluate(async () => {
      await fetch("/api/mode/distance", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ distance_m: 2, webcam: 2 }),
      });
      const st = await (await fetch("/api/state")).json();
      const m = await (
        await fetch("/api/match_all", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ threshold: 0.7, margin: 0.1, min_face_score: 0.50 }),
        })
      ).json();
      return { t: new Date().toISOString(), n_faces_raw_state: st.n_faces_raw, ...m };
    });

    samples.push(row);
    const ids = new Set(row.identified_ids || []);
    const facesOk = (row.faces || []).filter(
      (f) =>
        f.decision &&
        f.decision !== "UNKNOWN" &&
        f.alignment_mode === "product_crop_aligned_face" &&
        Number(f.top1_score) >= 0.7
    );
    const hasBoth = EXPECTED.size === [...EXPECTED].filter((id) => ids.has(id)).length;
    const bothAligned = [...EXPECTED].every((id) =>
      facesOk.some((f) => f.decision === id)
    );
    const pass = row.ok && hasBoth && bothAligned && (row.n_faces_raw || 0) >= 2;
    passStreak = pass ? passStreak + 1 : 0;

    const brief = (row.faces || [])
      .map((f) => `${f.decision || "skip"}@${f.top1_score ?? "-"}(${f.bbox_w}x${f.bbox_h})`)
      .join(" | ");
    console.log(
      `[MULTI] #${i + 1} n_raw=${row.n_faces_raw} ids=[${[...ids].join(",")}] ${brief} streak=${passStreak}/${NEED}${pass ? "" : " (reject)"}`
    );
    await page.screenshot({ path: join(OUT, `sample_${String(i + 1).padStart(2, "0")}.png`) });
    if (passStreak >= NEED) break;
    await page.waitForTimeout(1200);
  }

  const summary = {
    ts: new Date().toISOString(),
    expected_ids: [...EXPECTED],
    distance_m_approx: 2,
    webcam: 2,
    gallery_version: "facenet_aligned_v2",
    need_consecutive_pass: NEED,
    achieved_streak: passStreak,
    result: passStreak >= NEED ? "PASS" : "FAIL",
    samples,
    note:
      "PASS = 5 frames consecutivos com lab01 E lab02 identificados (score>=0.70, product alignment, n_faces_raw>=2).",
  };
  writeFileSync(join(OUT, "SUMMARY_multiperson.json"), JSON.stringify(summary, null, 2));
  console.log("[MULTI] RESULTADO", summary.result, `streak=${passStreak}/${NEED}`);
  console.log("========================================");
  console.log(" Browser aberto. Feche quando quiser.");
  console.log("========================================");
  await new Promise((resolve) => browser.on("disconnected", resolve));
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
