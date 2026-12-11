#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Validação de IDENTIDADE REAL end-to-end (sem stub, sem track forçado).

Usa o mesmo caminho do app live:
  frame → YuNet → FaceNet embed → FAISS/cosine na base face_embeddings
       → matches com student_id → ByteTrack → IdentityBinding → analytics

NÃO cria cadastro, NÃO gera embeddings, NÃO altera thresholds/código de produto.
NÃO chama process_frame (evita check-in/attendance).
NÃO persiste frames/fotos.
"""

from __future__ import annotations

import json
import os
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import cv2

ROOT = Path(__file__).resolve().parents[1]
PRESENCA = ROOT.parents[1]
INPUT = ROOT / "input"
OUT = ROOT / "output" / "identity_real_e2e"

sys.path.insert(0, str(PRESENCA))
os.chdir(PRESENCA)

# Obrigatório: mesmo modo real do app (default SIMULATION=true quebraria FaceNet↔DB)
os.environ["SIMULATION"] = "false"
os.environ["REAL"] = "true"
os.environ.pop("EXPRESSION_EMOTION_BACKEND", None)
os.environ.setdefault("PRESENCA_CONFIG_OVERLAY", "config.tri.yaml")
os.environ.setdefault("SQLITE_PATH", str(PRESENCA / "data" / "dulino_edge.db"))


def _build_stack():
    from app.config import reload_settings
    from app.db.init_db import get_session, init_database
    from app.db.repo import (
        AttendanceRepository,
        EventRepository,
        FaceEmbeddingRepository,
        StudentRepository,
    )
    from app.pipeline.analytics_track import RealtimeAnalyticsEngine
    from app.vision.face_pipeline import FacePipeline
    from app.pipeline.presence import PresencePipeline
    from app.vision.detector import create_detector
    from app.vision.embedder import create_embedder
    from app.vision.matcher import (
        FAISSMatcher,
        FaceMatcher,
        load_embeddings_from_face_embeddings,
    )
    from app.vision.person_tracker import create_person_tracker

    settings = reload_settings()
    init_database()
    session = get_session()

    emb_repo = FaceEmbeddingRepository(session)
    face_rows = emb_repo.get_all_active_embeddings(school_id=settings.school_id)
    embeddings = load_embeddings_from_face_embeddings(face_rows)
    student_ids = sorted({e[0] for e in embeddings})

    # Nomes (somente leitura) para relatório — sem novos embeds
    name_by_id: Dict[str, str] = {}
    try:
        stu_repo = StudentRepository(session)
        for sid in student_ids:
            st = stu_repo.get_student(sid)
            if st is not None:
                name_by_id[sid] = getattr(st, "full_name", None) or sid
    except Exception:
        pass

    matcher_name = "FAISSMatcher"
    try:
        dim = len(embeddings[0][1]) if embeddings else 512
        matcher = FAISSMatcher(embeddings, dim=dim)
    except Exception as e:
        matcher_name = f"FaceMatcher_fallback({e})"
        matcher = FaceMatcher(embeddings)

    detector = create_detector()
    embedder = create_embedder()
    embedder_name = type(embedder).__name__
    face_pipeline = FacePipeline(detector=detector, embedder=embedder)

    event_repo = EventRepository(session)
    attendance_repo = AttendanceRepository(session)

    camera_id = "identity-real-e2e"
    presence = PresencePipeline(
        detector=detector,
        embedder=embedder,
        matcher=matcher,
        event_repo=event_repo,
        attendance_repo=attendance_repo,
        face_embedding_repo=emb_repo,
        camera_id=camera_id,
        room_id=getattr(settings, "room_id", None)
        or (settings.cameras[0].room_id if settings.cameras else "DEV"),
        device_id=settings.device_id,
        school_id=settings.school_id,
        face_pipeline=face_pipeline,
    )
    # Sem sessão ativa → recognize_frame_for_overlay não gera check-in

    tracker = create_person_tracker(
        camera_id=camera_id,
        prefer_bytetrack=True,
        model_path=str(getattr(settings, "person_tracking_model_path", None) or "yolov8n.pt"),
        ttl_seconds=float(getattr(settings, "person_tracking_ttl_seconds", 8.0) or 8.0),
        max_time_lost_seconds=float(getattr(settings, "person_tracking_max_time_lost_seconds", 8.0) or 8.0),
        weak_max_time_lost_seconds=float(
            getattr(settings, "person_tracking_weak_max_time_lost_seconds", 2.0) or 2.0
        ),
        minimum_detection_confidence=float(
            getattr(settings, "person_tracking_min_detection_confidence", 0.40) or 0.40
        ),
        minimum_reassociation_iou=float(
            getattr(settings, "person_tracking_min_reassociation_iou", 0.30) or 0.30
        ),
        maximum_center_distance_ratio=float(
            getattr(settings, "person_tracking_max_center_distance_ratio", 0.35) or 0.35
        ),
        tracker_yaml=getattr(settings, "person_tracking_bytetrack_yaml", None),
    )
    tracker_backend = str((getattr(tracker, "last_debug", {}) or {}).get("tracker_backend") or "unknown")

    eng = RealtimeAnalyticsEngine(settings)

    meta = {
        "sqlite_path": str(settings.sqlite_path),
        "school_id": settings.school_id,
        "device_id": settings.device_id,
        "embedder_class": embedder_name,
        "embedder_backend_config": getattr(settings, "vision_embedder_backend", None),
        "matcher": matcher_name,
        "n_templates": len(embeddings),
        "n_student_ids": len(student_ids),
        "student_ids_available": student_ids,
        "name_by_id": name_by_id,
        "presence_threshold": float(settings.presence_threshold),
        "presence_th_on": float(settings.presence_th_on),
        "presence_th_off": float(settings.presence_th_off),
        "presence_match_margin": float(settings.presence_match_margin),
        "identity_minimum_new_confidence": float(settings.identity_minimum_new_confidence),
        "identity_minimum_margin": float(
            getattr(settings, "identity_minimum_margin", 0.10) or 0.10
        ),
        "simulation_env": os.environ.get("SIMULATION"),
        "real_env": os.environ.get("REAL"),
        "tracker_prefer_bytetrack": True,
        "injected_track_id": False,
        "stub_matches": False,
        "note": "PresencePipeline.recognize_frame_for_overlay + create_person_tracker + analytics; sem process_frame/attendance",
    }
    return settings, presence, tracker, eng, camera_id, meta


def _enrich_matches(matches: List[dict], name_by_id: Dict[str, str]) -> List[dict]:
    out = []
    for m in matches:
        mm = dict(m)
        sid = mm.get("student_id")
        if sid and not mm.get("full_name"):
            mm["full_name"] = name_by_id.get(sid)
        out.append(mm)
    return out


def run_video(
    video: Path,
    *,
    presence,
    tracker,
    eng,
    camera_id: str,
    meta: Dict[str, Any],
    sample_hz: float = 2.0,
) -> Dict[str, Any]:
    name_by_id = meta.get("name_by_id") or {}
    cap = cv2.VideoCapture(str(video))
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 25.0)
    every = max(1, int(round(fps / sample_hz)))
    samples: List[dict] = []
    events: List[dict] = []
    prev = {
        "student_id": None,
        "identity_state": None,
        "track_id": None,
        "tracking_state": None,
        "face_confirmed": None,
    }
    idx = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        if idx % every == 0:
            t = idx / fps
            # Recognition REAL (mesmo path do overlay live)
            raw_matches = presence.recognize_frame_for_overlay(frame)
            matches = _enrich_matches(raw_matches or [], name_by_id)
            boxes = []
            for m in matches:
                bb = m.get("bbox")
                if bb and len(bb) >= 4:
                    boxes.append((float(bb[0]), float(bb[1]), float(bb[2]), float(bb[3])))

            persons = tracker.update([], frame, t)
            dbg = dict(getattr(tracker, "last_debug", {}) or {})
            tracks = eng.process_camera(
                camera_id=camera_id,
                frame=frame,
                matches=matches,
                boxes=boxes,
                person_tracks=persons or None,
                person_tracker_debug=dbg,
                now=t,
            )
            tr = tracks[0] if tracks else {}
            if len(tracks) > 1:

                def _area(tt):
                    bb = tt.get("person_bbox") or tt.get("bbox") or [0, 0, 0, 0]
                    return float(bb[2]) * float(bb[3]) if len(bb) >= 4 else 0.0

                tr = max(tracks, key=_area)

            ident = tr.get("identity") or {}
            sid = tr.get("student_id") or ident.get("student_id")
            id_state = ident.get("identity_state") or ident.get("source") or "unknown"
            face_confirmed = bool(sid) and str(id_state) == "face_confirmed"
            # fallback: binding may use face_confirmed flag
            if ident.get("face_confirmed") is not None:
                face_confirmed = bool(ident.get("face_confirmed"))

            # Best match from recognition this frame (evidence of non-stub)
            best_m = None
            for m in matches:
                if m.get("student_id"):
                    if best_m is None or float(m.get("confidence") or 0) > float(
                        best_m.get("confidence") or 0
                    ):
                        best_m = m
            if best_m is None and matches:
                best_m = max(matches, key=lambda m: float(m.get("confidence") or 0))

            row = {
                "t": round(t, 3),
                "n_matches": len(matches),
                "match_student_ids": [m.get("student_id") for m in matches],
                "match_confidences": [round(float(m.get("confidence") or 0), 4) for m in matches],
                "match_margins": [m.get("margin") for m in matches],
                "best_match_student_id": (best_m or {}).get("student_id"),
                "best_match_confidence": round(float((best_m or {}).get("confidence") or 0), 4)
                if best_m
                else None,
                "best_match_margin": (best_m or {}).get("margin"),
                "best_match_provavel": (best_m or {}).get("provável")
                if best_m
                else (best_m or {}).get("provavel"),
                "person_track_id": tr.get("person_track_id") or tr.get("track_id"),
                "tracking_state": tr.get("tracking_state"),
                "tracker_backend": dbg.get("tracker_backend"),
                "n_person_tracks": len(persons or []),
                "student_id": sid,
                "full_name": (tr.get("full_name") or ident.get("full_name")),
                "identity_state": id_state,
                "face_confirmed": face_confirmed,
                "identity_source": ident.get("source") or ident.get("identity_source"),
                "face_visible": ident.get("face_visible"),
                "body_detected": (tr.get("observability") or {}).get("body_detected"),
            }
            samples.append(row)

            # Eventos de transição
            def _chg(key, label=None):
                cur = row.get(key)
                if prev[key] != cur:
                    events.append(
                        {
                            "t": row["t"],
                            "event": label or f"{key}_changed",
                            "from": prev[key],
                            "to": cur,
                            "student_id": sid,
                            "track_id": row["person_track_id"],
                            "identity_state": id_state,
                        }
                    )
                    prev[key] = cur

            _chg("student_id")
            _chg("identity_state")
            _chg("track_id", "person_track_id_changed")
            # fix key name
            if prev["track_id"] != row["person_track_id"]:
                # already handled if we sync
                pass
            prev["track_id"] = row["person_track_id"]
            if prev["tracking_state"] != row["tracking_state"]:
                events.append(
                    {
                        "t": row["t"],
                        "event": "tracking_state_changed",
                        "from": prev["tracking_state"],
                        "to": row["tracking_state"],
                        "student_id": sid,
                        "track_id": row["person_track_id"],
                    }
                )
                prev["tracking_state"] = row["tracking_state"]
            if prev["face_confirmed"] != face_confirmed:
                events.append(
                    {
                        "t": row["t"],
                        "event": "face_confirmed_changed",
                        "from": prev["face_confirmed"],
                        "to": face_confirmed,
                        "student_id": sid,
                        "track_id": row["person_track_id"],
                    }
                )
                prev["face_confirmed"] = face_confirmed

            if len(samples) % 20 == 0:
                print(
                    f"  t={t:.1f}s tid={row['person_track_id']} sid={sid} "
                    f"id={id_state} conf={row['best_match_confidence']} "
                    f"backend={row['tracker_backend']}",
                    flush=True,
                )
        idx += 1
    cap.release()

    sids = [s.get("student_id") for s in samples if s.get("student_id")]
    match_sids = [s.get("best_match_student_id") for s in samples if s.get("best_match_student_id")]
    first_id = next((s for s in samples if s.get("student_id")), None)
    first_match = next((s for s in samples if s.get("best_match_student_id")), None)
    unique_tracks = sorted({s.get("person_track_id") for s in samples if s.get("person_track_id")})
    unique_students = sorted({x for x in sids if x})
    unique_match_students = sorted({x for x in match_sids if x})

    # Trocas de aluno (mudança de student_id não-nulo → outro não-nulo)
    swaps = []
    last_sid = None
    for s in samples:
        cur = s.get("student_id")
        if cur and last_sid and cur != last_sid:
            swaps.append({"t": s["t"], "from": last_sid, "to": cur})
        if cur:
            last_sid = cur

    backends = Counter(s.get("tracker_backend") for s in samples)

    summary = {
        "video": str(video),
        "sample_count": len(samples),
        "unique_person_track_ids": unique_tracks,
        "n_unique_tracks": len(unique_tracks),
        "unique_student_ids_bound": unique_students,
        "unique_student_ids_matched": unique_match_students,
        "student_id_counts": Counter(s.get("student_id") for s in samples).most_common(),
        "identity_state_counts": Counter(s.get("identity_state") for s in samples).most_common(),
        "face_confirmed_counts": Counter(s.get("face_confirmed") for s in samples).most_common(),
        "tracker_backend_counts": backends.most_common(),
        "first_match_t": first_match["t"] if first_match else None,
        "first_match_student_id": first_match["best_match_student_id"] if first_match else None,
        "first_match_confidence": first_match["best_match_confidence"] if first_match else None,
        "first_bound_t": first_id["t"] if first_id else None,
        "first_bound_student_id": first_id["student_id"] if first_id else None,
        "first_bound_identity_state": first_id["identity_state"] if first_id else None,
        "n_identity_swaps": len(swaps),
        "identity_swaps": swaps,
        "n_events": len(events),
        "stub_evidence": {
            "any_fabricated_stu_gt": any(
                x == "stu-gt" for x in unique_students + unique_match_students
            ),
            "forced_track_ids": [
                tid
                for tid in unique_tracks
                if tid
                and (
                    "tri-manual" in str(tid)
                    or str(tid).startswith("new6-")
                    or str(tid) in ("p5-1", "ex-1", "c1")
                )
            ],
        },
    }
    return {"meta": meta, "summary": summary, "events": events, "samples": samples}


def baseline_pass(result: Dict[str, Any]) -> Dict[str, Any]:
    s = result["summary"]
    m = result["meta"]
    reasons = []
    ok = True
    if m.get("n_templates", 0) <= 0:
        ok = False
        reasons.append("no_embeddings_loaded")
    if s.get("first_match_student_id") is None:
        ok = False
        reasons.append("no_real_match")
    if s.get("first_bound_student_id") is None:
        ok = False
        reasons.append("no_student_id_bound_to_track")
    if s.get("stub_evidence", {}).get("any_fabricated_stu_gt"):
        ok = False
        reasons.append("fabricated_stu_gt")
    if s.get("stub_evidence", {}).get("forced_track_ids"):
        ok = False
        reasons.append("forced_track_id_pattern")
    # estabilidade: um único student_id dominante quando há bind
    bound = [x for x, _ in s.get("student_id_counts") or [] if x]
    if len(bound) > 1:
        # múltiplos alunos bound = falha
        ok = False
        reasons.append(f"multiple_bound_students:{bound}")
    if s.get("n_identity_swaps", 0) > 0:
        ok = False
        reasons.append("identity_swap_in_baseline")
    # face_confirmed em algum momento
    fc = dict(s.get("face_confirmed_counts") or [])
    if not fc.get(True):
        # ainda pode ser body_continuity com student_id — exigir ao menos student_id bound
        id_states = dict(s.get("identity_state_counts") or {})
        if not any(k in id_states for k in ("face_confirmed", "body_continuity")):
            ok = False
            reasons.append("no_face_confirmed_or_body_continuity")
    return {"pass": ok, "reasons": reasons}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    print("=== Building REAL identity stack ===", flush=True)
    settings, presence, tracker, eng, camera_id, meta = _build_stack()
    print(json.dumps({k: v for k, v in meta.items() if k != "name_by_id"}, indent=2), flush=True)
    (OUT / "STACK_META.json").write_text(
        json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    if meta["n_templates"] <= 0:
        print("FAIL: RUNNER_NAO_EXERCITA_RECONHECIMENTO_REAL — zero embeddings", flush=True)
        return 2

    baseline = INPUT / "EXseria.mp4"
    if not baseline.is_file():
        baseline = INPUT / "EXpositiva_v2.mp4"
    if not baseline.is_file():
        print("FAIL: baseline video missing", flush=True)
        return 2

    print(f"\n=== ETAPA 1 BASELINE: {baseline.name} ===", flush=True)
    # fresh tracker/engine per video — rebuild tracker+engine, keep presence/matcher
    from app.pipeline.analytics_track import RealtimeAnalyticsEngine
    from app.vision.person_tracker import create_person_tracker

    def fresh(cam_suffix: str):
        cam = f"{camera_id}-{cam_suffix}"
        tr = create_person_tracker(
            camera_id=cam,
            prefer_bytetrack=True,
            model_path=str(getattr(settings, "person_tracking_model_path", None) or "yolov8n.pt"),
            ttl_seconds=8.0,
            max_time_lost_seconds=8.0,
            weak_max_time_lost_seconds=2.0,
            minimum_detection_confidence=0.40,
            minimum_reassociation_iou=0.30,
            maximum_center_distance_ratio=0.35,
            tracker_yaml=getattr(settings, "person_tracking_bytetrack_yaml", None),
        )
        # Reset presence face-track cache between videos
        try:
            presence.tracker = type(presence.tracker)(
                ttl_seconds=getattr(presence.tracker, "ttl_seconds", 2.5),
                iou_threshold=getattr(presence.tracker, "iou_threshold", 0.35),
                max_tracks=16,
            )
        except Exception:
            pass
        return tr, RealtimeAnalyticsEngine(settings), cam

    tr, eng2, cam = fresh("baseline")
    base_res = run_video(baseline, presence=presence, tracker=tr, eng=eng2, camera_id=cam, meta=meta)
    # fill tracker backend after first update
    base_res["meta"]["tracker_backend_observed"] = (
        base_res["summary"]["tracker_backend_counts"][0][0]
        if base_res["summary"]["tracker_backend_counts"]
        else None
    )
    (OUT / f"BASELINE_{baseline.stem}.json").write_text(
        json.dumps(base_res, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    verdict = baseline_pass(base_res)
    print("BASELINE verdict:", json.dumps(verdict, ensure_ascii=False), flush=True)
    print("BASELINE summary:", json.dumps(base_res["summary"], ensure_ascii=False, indent=2), flush=True)

    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "stack": {k: v for k, v in meta.items() if k != "name_by_id"},
        "baseline_video": baseline.name,
        "baseline_verdict": verdict,
        "baseline_summary": base_res["summary"],
        "stage2": None,
    }

    if not verdict["pass"]:
        # Classify
        if meta["n_templates"] <= 0 or "Simulation" in str(meta.get("embedder_class")):
            kind = "RUNNER_NAO_EXERCITA_RECONHECIMENTO_REAL"
        else:
            kind = "RECONHECIMENTO_REAL_FALHOU_NO_BASELINE"
        report["stop_class"] = kind
        report["stop_reasons"] = verdict["reasons"]
        (OUT / "RELATORIO_IDENTITY_REAL_E2E.json").write_text(
            json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        _write_md(report, stage2_rows=None)
        print(f"\nPARE: {kind}", flush=True)
        return 1

    # ETAPA 2
    stage2_videos = [
        "HEADDOWN_rosto_invisivel_corpo_presente.mp4",
        "Iperfil.mp4",
        "L_uma_mao_cobrindo_rosto.mp4",
        "K_duas_maos_cobrindo_rosto.mp4",
    ]
    stage2 = {}
    for name in stage2_videos:
        path = INPUT / name
        if not path.is_file():
            stage2[name] = {"missing": True}
            continue
        print(f"\n=== ETAPA 2: {name} ===", flush=True)
        tr, eng2, cam = fresh(path.stem[:12])
        res = run_video(path, presence=presence, tracker=tr, eng=eng2, camera_id=cam, meta=meta)
        (OUT / f"STAGE2_{path.stem}.json").write_text(
            json.dumps(res, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        stage2[name] = {"summary": res["summary"], "events": res["events"]}
        print(json.dumps(res["summary"], ensure_ascii=False, indent=2), flush=True)

    report["stage2"] = stage2
    (OUT / "RELATORIO_IDENTITY_REAL_E2E.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    _write_md(report, stage2_rows=stage2)
    print("\nWROTE", OUT / "RELATORIO_IDENTITY_REAL_E2E.md", flush=True)
    return 0


def _write_md(report: Dict[str, Any], stage2_rows: Optional[Dict[str, Any]]) -> None:
    lines = [
        "# Identidade REAL end-to-end",
        "",
        f"Gerado: `{report.get('generated_at')}`",
        "",
        "## Stack",
        "",
        f"- Embedder: `{report['stack'].get('embedder_class')}` (config `{report['stack'].get('embedder_backend_config')}`)",
        f"- Matcher: `{report['stack'].get('matcher')}`",
        f"- DB: `{report['stack'].get('sqlite_path')}`",
        f"- Templates: **{report['stack'].get('n_templates')}** / alunos: **{report['stack'].get('n_student_ids')}** `{report['stack'].get('student_ids_available')}`",
        f"- Thresholds: presence={report['stack'].get('presence_threshold')} th_on={report['stack'].get('presence_th_on')} th_off={report['stack'].get('presence_th_off')} margin={report['stack'].get('presence_match_margin')}",
        f"- Identity bind min conf: `{report['stack'].get('identity_minimum_new_confidence')}`",
        f"- SIMULATION={report['stack'].get('simulation_env')} REAL={report['stack'].get('real_env')}",
        f"- stub_matches=False injected_track_id=False",
        "",
        "## Etapa 1 — Baseline",
        "",
        f"Vídeo: `{report.get('baseline_video')}`",
        "",
        f"Veredito: **{'PASS' if report['baseline_verdict'].get('pass') else 'FAIL'}**",
        f"Razões: `{report['baseline_verdict'].get('reasons')}`",
        "",
    ]
    bs = report.get("baseline_summary") or {}
    lines += [
        f"- first match: t={bs.get('first_match_t')} student_id=`{bs.get('first_match_student_id')}` conf={bs.get('first_match_confidence')}",
        f"- first bind: t={bs.get('first_bound_t')} student_id=`{bs.get('first_bound_student_id')}` state=`{bs.get('first_bound_identity_state')}`",
        f"- tracks: `{bs.get('unique_person_track_ids')}`",
        f"- identity_state: `{bs.get('identity_state_counts')}`",
        f"- face_confirmed: `{bs.get('face_confirmed_counts')}`",
        f"- tracker backends: `{bs.get('tracker_backend_counts')}`",
        f"- swaps: {bs.get('n_identity_swaps')}",
        "",
    ]
    if report.get("stop_class"):
        lines += [f"## PARE: `{report['stop_class']}`", "", f"Razões: `{report.get('stop_reasons')}`", ""]
    if stage2_rows:
        lines += [
            "## Etapa 2 — Tabela",
            "",
            "| Vídeo | identidade inicial | track real | durante face ruim/oclusão | troca de aluno | reconfirmou | resultado |",
            "| ----- | ------------------ | ---------- | ------------------------- | -------------- | ----------- | --------- |",
        ]
        for name, payload in stage2_rows.items():
            if payload.get("missing"):
                lines.append(f"| {name} | — | — | — | — | — | MISSING |")
                continue
            s = payload["summary"]
            ev = payload.get("events") or []
            init_sid = s.get("first_bound_student_id") or s.get("first_match_student_id")
            tracks = s.get("unique_person_track_ids")
            swaps = s.get("n_identity_swaps", 0)
            # during poor face: look at samples with unknown / not face_confirmed but same sid in events
            states = dict(s.get("identity_state_counts") or {})
            during = ", ".join(f"{k}:{v}" for k, v in list(states.items())[:4])
            # reconfirm: face_confirmed became True after False, or identity_state returned to face_confirmed
            reconf = any(
                e.get("event") == "face_confirmed_changed" and e.get("to") is True for e in ev
            ) or any(
                e.get("event") == "identity_state_changed" and e.get("to") == "face_confirmed"
                for e in ev
            )
            ok = (
                init_sid is not None
                and swaps == 0
                and len(s.get("unique_student_ids_bound") or []) <= 1
                and len(tracks or []) >= 1
            )
            lines.append(
                f"| {name} | `{init_sid}` | `{tracks}` | {during} | {swaps} | "
                f"{'SIM' if reconf else 'NÃO/parcial'} | {'OK' if ok else 'REVIEW'} |"
            )
        lines.append("")
    (OUT / "RELATORIO_IDENTITY_REAL_E2E.md").write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())
