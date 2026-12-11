"""Captura tolerante a movimento: contador vazado, melhor frame, limiares de pose.

Sem camera/modelos: detector, alinhamento, qualidade, yaw e embedding sao
substituidos por fakes deterministicos; testa so a logica de process_frame_bgr.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

MODULO2 = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(MODULO2 / "scripts"))

import enrollment_pipeline as ep  # noqa: E402
from enrollment_pipeline import CaptureSession, process_frame_bgr  # noqa: E402
from poc_common import ALIGNMENT_MODE_PRODUCT, pose_for_phase  # noqa: E402

FRAME = np.zeros((480, 640, 3), dtype=np.uint8)
FACE = {"x": 100, "y": 100, "w": 120, "h": 140, "face_score": 0.9, "det_score": 0.9, "landmarks": [[0, 0]] * 5}


class Feed:
    """Alimenta yaw / qualidade / n. de rostos frame a frame."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
        self.yaw = 0.0
        self.q = 0.9
        self.faces = 1
        self.embedded: list[float] = []  # marcador (q) dos crops embutidos
        monkeypatch.setattr(ep, "CAMPAIGN_GALLERY", tmp_path / "gallery")
        monkeypatch.setattr(ep, "CAMPAIGN_CROPS", tmp_path / "crops")
        monkeypatch.setattr(
            ep, "detect_faces_yunet", lambda *a, **k: [dict(FACE) for _ in range(self.faces)]
        )
        monkeypatch.setattr(ep, "select_primary_face", lambda faces, **k: faces[0] if faces else None)
        monkeypatch.setattr(
            ep,
            "aligned_crop",
            lambda frame, face: (
                np.full((112, 112, 3), int(self.q * 100), dtype=np.uint8),
                {"alignment_mode": ALIGNMENT_MODE_PRODUCT},
            ),
        )
        monkeypatch.setattr(ep, "quality_of_crop", lambda crop: ("good", float(crop[0, 0, 0]) / 100.0))
        monkeypatch.setattr(ep, "estimate_face_yaw", lambda lm: self.yaw)

        def fake_embed(crop):
            self.embedded.append(float(crop[0, 0, 0]) / 100.0)
            v = np.ones(512, dtype=np.float32)
            return v / np.linalg.norm(v)

        monkeypatch.setattr(ep, "embed_crop", fake_embed)
        # save_template grava jpg; nao precisa de cv2 real alem do imwrite em tmp
        self.cs = CaptureSession(
            session_id="s1",
            campaign_id="c1",
            roster_student_id="r1",
            display_name="Teste",
            class_label="T1",
        )
        self.cs.set_phase("front")

    def step(self, n: int = 1) -> dict:
        out: dict = {}
        for _ in range(n):
            out = process_frame_bgr(self.cs, FRAME)
        return out


@pytest.fixture()
def feed(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Feed:
    return Feed(monkeypatch, tmp_path)


def test_single_bad_frame_does_not_reset(feed: Feed):
    feed.step(3)
    assert feed.cs.stable == 3
    feed.yaw = 0.6  # frame fora da pose (tremor)
    feed.step()
    assert feed.cs.stable == 2  # caiu 1, nao zerou
    feed.yaw = 0.0
    feed.step(3)  # 2 + 3 >= stable_needed (5) -> captura
    assert feed.cs.phase == "lateral_right"
    assert "front" in feed.cs.embeddings


def test_long_bad_streak_resets(feed: Feed):
    feed.step(3)
    feed.yaw = 0.6
    feed.step(ep.MAX_BAD_STREAK + 1)
    assert feed.cs.stable == 0
    assert feed.cs.best is None


def test_multi_face_hard_resets(feed: Feed):
    feed.step(3)
    feed.faces = 2
    out = feed.step()
    assert out["ui_code"] == "multi_face"
    assert feed.cs.stable == 0


def test_best_frame_is_embedded_not_last(feed: Feed):
    feed.q = 0.95
    feed.step(2)
    feed.q = 0.70  # frames seguintes (borrados) sao piores
    feed.step(3)  # completa a captura
    assert feed.cs.phase == "lateral_right"
    assert feed.embedded == [0.95]


def test_lateral_accepts_mild_turn(feed: Feed):
    feed.cs.set_phase("lateral_right")
    feed.yaw = 0.24  # antes (>=0.28) nao contava; agora conta
    feed.step(6)
    assert feed.cs.phase == "lateral_left"


def test_pose_thresholds_hysteresis_alignment():
    assert pose_for_phase("lateral_right", 0.23)["ok"] is True
    assert pose_for_phase("lateral_left", -0.23)["ok"] is True
    assert pose_for_phase("front", 0.19)["ok"] is True
    assert pose_for_phase("front", 0.30)["ok"] is False
