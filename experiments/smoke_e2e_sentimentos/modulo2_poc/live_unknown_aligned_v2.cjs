/**
 * Playwright AO VIVO — UNKNOWN (pessoa NÃO cadastrada).
 * node live_unknown_aligned_v2.cjs
 *
 * Pré: UI :8765, galeria facenet_aligned_v2 com lab01,
 *      OUTRA pessoa na USB XWF (#2) — NÃO o lab01.
 */
const { chromium } = require("playwright");
const { mkdirSync, writeFileSync } = require("node:fs");
const { join } = require("node:path");

const BASE = process.env.M2_UI_URL || "http://127.0.0.1:8765";
const OUT = join(__dirname, "results", "aligned_v2", "unknown_probe");
mkdirSync(OUT, { recursive: true });
const NEED = 5;

async function main() {
  console.log("[UNKNOWN] Abrindo Chromium headed");
  console.log("[UNKNOWN] IMPORTANTE: pessoa NÃO cadastrada na USB #2 (não use lab01)");
  const browser = await chromium.launch({ headless: false, args: ["--start-maximized"] });
  const page = await (await browser.newContext({ viewport: null })).newPage();
  await page.goto(BASE + "/?unknown=" + Date.now(), { waitUntil: "domcontentloaded", timeout: 60000 });
  await page.waitForSelector("#btnUnknown", { timeout: 15000 });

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

  console.log("[UNKNOWN] Ativando modo pessoa não cadastrada…");
  await page.locator("#btnUnknown").click();
  await page.waitForTimeout(2500);
  await page.screenshot({ path: join(OUT, "01_after_click.png"), fullPage: true });

  console.log("[UNKNOWN] Aguardando 10s — troque para a pessoa NÃO cadastrada…");
  for (let w = 0; w < 5; w++) {
    const st = await page.evaluate(async () => (await fetch("/api/state")).json());
    console.log(
      `[UNKNOWN] prep face_px=${JSON.stringify(st.face_px)} q=${st.quality_label} align=${st.alignment_mode || "-"}`
    );
    await page.waitForTimeout(2000);
  }

  const samples = [];
  let passStreak = 0;
  for (let i = 0; i < 24; i++) {
    const row = await page.evaluate(async () => {
      await fetch("/api/mode/unknown", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ webcam: 2 }),
      });
      const st = await (await fetch("/api/state")).json();
      const m = await (
        await fetch("/api/match", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ expected: "UNKNOWN", threshold: 0.7, margin: 0.1 }),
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
    });

    samples.push(row);
    const validFace =
      row.alignment_mode === "product_crop_aligned_face" &&
      Number(row.bbox_h) > 40 &&
      Number(row.face_score || 0) >= 0.55 &&
      (!row.n_faces_raw || row.n_faces_raw <= 2);
    const pass =
      validFace &&
      row.decision === "UNKNOWN" &&
      row.fail_test === false &&
      (row.score == null || Number(row.score) < 0.7);

    passStreak = pass ? passStreak + 1 : 0;
    console.log(
      `[UNKNOWN] #${i + 1} decision=${row.decision} top1=${row.top1_id} score=${row.score} bbox=${row.bbox_w}x${row.bbox_h} face_score=${row.face_score} fail_test=${row.fail_test} streak=${passStreak}/${NEED}${pass ? "" : " (reject)"}`
    );
    await page.screenshot({ path: join(OUT, `sample_${String(i + 1).padStart(2, "0")}.png`) });
    if (passStreak >= NEED) break;
    await page.waitForTimeout(1100);
  }

  const anyLab01 = samples.some((s) => s.decision === "lab01");
  const anyUnknown = samples.some((s) => s.decision === "UNKNOWN" && s.fail_test === false);
  let result = "FAIL";
  let reason = null;
  if (passStreak >= NEED) {
    result = "PASS";
  } else if (anyLab01 && !anyUnknown) {
    result = "NÃO TESTADO";
    reason = "Provável lab01 ainda na câmera (identity match). Precisa pessoa não cadastrada.";
  } else if (!samples.some((s) => s.bbox_h)) {
    result = "NÃO TESTADO";
    reason = "Sem rosto válido detectado.";
  }

  const summary = {
    ts: new Date().toISOString(),
    expected: "UNKNOWN",
    webcam: 2,
    camera: "XWF cam-web",
    gallery_version: "facenet_aligned_v2",
    alignment_required: "product_crop_aligned_face",
    need_consecutive_pass: NEED,
    achieved_streak: passStreak,
    result,
    reason,
    samples,
    note:
      "PASS = 5x consecutivos decision=UNKNOWN com rosto válido + product alignment + score<0.70. Não inventar pessoa.",
  };
  writeFileSync(join(OUT, "SUMMARY_unknown.json"), JSON.stringify(summary, null, 2));
  console.log("[UNKNOWN] RESULTADO", result, `streak=${passStreak}/${NEED}`, reason || "");
  console.log("========================================");
  console.log(" Browser aberto. Feche quando quiser.");
  console.log("========================================");
  await new Promise((resolve) => browser.on("disconnected", resolve));
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
