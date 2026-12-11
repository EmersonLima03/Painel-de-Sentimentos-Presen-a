/**
 * Monitor AO VIVO do estado da UI M2 — imprime só quando muda.
 * node live_monitor_m2.cjs
 */
const BASE = process.env.M2_UI_URL || "http://127.0.0.1:8765";
const { writeFileSync, mkdirSync } = require("node:fs");
const { join } = require("node:path");
const OUT = join(__dirname, "results", "ui_live");
mkdirSync(OUT, { recursive: true });

let lastKey = "";
let n = 0;

async function tick() {
  try {
    const st = await (await fetch(BASE + "/api/state")).json();
    const key = [
      st.phase,
      st.status_human,
      st.pose_ok,
      st.pose_guide,
      (st.samples || []).map((s) => s.step).join("+"),
      st.stable,
      st.yaw,
    ].join("|");
    if (key === lastKey) return;
    lastKey = key;
    n += 1;
    const row = {
      t: new Date().toISOString(),
      n,
      phase: st.phase,
      status: st.status_human,
      pose_ok: st.pose_ok,
      pose_guide: st.pose_guide,
      pose_hint: st.pose_hint,
      yaw: st.yaw,
      stable: `${st.stable}/${st.stable_needed}`,
      quality: st.quality_label,
      q: st.quality_score,
      samples: (st.samples || []).map((s) => `${s.step}@${s.quality}`),
      camera_ok: st.camera_ok,
      frame: st.frame_shape,
    };
    console.log("[monitor]", JSON.stringify(row));
    writeFileSync(join(OUT, "monitor_last.json"), JSON.stringify(row, null, 2));
    if (st.phase === "done" && (st.samples || []).length >= 4) {
      console.log("[monitor] OK enrollment completo com 4 amostras.");
    }
  } catch (e) {
    console.log("[monitor] erro", String(e.message || e));
  }
}

console.log("[monitor] ouvindo", BASE, "— Encerrar + Iniciar na UI para teste fresco");
setInterval(tick, 800);
tick();
