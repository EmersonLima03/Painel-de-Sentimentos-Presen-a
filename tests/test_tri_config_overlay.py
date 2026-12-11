"""Confirma overlay PRESENCA_CONFIG_OVERLAY e env de expressão TRI."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.config import reload_settings

tri = pytest.mark.tri


@tri
def test_config_tri_yaml_exists():
    assert Path("config.tri.yaml").is_file()


@tri
def test_presenca_config_overlay_merges_fer_onnx(monkeypatch):
    monkeypatch.setenv("PRESENCA_CONFIG_OVERLAY", "config.tri.yaml")
    monkeypatch.delenv("EXPRESSION_PROVIDER", raising=False)
    monkeypatch.delenv("EXPRESSION_FALLBACK_CHAIN", raising=False)
    monkeypatch.delenv("MODULE_EXPRESSION_MODE", raising=False)
    monkeypatch.delenv("EXPRESSION_EMOTION_BACKEND", raising=False)
    s = reload_settings()
    assert s.expression_provider == "fer_onnx"
    assert "fer_onnx" in (s.expression_fallback_chain or "")
    assert "hsemotion" not in (s.expression_fallback_chain or "").lower()
    assert s.module_expression_mode == "debug"
    # Recuperação baseline: TRI overlay usa fer_onnx + smile_boost (EX+/EX= 2026-08-03)
    assert str(s.expression_emotion_backend).lower() == "fer_onnx"


@tri
def test_expression_env_names_exact(monkeypatch):
    monkeypatch.delenv("PRESENCA_CONFIG_OVERLAY", raising=False)
    monkeypatch.setenv("EXPRESSION_PROVIDER", "fer_onnx")
    monkeypatch.setenv("EXPRESSION_FALLBACK_CHAIN", "fer_onnx")
    monkeypatch.setenv("MODULE_EXPRESSION_MODE", "debug")
    s = reload_settings()
    assert s.expression_provider == "fer_onnx"
    assert s.expression_fallback_chain == "fer_onnx"
    assert s.module_expression_mode == "debug"


@tri
def test_expression_provider_alone_does_not_silent_fallback_chain(monkeypatch):
    """Só EXPRESSION_PROVIDER=fer_onnx força chain fer_onnx (sem HSEmotion silencioso)."""
    monkeypatch.delenv("PRESENCA_CONFIG_OVERLAY", raising=False)
    monkeypatch.delenv("EXPRESSION_FALLBACK_CHAIN", raising=False)
    monkeypatch.setenv("EXPRESSION_PROVIDER", "fer_onnx")
    monkeypatch.setenv("MODULE_EXPRESSION_MODE", "debug")
    s = reload_settings()
    assert s.expression_provider == "fer_onnx"
    assert s.expression_fallback_chain == "fer_onnx"


@tri
def test_classroom_overlay_disables_single_subject(monkeypatch):
    """Sala: TRI + classroom → multi-rosto sem perder fer_onnx."""
    assert Path("config.classroom.yaml").is_file()
    monkeypatch.setenv(
        "PRESENCA_CONFIG_OVERLAY", "config.tri.yaml,config.classroom.yaml"
    )
    monkeypatch.delenv("EXPRESSION_PROVIDER", raising=False)
    monkeypatch.delenv("EXPRESSION_FALLBACK_CHAIN", raising=False)
    monkeypatch.delenv("MODULE_EXPRESSION_MODE", raising=False)
    monkeypatch.delenv("EXPRESSION_EMOTION_BACKEND", raising=False)
    s = reload_settings()
    assert s.vision_single_subject_mode is False
    assert s.expression_hsemotion_max_batch == 10
    assert s.vision_max_faces == 20
    assert s.face_min_size == 28
    assert s.person_tracking_min_detection_confidence == 0.35
    assert str(s.expression_emotion_backend).lower() == "fer_onnx"
    assert s.expression_provider == "fer_onnx"


@tri
def test_tri_only_keeps_single_subject_from_base(monkeypatch):
    """Lab 1p: só config.tri.yaml mantém single_subject do config.yaml base."""
    monkeypatch.setenv("PRESENCA_CONFIG_OVERLAY", "config.tri.yaml")
    monkeypatch.delenv("VISION_SINGLE_SUBJECT_MODE", raising=False)
    s = reload_settings()
    assert s.vision_single_subject_mode is True
