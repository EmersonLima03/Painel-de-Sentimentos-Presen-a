(() => {
  const $ = (id) => document.getElementById(id);
  const na = (v) => (v == null || v === "" ? "N/A" : v);

  let mode = "free"; // free | auto
  let checklistsRaw = { videos: {} };
  let scriptsRaw = { scripts: [] };
  let pollTimer = null;
  let uiPollMs = 800;

  // free observation
  let freeObserving = false;
  let freeStarted = null;
  let freeEnded = null;
  let freeTimeline = [];
  let freePrev = {};
  let freeSeen = emptySeen();
  let lastTracks = [];
  let productOnline = false;
  let snapshotOk = false;
  let videoOk = false;
  let lastSnapWall = null;
  let mjpegUrl = "http://127.0.0.1:8000/debug/mjpeg?camera_id=cam-web&overlay=1&fps=15";
  let snapLostStreak = 0;

  // auto test
  let autoRunning = false;
  let autoAbort = false;
  let autoSamples = [];
  let autoTransitions = [];
  let autoPrev = {};
  let autoPhase = null;
  let autoScript = null;
  let autoStarted = null;
  let autoCaptureTimer = null;
  let autoUiTimer = null;
  let autoPhaseIdx = -1;
  let autoPhaseEndsAt = 0;
  let autoTotalEndsAt = 0;
  let autoElapsedStart = 0;

  function emptySeen() {
    return {
      phone: new Set(),
      pose: new Set(),
      emotion: new Set(),
      drowsiness: new Set(),
      occlusion: new Set(),
      attention: new Set(),
      tracking: new Set(),
      identity: new Set(),
      student_ids: new Set(),
      track_ids: new Set(),
    };
  }

  function clock() {
    const d = new Date();
    return (
      d.toLocaleTimeString("pt-BR", { hour12: false }) +
      "." +
      String(d.getMilliseconds()).padStart(3, "0").slice(0, 1)
    );
  }

  function setDot(id, on, warn) {
    const el = $(id);
    el.className = "dot " + (warn ? "warn" : on ? "on" : "off");
  }

  function setVideoPreview(enable) {
    const img = $("livePreview");
    const ph = $("camPlaceholder");
    if (enable && productOnline) {
      if (!img.src || img.dataset.base !== mjpegUrl) {
        img.dataset.base = mjpegUrl;
        img.src = mjpegUrl;
      }
      img.onload = () => {
        videoOk = true;
        ph.classList.add("hidden");
        setDot("dotVideo", true);
        $("lblVideo").textContent = "RECEBENDO";
      };
      img.onerror = () => {
        videoOk = false;
        ph.classList.remove("hidden");
        setDot("dotVideo", false);
        $("lblVideo").textContent = "INDISPONÍVEL";
      };
    } else {
      videoOk = false;
      img.removeAttribute("src");
      img.dataset.base = "";
      ph.classList.remove("hidden");
      setDot("dotVideo", false);
      $("lblVideo").textContent = "INDISPONÍVEL";
    }
  }

  function updateConnUi() {
    setDot("dotProduct", productOnline);
    $("lblProduct").textContent = productOnline ? "ONLINE" : "OFFLINE";
    setDot("dotSnap", snapshotOk);
    $("lblSnap").textContent = snapshotOk ? "RECEBENDO" : "INDISPONÍVEL";
    $("offlineBanner").classList.toggle("hidden", productOnline);
    if (!productOnline) {
      $("offlineUrl").textContent = "http://127.0.0.1:8000/api/v1/live/debug-snapshot";
    }
    const canStart = snapshotOk && !autoRunning;
    $("btnStartAuto").disabled = !canStart;
    if (lastSnapWall) {
      $("lblLastSnap").textContent = new Date(lastSnapWall).toLocaleTimeString("pt-BR", { hour12: false });
      $("lblAge").textContent = Math.max(0, Date.now() - lastSnapWall) + " ms";
    } else {
      $("lblLastSnap").textContent = "—";
      $("lblAge").textContent = "—";
    }
  }

  async function refreshProductStatus() {
    try {
      const st = await fetch("/api/product_status").then((r) => r.json());
      productOnline = !!st.product_online;
      snapshotOk = !!st.snapshot_ok;
      if (st.mjpeg_url) mjpegUrl = st.mjpeg_url;
      if (st.snapshot_url) $("offlineUrl").textContent = st.snapshot_url;
      if (snapshotOk) lastSnapWall = Date.now();
      setVideoPreview(productOnline);
      updateConnUi();
      return st;
    } catch (e) {
      productOnline = false;
      snapshotOk = false;
      setVideoPreview(false);
      updateConnUi();
      return { product_online: false, snapshot_ok: false };
    }
  }

  function beep() {
    if (!$("beepToggle") || !$("beepToggle").checked) return;
    try {
      const ctx = new (window.AudioContext || window.webkitAudioContext)();
      const o = ctx.createOscillator();
      const g = ctx.createGain();
      o.connect(g);
      g.connect(ctx.destination);
      o.frequency.value = 880;
      g.gain.value = 0.05;
      o.start();
      setTimeout(() => {
        o.stop();
        ctx.close();
      }, 120);
    } catch (e) {
      /* ignore */
    }
  }

  function fmtObj(obj) {
    return Object.entries(obj)
      .map(([k, v]) => `${k}: ${na(v)}`)
      .join("\n");
  }

  function extractView(track) {
    const ident = track.identity && typeof track.identity === "object" ? track.identity : {};
    const phone = track.phone && typeof track.phone === "object" ? track.phone : {};
    const head = track.head_state && typeof track.head_state === "object" ? track.head_state : {};
    const expr = track.expression && typeof track.expression === "object" ? track.expression : {};
    const drow = track.drowsiness && typeof track.drowsiness === "object" ? track.drowsiness : {};
    const occ = track.face_occlusion && typeof track.face_occlusion === "object" ? track.face_occlusion : {};
    const attn = track.visual_attention && typeof track.visual_attention === "object" ? track.visual_attention : {};
    const idState = ident.identity_state != null ? ident.identity_state : null;
    const tid = track.track_id || track.person_track_id || "—";
    const sid = track.student_id != null ? track.student_id : ident.student_id;
    return {
      track_id: tid,
      student_id: sid,
      identity_state: idState,
      identity: {
        student_id: na(sid),
        full_name: na(track.full_name != null ? track.full_name : ident.full_name),
        identity_state: na(idState),
        confidence: na(
          ident.confidence != null
            ? ident.confidence
            : ident.identity_confidence != null
              ? ident.identity_confidence
              : track.identity_confidence != null
                ? track.identity_confidence
                : track.confidence
        ),
        face_confirmed: idState == null ? "N/A" : idState === "face_confirmed" ? "SIM (via identity_state)" : "NÃO",
      },
      tracking: {
        track_id: na(tid),
        state: na(
          track.tracking_state != null
            ? track.tracking_state
            : track.observability && track.observability.tracking_state
        ),
      },
      phone: { state: na(phone.state != null ? phone.state : phone.status) },
      pose: {
        state: na(head.state != null ? head.state : track.pose && track.pose.state),
        confidence: na(head.confidence),
      },
      emotion: {
        smoothed_state: na(expr.smoothed_state),
        normalized_state: na(expr.normalized_state),
        confidence: na(expr.confidence),
        provider: na(expr.provider || expr.backend),
      },
      drowsiness: { state: na(drow.state != null ? drow.state : drow.status) },
      occlusion: { state: na(occ.state) },
      attention: { state: na(attn.state != null ? attn.state : attn.status) },
      presence: { state: "N/A" },
      flat: {
        phone: phone.state != null ? phone.state : phone.status,
        pose: head.state != null ? head.state : track.pose && track.pose.state,
        emotion: expr.smoothed_state,
        drowsiness: drow.state != null ? drow.state : drow.status,
        occlusion: occ.state,
        attention: attn.state != null ? attn.state : attn.status,
        tracking:
          track.tracking_state != null
            ? track.tracking_state
            : track.observability && track.observability.tracking_state,
        identity_state: idState,
      },
    };
  }

  function pushEventRow(track, cat, estado) {
    const row = { t: clock(), track: String(track), categoria: cat, estado: String(estado) };
    freeTimeline.push(row);
    const tr = document.createElement("tr");
    tr.innerHTML = `<td>${row.t}</td><td>${row.track}</td><td>${row.categoria}</td><td>${row.estado}</td>`;
    $("eventBody").prepend(tr);
    while ($("eventBody").children.length > 250) $("eventBody").removeChild($("eventBody").lastChild);
  }

  function renderTracks(tracks) {
    lastTracks = tracks || [];
    if (!tracks || !tracks.length) {
      $("tracks").innerHTML = `<div class="empty">Nenhum track / snapshot vazio ou indisponível.</div>`;
      return;
    }
    $("tracks").innerHTML = tracks
      .map((tr) => {
        const v = extractView(tr);
        if (freeObserving) noteFree(v);
        return `<article class="track-card">
          <h3>Track ${v.track_id}</h3>
          <div class="block"><h4>IDENTIDADE</h4><pre>${fmtObj(v.identity)}</pre></div>
          <div class="block"><h4>TRACKING</h4><pre>${fmtObj(v.tracking)}</pre></div>
          <div class="block"><h4>PHONE</h4><pre>${fmtObj(v.phone)}</pre></div>
          <div class="block"><h4>POSE</h4><pre>${fmtObj(v.pose)}</pre></div>
          <div class="block"><h4>EMOTION</h4><pre>${fmtObj(v.emotion)}</pre></div>
          <div class="block"><h4>DROWSINESS</h4><pre>${fmtObj(v.drowsiness)}</pre></div>
          <div class="block"><h4>OCCLUSION</h4><pre>${fmtObj(v.occlusion)}</pre></div>
          <div class="block"><h4>ATTENTION</h4><pre>${fmtObj(v.attention)}</pre></div>
          <div class="block"><h4>PRESENCE</h4><pre>${fmtObj(v.presence)}</pre></div>
        </article>`;
      })
      .join("");
  }

  function noteFree(v) {
    const tid = v.track_id;
    const prev = freePrev[tid] || {};
    const pairs = [
      ["identity", v.flat.identity_state],
      ["phone", v.flat.phone],
      ["pose", v.flat.pose],
      ["emotion", v.flat.emotion],
      ["drowsiness", v.flat.drowsiness],
      ["occlusion", v.flat.occlusion],
      ["attention", v.flat.attention],
      ["tracking", v.flat.tracking],
    ];
    pairs.forEach(([cat, val]) => {
      if (val == null || val === "N/A") return;
      if (prev[cat] !== val) {
        pushEventRow(tid, cat, val);
        prev[cat] = val;
      }
      if (freeSeen[cat]) freeSeen[cat].add(String(val));
    });
    freePrev[tid] = prev;
    freeSeen.track_ids.add(String(tid));
    if (v.student_id) freeSeen.student_ids.add(String(v.student_id));
  }

  async function tickUi() {
    try {
      const r = await fetch("/api/snapshot");
      const j = await r.json();
      if (!j.ok) {
        productOnline = false;
        snapshotOk = false;
        snapLostStreak += 1;
        if (autoRunning) {
          $("guideLost").classList.remove("hidden");
          if (snapLostStreak === 1) pushEventRow("—", "snapshot", "SNAPSHOT PERDIDO · " + clock());
        }
        $("connStatus").textContent = "snapshot indisponível";
        $("connStatus").className = "status-pill bad";
        $("metaRow").textContent = (j.error || "snapshot indisponível") + (j.product_url ? " · " + j.product_url : "");
        if (!autoRunning) renderTracks([]);
        setVideoPreview(false);
        updateConnUi();
        return { ok: false, data: null, tracks: [] };
      }
      productOnline = true;
      snapshotOk = true;
      snapLostStreak = 0;
      lastSnapWall = Date.now();
      if (j.mjpeg_url) mjpegUrl = j.mjpeg_url;
      $("guideLost").classList.add("hidden");
      $("connStatus").textContent = autoRunning
        ? "teste automático · snapshot OK"
        : freeObserving
          ? "observando · snapshot OK"
          : "snapshot OK";
      $("connStatus").className = "status-pill ok";
      const d = j.data || {};
      const tracks = Array.isArray(d.tracks) ? d.tracks : [];
      $("metaRow").textContent = `updated_at: ${na(d.updated_at)} · tracks: ${tracks.length} · camera: ${na(
        d.camera_id
      )} · lat=${na(j.latency_ms)}ms`;
      renderTracks(tracks);
      setVideoPreview(true);
      updateConnUi();
      return { ok: true, data: d, tracks };
    } catch (e) {
      productOnline = false;
      snapshotOk = false;
      setVideoPreview(false);
      updateConnUi();
      $("connStatus").textContent = "snapshot indisponível";
      $("connStatus").className = "status-pill bad";
      return { ok: false, data: null, tracks: [], error: String(e) };
    }
  }

  function startUiPoll() {
    if (pollTimer) clearInterval(pollTimer);
    const sel = mode === "auto" ? $("pollMsAuto") : $("pollMsFree");
    uiPollMs = Math.max(500, Number(sel.value) || 800);
    tickUi();
    pollTimer = setInterval(tickUi, uiPollMs);
  }

  function setMode(next) {
    if (autoRunning) return;
    mode = next;
    $("btnModeFree").classList.toggle("active", mode === "free");
    $("btnModeAuto").classList.toggle("active", mode === "auto");
    $("toolbarFree").classList.toggle("hidden", mode !== "free");
    $("toolbarAuto").classList.toggle("hidden", mode !== "auto");
    $("guide").classList.toggle("hidden", mode !== "auto");
    if (mode !== "auto") {
      $("guide").classList.add("hidden");
      $("guideCountdown").classList.add("hidden");
    } else {
      $("guide").classList.remove("hidden");
      $("guideAction").textContent = "TESTE AUTOMÁTICO";
      $("guideInstruction").textContent = "Escolha o roteiro e clique INICIAR TESTE. Não mexa no PC durante a captura.";
      updateScriptChecklist();
    }
    updateConnUi();
    startUiPoll();
  }

  function resolveChecklist(key) {
    const videos = checklistsRaw.videos || {};
    if (!key || !videos[key]) return null;
    let entry = JSON.parse(JSON.stringify(videos[key]));
    const seen = new Set();
    while (entry.inherits) {
      if (seen.has(entry.inherits)) break;
      seen.add(entry.inherits);
      const base = videos[entry.inherits];
      if (!base) break;
      const scenario = entry.scenario || base.scenario;
      entry = Object.assign(JSON.parse(JSON.stringify(base)), {
        scenario,
        inherits: undefined,
        notes: (base.notes || []).concat(entry.notes || []),
        caveats: (base.caveats || []).concat(entry.caveats || []),
      });
    }
    return entry;
  }

  function renderChecklist(entry) {
    if (!entry) {
      $("checklistBody").innerHTML = `<p class="muted">Sem checklist.</p>`;
      return;
    }
    let html = `<div class="muted" style="margin-bottom:8px">${entry.scenario || ""}</div>`;
    [
      ["✅ Esperado", entry.expected || []],
      ["⚪ Permitido", entry.allowed || []],
      ["⛔ Não deve", entry.forbidden || []],
    ].forEach(([title, items]) => {
      if (!items.length) return;
      html += `<div style="margin-top:8px"><strong>${title}</strong></div>`;
      items.forEach((it) => {
        html += `<div class="cl-line">${it.label || it.id}</div>`;
      });
    });
    (entry.notes || []).forEach((n) => (html += `<div class="cl-line">ℹ ${n}</div>`));
    (entry.caveats || []).forEach((n) => (html += `<div class="cl-line">ℹ Ressalva: ${n}</div>`));
    $("checklistBody").innerHTML = html;
  }

  function matchItem(item, valuesSet) {
    const m = item.match;
    if (!m || item.guidance_only) return null; // null = orientation only
    const domain = m.domain;
    const map = {
      pose: "pose",
      phone: "phone",
      drowsiness: "drowsiness",
      occlusion: "occlusion",
      attention: "attention",
      emotion: "emotion",
      identity_state: "identity",
      student_id: "student_ids",
      track_id: "track_ids",
      face_confirmed: "identity",
    };
    const set = valuesSet[map[domain] || domain];
    if (!set) return false;
    const arr = [...set];
    if (m.any_non_na) return arr.some((v) => v && v !== "N/A");
    if (m.values && m.values.some((v) => set.has(String(v)))) return true;
    if (m.contains && m.contains.length) {
      return arr.some((val) => m.contains.some((c) => String(val).toLowerCase().includes(String(c).toLowerCase())));
    }
    if (m.special) return false;
    return false;
  }

  function compareChecklist(entry, seen) {
    if (!entry) return { items: [] };
    const items = [];
    const add = (bucket, list) => {
      (list || []).forEach((it) => {
        if (it.guidance_only || !it.match) {
          items.push({ bucket, label: it.label, label_status: "orientação" });
          return;
        }
        const hit = matchItem(it, seen);
        let st = "NÃO OBSERVADO";
        if (hit === true) st = bucket === "forbidden" ? "REVISAR" : "OBSERVADO";
        else if (bucket === "forbidden") st = "OBSERVADO"; // not seen forbidden = ok visually as OBSERVADO absence? User asked observado/não/revisar. Forbidden not seen = NÃO OBSERVADO (good). Forbidden seen = REVISAR.
        // fix: forbidden not hit => NÃO OBSERVADO (good that forbidden didn't appear)
        if (bucket === "forbidden") st = hit === true ? "REVISAR" : "NÃO OBSERVADO";
        if (bucket === "expected") st = hit === true ? "OBSERVADO" : "NÃO OBSERVADO";
        if (bucket === "allowed") st = hit === true ? "OBSERVADO" : "NÃO OBSERVADO";
        items.push({ bucket, label: it.label, label_status: st });
      });
    };
    add("expected", entry.expected);
    add("allowed", entry.allowed);
    add("forbidden", entry.forbidden);
    return { items, scenario: entry.scenario };
  }

  function updateScriptChecklist() {
    const id = $("scriptSelect").value;
    const sc = (scriptsRaw.scripts || []).find((s) => s.id === id);
    if (!sc) return;
    const entry = resolveChecklist(sc.checklist_key);
    renderChecklist(entry);
    const total = (sc.phases || []).reduce((a, p) => a + Number(p.seconds || 0), 0);
    $("guideInstruction").textContent = `${sc.label} · ${total}s (+ countdown ${sc.countdown_seconds || 5}s)`;
  }

  // ---- FREE MODE ----
  $("btnStartFree").onclick = () => {
    freeObserving = true;
    freeStarted = Date.now();
    freeEnded = null;
    freeTimeline = [];
    freePrev = {};
    freeSeen = emptySeen();
    $("eventBody").innerHTML = "";
    $("summaryPane").classList.add("hidden");
    pushEventRow("—", "sessão", `INÍCIO · ${$("scenarioInput").value.trim() || "livre"}`);
  };

  $("btnStopFree").onclick = () => {
    if (!freeObserving) return;
    freeObserving = false;
    freeEnded = Date.now();
    pushEventRow("—", "sessão", "FIM");
    const dur = ((freeEnded - freeStarted) / 1000).toFixed(1);
    const setList = (s) => ([...s].join(", ") || "—");
    const texto = [
      `Cenário: ${$("scenarioInput").value.trim() || "—"}`,
      `Duração: ${dur}s`,
      `Tracks: ${setList(freeSeen.track_ids)}`,
      `student_ids: ${setList(freeSeen.student_ids)}`,
      `Phone: ${setList(freeSeen.phone)}`,
      `Pose: ${setList(freeSeen.pose)}`,
      `Emotion: ${setList(freeSeen.emotion)}`,
      `Sem PASSOU/FALHOU`,
    ].join("\n");
    $("summaryPane").classList.remove("hidden");
    $("summaryBody").textContent = texto;
    window.__lastFreeSummary = { texto, duracao_s: Number(dur) };
  };

  async function exportFree(format) {
    const r = await fetch("/api/export", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        format,
        scenario: $("scenarioInput").value.trim(),
        started_at: freeStarted,
        ended_at: freeEnded || Date.now(),
        summary: window.__lastFreeSummary || {},
        timeline: freeTimeline,
        tracks_snapshot: lastTracks,
      }),
    });
    const d = await r.json();
    $("connStatus").textContent = d.ok ? `export: ${d.path}` : "export falhou";
  }

  // ---- AUTO MODE ----
  function sleep(ms) {
    return new Promise((r) => setTimeout(r, ms));
  }

  function recordSample(snap, phase) {
    const tLocal = new Date().toISOString();
    if (!snap || !snap.ok || !snap.tracks || !snap.tracks.length) {
      autoSamples.push({
        t_local: tLocal,
        updated_at: null,
        phase_id: phase && phase.id,
        phase_action: phase && phase.action,
        track_id: "N/A",
        student_id: "N/A",
        identity_state: "N/A",
        phone: "N/A",
        pose: "N/A",
        emotion: "N/A",
        drowsiness: "N/A",
        occlusion: "N/A",
        attention: "N/A",
        tracking: "N/A",
        presence: "N/A",
        snapshot_ok: false,
      });
      return;
    }
    snap.tracks.forEach((tr) => {
      const v = extractView(tr);
      const flat = v.flat;
      const tid = String(v.track_id);
      const prev = autoPrev[tid] || {};
      ["phone", "pose", "emotion", "drowsiness", "occlusion", "attention", "tracking", "identity_state"].forEach(
        (k) => {
          const val = flat[k === "identity_state" ? "identity_state" : k];
          if (val == null) return;
          if (prev[k] !== undefined && prev[k] !== val) {
            const trn = {
              t_local: tLocal,
              track: tid,
              categoria: k,
              de: prev[k],
              para: val,
            };
            autoTransitions.push(trn);
            pushEventRow(tid, k, `${prev[k]} → ${val}`);
          }
          prev[k] = val;
        }
      );
      autoPrev[tid] = prev;
      autoSamples.push({
        t_local: tLocal,
        updated_at: snap.data && snap.data.updated_at,
        phase_id: phase && phase.id,
        phase_action: phase && phase.action,
        track_id: tid,
        student_id: v.student_id != null ? v.student_id : "N/A",
        identity_state: na(flat.identity_state),
        phone: na(flat.phone),
        pose: na(flat.pose),
        emotion: na(flat.emotion),
        drowsiness: na(flat.drowsiness),
        occlusion: na(flat.occlusion),
        attention: na(flat.attention),
        tracking: na(flat.tracking),
        presence: "N/A",
        snapshot_ok: true,
      });
    });
  }

  function buildAutoSummary(script) {
    const seen = emptySeen();
    let miss = 0;
    let idFirst = null;
    let idLast = null;
    let switches = 0;
    const lastSid = {};
    autoSamples.forEach((s) => {
      if (!s.snapshot_ok) {
        miss += 1;
        return;
      }
      if (s.track_id && s.track_id !== "N/A") seen.track_ids.add(String(s.track_id));
      if (s.student_id && s.student_id !== "N/A") seen.student_ids.add(String(s.student_id));
      ["phone", "pose", "emotion", "drowsiness", "occlusion", "attention", "tracking"].forEach((k) => {
        if (s[k] && s[k] !== "N/A") seen[k].add(String(s[k]));
      });
      if (s.identity_state && s.identity_state !== "N/A") seen.identity.add(String(s.identity_state));
      if (!idFirst && s.identity_state && s.identity_state !== "N/A") idFirst = s.identity_state;
      if (s.identity_state && s.identity_state !== "N/A") idLast = s.identity_state;
      if (s.student_id && s.student_id !== "N/A") {
        if (lastSid[s.track_id] && lastSid[s.track_id] !== s.student_id) switches += 1;
        lastSid[s.track_id] = s.student_id;
      }
    });
    const dur = autoStarted ? (Date.now() - autoStarted) / 1000 : null;
    const entry = resolveChecklist(script.checklist_key);
    const cmp = compareChecklist(entry, seen);
    return {
      summary: {
        duracao_s: dur != null ? Math.round(dur * 10) / 10 : null,
        snapshots_coletados: autoSamples.length,
        snapshots_indisponiveis: miss,
        tracks_observados: [...seen.track_ids],
        student_ids: [...seen.student_ids],
        identity_inicial: idFirst,
        identity_final: idLast,
        trocas_identidade: switches,
        phone: [...seen.phone],
        pose: [...seen.pose],
        emotion: [...seen.emotion],
        drowsiness: [...seen.drowsiness],
        occlusion: [...seen.occlusion],
        attention: [...seen.attention],
        tracking: [...seen.tracking],
      },
      checklist_compare: cmp,
      seen,
    };
  }

  function showPhase(phase, phaseIdx, totalPhases) {
    autoPhase = phase;
    $("guide").classList.remove("done");
    $("guide").classList.toggle("action-phase", phase.kind === "action");
    $("guideAction").textContent = phase.action || "MANTENHA";
    $("guideInstruction").textContent = phase.instruction || "";
    $("guidePhase").textContent = `${phaseIdx + 1}/${totalPhases} · ${phase.id}`;
  }

  async function runAutoTest() {
    $("blockStart").classList.add("hidden");
    const st = await refreshProductStatus();
    if (!st.snapshot_ok) {
      $("blockStart").classList.remove("hidden");
      $("btnStartAuto").disabled = true;
      return;
    }

    const id = $("scriptSelect").value;
    autoScript = (scriptsRaw.scripts || []).find((s) => s.id === id);
    if (!autoScript) {
      alert("Selecione um roteiro");
      return;
    }
    autoRunning = true;
    autoAbort = false;
    autoSamples = [];
    autoTransitions = [];
    autoPrev = {};
    snapLostStreak = 0;
    $("eventBody").innerHTML = "";
    $("summaryPane").classList.add("hidden");
    $("checklistResult").classList.add("hidden");
    $("guideLost").classList.add("hidden");
    $("btnStartAuto").disabled = true;

    const countdown = Number(autoScript.countdown_seconds || 5);
    const phases = autoScript.phases || [];
    const pollMs = Math.max(500, Number($("pollMsAuto").value) || 800);

    $("guide").classList.remove("hidden");
    $("guideCountdown").classList.remove("hidden");
    $("guideAction").textContent = "PREPARE-SE";
    $("guideInstruction").textContent = autoScript.label;
    $("guideElapsed").textContent = "0";
    $("guidePhaseLeft").textContent = "—";
    $("guideTotalLeft").textContent = "—";
    $("guidePhase").textContent = "countdown";

    for (let c = countdown; c >= 1; c--) {
      if (autoAbort) break;
      $("guideCountdown").textContent = String(c);
      $("guideAction").textContent = "PREPARE-SE";
      beep();
      await sleep(1000);
    }
    $("guideCountdown").classList.add("hidden");
    if (autoAbort) {
      finishAuto(true);
      return;
    }

    autoStarted = Date.now();
    beep();
    pushEventRow("—", "sessão", `INÍCIO TESTE · ${autoScript.label}`);

    // captura em paralelo — NÃO bloquear início das fases
    const capture = async () => {
      if (!autoRunning) return;
      const snap = await tickUi();
      recordSample(
        {
          ok: snap.ok,
          data: snap.data,
          tracks: snap.tracks || (snap.data && snap.data.tracks) || [],
        },
        autoPhase
      );
    };
    autoCaptureTimer = setInterval(capture, pollMs);
    capture(); // fire-and-forget

    for (let i = 0; i < phases.length; i++) {
      if (autoAbort) break;
      const phase = phases[i];
      showPhase(phase, i, phases.length);
      beep();
      autoPhaseEndsAt = Date.now() + Number(phase.seconds || 0) * 1000;
      while (Date.now() < autoPhaseEndsAt) {
        if (autoAbort) break;
        const leftPhase = Math.max(0, Math.ceil((autoPhaseEndsAt - Date.now()) / 1000));
        const elapsed = Math.floor((Date.now() - autoStarted) / 1000);
        const remainPhases = phases.slice(i + 1).reduce((a, p) => a + Number(p.seconds || 0), 0);
        $("guidePhaseLeft").textContent = String(leftPhase);
        $("guideTotalLeft").textContent = String(leftPhase + remainPhases);
        $("guideElapsed").textContent = String(elapsed);
        await sleep(200);
      }
    }

    if (autoCaptureTimer) {
      clearInterval(autoCaptureTimer);
      autoCaptureTimer = null;
    }

    $("guideAction").textContent = "TESTE CONCLUÍDO";
    $("guideInstruction").textContent = "Pode voltar ao computador.";
    $("guide").classList.add("done");
    $("guide").classList.remove("action-phase");
    beep();
    pushEventRow("—", "sessão", "FIM TESTE");

    await finishAuto(false);
  }

  async function finishAuto(aborted) {
    autoRunning = false;
    updateConnUi();
    if (autoCaptureTimer) {
      clearInterval(autoCaptureTimer);
      autoCaptureTimer = null;
    }
    if (aborted) {
      $("guideAction").textContent = "TESTE ABORTADO";
      $("guideCountdown").classList.add("hidden");
      return;
    }
    const built = buildAutoSummary(autoScript);
    const texto = [
      `Cenário: ${autoScript.label}`,
      `Duração: ${built.summary.duracao_s}s`,
      `Snapshots: ${built.summary.snapshots_coletados} (indisponíveis: ${built.summary.snapshots_indisponiveis})`,
      `Tracks: ${(built.summary.tracks_observados || []).join(", ") || "—"}`,
      `student_ids: ${(built.summary.student_ids || []).join(", ") || "—"}`,
      `Identidade: ${built.summary.identity_inicial} → ${built.summary.identity_final}`,
      `Trocas ID: ${built.summary.trocas_identidade}`,
      `Phone: ${(built.summary.phone || []).join(", ") || "—"}`,
      `Pose: ${(built.summary.pose || []).join(", ") || "—"}`,
      `Emotion: ${(built.summary.emotion || []).join(", ") || "—"}`,
      `Drowsiness: ${(built.summary.drowsiness || []).join(", ") || "—"}`,
      `Occlusion: ${(built.summary.occlusion || []).join(", ") || "—"}`,
      `Attention: ${(built.summary.attention || []).join(", ") || "—"}`,
      ``,
      `Checklist:`,
      ...(built.checklist_compare.items || []).map((i) => `  [${i.label_status}] ${i.bucket}: ${i.label}`),
      ``,
      `Labels: OBSERVADO / NÃO OBSERVADO / REVISAR — sem PASSOU/FALHOU`,
    ].join("\n");
    $("summaryPane").classList.remove("hidden");
    $("summaryBody").textContent = texto;

    let html = `<h4>Resultado checklist</h4>`;
    (built.checklist_compare.items || []).forEach((i) => {
      html += `<div class="cl-line">[${i.label_status}] ${i.label}</div>`;
    });
    $("checklistResult").innerHTML = html;
    $("checklistResult").classList.remove("hidden");

    const r = await fetch("/api/export_auto", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        scenario_id: autoScript.id,
        scenario: autoScript.label,
        script: autoScript,
        poll_ms: Number($("pollMsAuto").value) || 800,
        started_at: autoStarted,
        ended_at: Date.now(),
        countdown_seconds: autoScript.countdown_seconds,
        samples: autoSamples,
        transitions: autoTransitions,
        summary: built.summary,
        checklist_compare: built.checklist_compare,
      }),
    });
    const d = await r.json();
    if (d.ok && d.paths) {
      $("exportPaths").textContent = `Arquivos: ${d.paths.json} | ${d.paths.csv} | ${d.paths.summary_md}`;
      $("connStatus").textContent = "teste exportado";
    } else {
      $("exportPaths").textContent = "export falhou";
    }
  }

  $("btnStartAuto").onclick = () => {
    if (autoRunning) return;
    if (!snapshotOk) {
      $("blockStart").classList.remove("hidden");
      return;
    }
    runAutoTest();
  };
  $("btnAbortAuto").onclick = () => {
    autoAbort = true;
  };
  $("btnRetryConn").onclick = () => refreshProductStatus().then(() => tickUi());
  $("btnRetryStart").onclick = () => {
    $("blockStart").classList.add("hidden");
    refreshProductStatus().then((st) => {
      if (st.snapshot_ok) runAutoTest();
      else $("blockStart").classList.remove("hidden");
    });
  };

  $("btnModeFree").onclick = () => setMode("free");
  $("btnModeAuto").onclick = () => setMode("auto");
  $("btnExportJson").onclick = () => exportFree("json");
  $("btnExportCsv").onclick = () => exportFree("csv");
  $("pollMsFree").onchange = () => startUiPoll();
  $("pollMsAuto").onchange = () => startUiPoll();
  $("checklistSelect").onchange = () => renderChecklist(resolveChecklist($("checklistSelect").value));
  $("scriptSelect").onchange = () => updateScriptChecklist();

  Promise.all([fetch("/api/checklists").then((r) => r.json()), fetch("/api/scripts").then((r) => r.json())])
    .then(([cl, sc]) => {
      checklistsRaw = cl || { videos: {} };
      scriptsRaw = sc || { scripts: [] };
      Object.keys(checklistsRaw.videos || {}).forEach((k) => {
        const opt = document.createElement("option");
        opt.value = k;
        opt.textContent = `${checklistsRaw.videos[k].scenario || k} (${k})`;
        $("checklistSelect").appendChild(opt);
        const h = document.createElement("option");
        h.value = checklistsRaw.videos[k].scenario || k;
        $("scenarioHints").appendChild(h);
      });
      (scriptsRaw.scripts || []).forEach((s) => {
        const opt = document.createElement("option");
        opt.value = s.id;
        const total = (s.phases || []).reduce((a, p) => a + Number(p.seconds || 0), 0);
        opt.textContent = `${s.label} (${total}s)`;
        $("scriptSelect").appendChild(opt);
      });
      updateScriptChecklist();
    })
    .catch(() => {});

  setInterval(() => {
    if (lastSnapWall) $("lblAge").textContent = Math.max(0, Date.now() - lastSnapWall) + " ms";
  }, 250);

  refreshProductStatus().then(() => setMode("free"));
})();
