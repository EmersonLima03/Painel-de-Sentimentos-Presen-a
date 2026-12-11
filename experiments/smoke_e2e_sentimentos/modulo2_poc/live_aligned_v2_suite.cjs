/**
 * Co-teste físico aligned_v2 — UI headed, aguarda enrollment lab01 (4 poses),
 * depois recognize / UNKNOWN / 1m / 2m via API.
 *
 * NÃO inventa câmera: se não houver pessoa, marca NÃO TESTADO.
 *
 *   node live_aligned_v2_suite.cjs
 * Requer ui_server em :8765
 */
const { chromium } = require("playwright");
const { writeFileSync, mkdirSync, existsSync, readFileSync } = require("node:fs");
const { join } = require("node:path");

const BASE = process.env.M2_UI_URL || "http://127.0.0.1:8765";
const OUT = join(__dirname, "results", "aligned_v2");
const WEBCAM = String(process.env.M2_WEBCAM || "2");
const ENROLL_WAIT_MS = Number(process.env.M2_ENROLL_WAIT_MS || 240000);
mkdirSync(OUT, { recursive: true });

async function api(path, opts = {}) {
  const r = await fetch(BASE + path, {
    headers: { "Content-Type": "application/json", ...(opts.headers || {}) },
    ...opts,
  });
  const text = await r.text();
  let json = null;
  try {
    json = JSON.parse(text);
  } catch {
    json = { raw: text };
  }
  return { ok: r.ok, status: r.status, json };
}

async function getState() {
  const r = await api("/api/state");
  return r.json;
}

function dump(name, obj) {
  const p = join(OUT, `${name}.json`);
  writeFileSync(p, JSON.stringify(obj, null, 2), "utf8");
  console.log(`[v2] wrote ${p}`);
  return p;
}

async function waitEnrollDone(page, timeoutMs) {
  const t0 = Date.now();
  let last = null;
  while (Date.now() - t0 < timeoutMs) {
    last = await getState();
    const n = (last.samples || []).length;
    const phase = last.phase;
    console.log(
      `[v2] enroll… phase=${phase} samples=${n} align=${last.alignment_mode || "-"} err=${last.alignment_error || "-"} q=${last.quality_label}`
    );
    if (phase === "done" && n >= 4) {
      const allOk = (last.samples || []).every(
        (s) => s.alignment_mode === "product_crop_aligned_face" && s.valid_for_product_fidelity !== false
      );
      return { ok: allOk, state: last };
    }
    // rejeitar se alguma amostra sem alignment produto
    const bad = (last.samples || []).filter(
      (s) => s.npy && s.alignment_mode !== "product_crop_aligned_face"
    );
    if (bad.length) {
      return { ok: false, state: last, error: "sample_without_product_alignment", bad };
    }
    await page.waitForTimeout(2000);
  }
  return { ok: false, state: last, error: "timeout_enroll" };
}

async function matchOnce(expected, extra = {}) {
  return api("/api/match", {
    method: "POST",
    body: JSON.stringify({ expected, threshold: 0.7, margin: 0.1, ...extra }),
  });
}

async function streakMatch(expected, need, label) {
  const samples = [];
  let streak = 0;
  for (let i = 0; i < need * 4 && streak < need; i++) {
    const r = await matchOnce(expected);
    const j = r.json || {};
    samples.push({
      n: i + 1,
      decision: j.decision,
      score: j.top1_score,
      quality: j.quality,
      alignment_mode: j.alignment_mode,
      alignment_error: j.alignment_error,
      bbox_w: j.bbox_w,
      bbox_h: j.bbox_h,
      face_score: j.face_score,
      n_faces_raw: j.n_faces_raw,
      ok_http: r.ok,
    });
    const pass =
      j.ok &&
      j.alignment_mode === "product_crop_aligned_face" &&
      j.decision === expected &&
      (expected === "UNKNOWN" || (typeof j.top1_score === "number" && j.top1_score >= 0.7));
    streak = pass ? streak + 1 : 0;
    console.log(`[v2] ${label} i=${i + 1} decision=${j.decision} score=${j.top1_score} streak=${streak}/${need}`);
    await new Promise((r) => setTimeout(r, 400));
  }
  return {
    label,
    expected,
    need_consecutive_pass: need,
    achieved_streak: streak,
    result: streak >= need ? "PASS" : samples.some((s) => s.decision) ? "FAIL" : "NÃO TESTADO",
    samples,
  };
}

async function main() {
  const report = {
    ts: new Date().toISOString(),
    base: BASE,
    webcam: WEBCAM,
    gallery_version: "facenet_aligned_v2",
    alignment_required: "product_crop_aligned_face",
    steps: {},
  };

  console.log("[v2] Abrindo Chromium headed — posicione lab01 na USB cam-web (#2)");
  const browser = await chromium.launch({ headless: false, args: ["--start-maximized"] });
  const page = await (await browser.newContext({ viewport: null })).newPage();
  await page.goto(BASE + "/?aligned_v2=" + Date.now(), { waitUntil: "domcontentloaded", timeout: 60000 });
  await page.waitForSelector("#btnStart", { timeout: 15000 });

  await page.evaluate((idx) => {
    const sel = document.querySelector("#webcam");
    if (sel) sel.value = idx;
  }, WEBCAM);

  const startResp = page.waitForResponse((r) => r.url().includes("/api/session/start"), { timeout: 30000 }).catch(() => null);
  await page.locator("#btnStart").click();
  const sr = await startResp;
  const startBody = sr ? await sr.json().catch(() => null) : null;
  report.steps.start = { ok: !!(startBody && startBody.ok), body: startBody };
  dump("01_start", report.steps.start);

  if (!(startBody && startBody.ok)) {
    report.result = "NÃO TESTADO";
    report.reason = "camera_start_failed";
    dump("SUMMARY", report);
    await browser.close();
    process.exit(0);
  }

  console.log("[v2] Enrollment: frente → direita → esquerda → frente. Aguarde…");
  const enroll = await waitEnrollDone(page, ENROLL_WAIT_MS);
  report.steps.enroll = {
    ok: enroll.ok,
    error: enroll.error || null,
    n_samples: (enroll.state?.samples || []).length,
    samples: enroll.state?.samples || [],
    gallery_path: enroll.state?.gallery_path,
    alignment_modes: (enroll.state?.samples || []).map((s) => s.alignment_mode),
  };
  dump("02_enroll", report.steps.enroll);

  if (!enroll.ok) {
    report.result = enroll.error === "timeout_enroll" ? "NÃO TESTADO" : "FAIL";
    report.reason = enroll.error || "enroll_failed";
    dump("SUMMARY", report);
    await browser.close();
    process.exit(enroll.error === "timeout_enroll" ? 0 : 1);
  }

  // Recognize
  await api("/api/mode/recognize", { method: "POST", body: JSON.stringify({ webcam: Number(WEBCAM) }) });
  await page.waitForTimeout(1500);
  const recog = await streakMatch("lab01", 3, "recognize");
  report.steps.recognize = recog;
  dump("03_recognize", recog);

  // UNKNOWN — pessoa não cadastrada; se mesma pessoa, será FAIL (esperado documentar)
  console.log("[v2] UNKNOWN: se possível, outra pessoa; senão marque manualmente");
  await api("/api/mode/unknown", { method: "POST", body: JSON.stringify({ webcam: Number(WEBCAM) }) });
  await page.waitForTimeout(2000);
  const unk = await streakMatch("UNKNOWN", 3, "unknown");
  // Se lab01 ainda na frente, decision será lab01 → FAIL do teste UNKNOWN (honesto)
  report.steps.unknown = unk;
  dump("04_unknown", unk);

  // 1m
  await api("/api/mode/distance", {
    method: "POST",
    body: JSON.stringify({ webcam: Number(WEBCAM), distance_m: 1 }),
  });
  await page.waitForTimeout(1500);
  console.log("[v2] Distância 1m — posicione-se a ~1m");
  await page.waitForTimeout(4000);
  const d1 = await streakMatch("lab01", 5, "distance_1m");
  d1.distance_m = 1;
  report.steps.distance_1m = d1;
  dump("05_distance_1m", d1);

  // 2m
  await api("/api/mode/distance", {
    method: "POST",
    body: JSON.stringify({ webcam: Number(WEBCAM), distance_m: 2 }),
  });
  console.log("[v2] Distância 2m — posicione-se a ~2m");
  await page.waitForTimeout(5000);
  const d2 = await streakMatch("lab01", 5, "distance_2m");
  d2.distance_m = 2;
  report.steps.distance_2m = d2;
  dump("06_distance_2m", d2);

  report.result = "DONE";
  dump("SUMMARY", report);
  await page.screenshot({ path: join(OUT, "07_final.png"), fullPage: true });
  await browser.close();
  console.log("[v2] SUMMARY", JSON.stringify({
    enroll: report.steps.enroll.ok,
    recognize: recog.result,
    unknown: unk.result,
    d1: d1.result,
    d2: d2.result,
  }));
}

main().catch((e) => {
  console.error(e);
  process.exit(2);
});
