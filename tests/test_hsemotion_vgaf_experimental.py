"""Testes do backend default HSEmotion VGAF (worker async + fallback FER+)."""

from __future__ import annotations

import time
from types import SimpleNamespace

import numpy as np
import pytest

from app.pipeline.emotion_async_worker import AsyncEmotionWorker
from app.vision.expressions import create_expression_provider
from app.vision.expressions.hsemotion_vgaf_provider import HSEMOTION_VGAF_MAPPING_DOC
from app.vision.domain import FacialExpressionPrediction


def test_default_emotion_backend_is_hsemotion_vgaf():
    from app.config import Settings

    s = Settings()
    assert str(s.expression_emotion_backend).lower() == "hsemotion_vgaf"


def test_fer_onnx_still_selectable():
    p = create_expression_provider("fer_onnx")
    assert p.provider_name == "fer_onnx"


def test_factory_selects_hsemotion_vgaf():
    p = create_expression_provider("hsemotion_vgaf")
    assert p.provider_name == "hsemotion_vgaf"
    assert "vgaf" in p.model_name


def test_factory_fer_onnx_unchanged():
    p = create_expression_provider("fer_onnx")
    assert p.provider_name == "fer_onnx"


def test_hsemotion_mapping_doc_covers_contract():
    assert HSEMOTION_VGAF_MAPPING_DOC["happy"] == "positive"
    assert HSEMOTION_VGAF_MAPPING_DOC["neutral"] == "neutral"
    assert HSEMOTION_VGAF_MAPPING_DOC["sad"] == "negative"
    assert HSEMOTION_VGAF_MAPPING_DOC["angry"] == "negative"


class _FakeProvider:
    provider_name = "hsemotion_vgaf"
    model_name = "fake_vgaf"

    def __init__(self, label="neutral", delay_s=0.05):
        self.label = label
        self.delay_s = delay_s
        self.calls = 0

    def health(self, *, force: bool = False):
        return {"status": "available"}

    def predict_batch(self, crops):
        time.sleep(self.delay_s)
        self.calls += len(crops)
        out = []
        for _ in crops:
            out.append(
                FacialExpressionPrediction(
                    label=self.label,
                    probabilities={self.label: 0.9},
                    confidence=0.9,
                    provider=self.provider_name,
                    inference_ms=self.delay_s * 1000.0,
                    face_quality=0.6,
                    is_conclusive=True,
                    raw_label="happy" if self.label == "positive" else self.label,
                )
            )
        return out


def test_async_worker_clock_rewind_forces_refresh():
    prov = _FakeProvider(label="neutral", delay_s=0.01)
    w = AsyncEmotionWorker(prov, interval_seconds=2.0)
    w.start()
    try:
        crop = np.zeros((24, 24, 3), dtype=np.uint8)
        assert w.maybe_submit("t1", crop, now=10.0) is True
        deadline = time.time() + 2.0
        while time.time() < deadline:
            if w.peek("t1").last_emotion is not None and not w.peek("t1").inflight:
                break
            time.sleep(0.01)
        # vídeo offline reinicia relógio
        assert w.maybe_submit("t1", crop, now=0.0) is True
    finally:
        w.shutdown()


def test_async_worker_cache_interval_and_inflight():
    prov = _FakeProvider(label="neutral", delay_s=0.02)
    w = AsyncEmotionWorker(prov, interval_seconds=2.0, max_batch=2)
    w.start()
    try:
        crop = np.zeros((48, 48, 3), dtype=np.uint8)
        assert w.maybe_submit("t1", crop, now=0.0) is True
        # inflight / duplicate
        assert w.maybe_submit("t1", crop, now=0.1) is False
        # wait completion
        deadline = time.time() + 2.0
        while time.time() < deadline:
            st = w.peek("t1")
            if st.last_emotion is not None and not st.inflight:
                break
            time.sleep(0.01)
        st = w.peek("t1")
        assert st.last_emotion == "neutral"
        # fresh within 2s
        assert w.maybe_submit("t1", crop, now=st.last_update + 0.5) is False
        # stale after 2s
        assert w.maybe_submit("t1", crop, now=st.last_update + 2.01) is True
        expr = w.build_expression_dict("t1", now=st.last_update + 0.2)
        assert expr["provider"] == "hsemotion_vgaf"
        assert expr["smoothed_state"] == "predominantly_neutral"
        assert expr["smile_boost"] == "none"
        assert expr["frown_boost"] == "none"
    finally:
        w.shutdown()


def test_async_worker_does_not_block_caller():
    prov = _FakeProvider(label="positive", delay_s=0.25)
    w = AsyncEmotionWorker(prov, interval_seconds=2.0)
    w.start()
    try:
        crop = np.zeros((32, 32, 3), dtype=np.uint8)
        t0 = time.perf_counter()
        w.maybe_submit("tA", crop, now=0.0)
        elapsed = time.perf_counter() - t0
        assert elapsed < 0.05  # enqueue only
        # result may still be pending
        expr = w.build_expression_dict("tA", now=0.0)
        assert expr["status"] in ("pending", "waiting_first_inference", "available")
        deadline = time.time() + 2.0
        while time.time() < deadline:
            if w.peek("tA").last_emotion is not None:
                break
            time.sleep(0.02)
        assert w.peek("tA").last_emotion == "positive"
    finally:
        w.shutdown()


def test_async_worker_shutdown_is_clean():
    prov = _FakeProvider(label="neutral", delay_s=0.01)
    w = AsyncEmotionWorker(prov, interval_seconds=2.0)
    w.start()
    crop = np.zeros((16, 16, 3), dtype=np.uint8)
    w.maybe_submit("t1", crop, now=0.0)
    w.shutdown(timeout=2.0)
    assert w._thread is None or not w._thread.is_alive()


def test_vgaf_fallback_on_unavailable(monkeypatch):
    """Se VGAF falha ao carregar, cai no FER+ (worker async ausente) com log explícito."""
    from app.config import Settings
    from app.pipeline import analytics_track as at
    import app.vision.expressions as exmod

    class _Broken:
        provider_name = "hsemotion_vgaf"
        model_name = "broken"

        def health(self, *, force: bool = False):
            return {"status": "unavailable", "reason": "forced_test_failure"}

        def predict_batch(self, crops):
            raise RuntimeError("should_not_run")

    def _factory(name, **kw):
        if "hsemotion" in str(name).lower() or "vgaf" in str(name).lower():
            return _Broken()
        return SimpleNamespace(
            provider_name="fer_onnx",
            model_name="fer_fake",
            health=lambda force=False: {"status": "available"},
            predict_batch=lambda crops: [],
            is_available=True,
        )

    monkeypatch.setattr(exmod, "create_expression_provider", _factory)

    settings = Settings()
    object.__setattr__(settings, "module_expression_mode", "debug")
    object.__setattr__(settings, "expression_emotion_backend", "hsemotion_vgaf")
    object.__setattr__(settings, "expression_provider", "fer_onnx")
    object.__setattr__(settings, "module_phone_mode", "disabled")
    object.__setattr__(settings, "phone_yolo_enabled", False)

    eng = at.RealtimeAnalyticsEngine(settings)
    try:
        assert eng._emotion_async_worker is None
        assert eng._emotion_backend == "fer_onnx"
        assert eng._expression_provider_status == "available"
        assert getattr(eng._expression_provider, "provider_name", "") == "fer_onnx"
    finally:
        eng.shutdown()


def test_missing_hsemotion_weights_does_not_crash_app(monkeypatch):
    """Ausência de pesos/deps → fallback FER+; app não derruba."""
    from app.config import Settings
    from app.pipeline import analytics_track as at
    import app.vision.expressions as exmod

    class _NoWeights:
        provider_name = "hsemotion_vgaf"
        model_name = "enet_b0_8_best_vgaf"

        def health(self, *, force: bool = False):
            return {"status": "unavailable", "reason": "weights_missing"}

        def predict_batch(self, crops):
            raise RuntimeError("no weights")

    def _factory(name, **kw):
        key = str(name).lower()
        if "vgaf" in key or key == "hsemotion_enet_b0_8_best_vgaf":
            return _NoWeights()
        return SimpleNamespace(
            provider_name="fer_onnx",
            model_name="fer_fake",
            health=lambda force=False: {"status": "available"},
            predict_batch=lambda crops: [],
        )

    monkeypatch.setattr(exmod, "create_expression_provider", _factory)
    settings = Settings()
    object.__setattr__(settings, "module_expression_mode", "debug")
    object.__setattr__(settings, "expression_emotion_backend", "hsemotion_vgaf")
    object.__setattr__(settings, "module_phone_mode", "disabled")
    object.__setattr__(settings, "phone_yolo_enabled", False)
    eng = at.RealtimeAnalyticsEngine(settings)
    try:
        assert eng._emotion_backend == "fer_onnx"
        assert eng._emotion_async_worker is None
    finally:
        eng.shutdown()


def test_fer_backend_skips_async_worker(monkeypatch):
    """Rollback explícito: emotion_backend=fer_onnx → sem worker VGAF."""
    from app.config import Settings
    from app.pipeline.analytics_track import RealtimeAnalyticsEngine

    settings = Settings()
    object.__setattr__(settings, "module_expression_mode", "disabled")
    object.__setattr__(settings, "expression_emotion_backend", "fer_onnx")
    eng = RealtimeAnalyticsEngine(settings)
    try:
        assert eng._emotion_async_worker is None
        assert eng._emotion_backend_is_vgaf() is False
    finally:
        eng.shutdown()


def test_analytics_engine_vgaf_flag_wires_worker(monkeypatch):
    from app.config import Settings
    from app.pipeline import analytics_track as at
    import app.vision.expressions as exmod

    class _Prov(_FakeProvider):
        pass

    monkeypatch.setattr(exmod, "create_expression_provider", lambda name, **kw: _Prov())

    settings = Settings()
    object.__setattr__(settings, "module_expression_mode", "debug")
    object.__setattr__(settings, "expression_emotion_backend", "hsemotion_vgaf")
    object.__setattr__(settings, "expression_provider", "fer_onnx")
    object.__setattr__(settings, "module_phone_mode", "disabled")
    object.__setattr__(settings, "phone_yolo_enabled", False)

    eng = at.RealtimeAnalyticsEngine(settings)
    try:
        assert eng._emotion_backend_is_vgaf()
        assert eng._emotion_async_worker is not None
        stats = eng._emotion_async_worker.stats_snapshot()
        assert "queue_size" in stats
    finally:
        eng.shutdown()
        assert eng._emotion_async_worker is None


def test_tri_overlay_default_emotion_backend_is_fer_onnx(monkeypatch):
    """Recuperação baseline: overlay TRI = fer_onnx (VGAF experimental)."""
    from app.config import reload_settings

    monkeypatch.setenv("PRESENCA_CONFIG_OVERLAY", "config.tri.yaml")
    monkeypatch.delenv("EXPRESSION_EMOTION_BACKEND", raising=False)
    monkeypatch.delenv("EXPRESSION_PROVIDER", raising=False)
    s = reload_settings()
    assert str(s.expression_emotion_backend).lower() == "fer_onnx"
    assert s.expression_provider == "fer_onnx"
    assert "fer_onnx" in (s.expression_fallback_chain or "")
    assert bool(s.expression_smile_boost_enabled) is True
