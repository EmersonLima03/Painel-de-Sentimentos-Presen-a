"""Rodizio de pessoas na passada por ROI do detector de celular."""
import numpy as np
from types import SimpleNamespace

from app.vision import phone_yolo


def _run(monkeypatch, cap, n_people=5, cycles=1):
    calls = []

    class FakeModel:
        def predict(self, image, **kw):
            calls.append(image.shape)
            return []

    monkeypatch.setattr(phone_yolo, "_model", FakeModel(), raising=False)
    monkeypatch.setattr(phone_yolo, "_model_failed", False, raising=False)
    monkeypatch.setattr(phone_yolo, "_roi_rr_offset", 0, raising=False)
    monkeypatch.setattr(
        phone_yolo,
        "get_settings",
        lambda: SimpleNamespace(
            phone_yolo_enabled=True,
            phone_yolo_conf_threshold=0.3,
            phone_yolo_max_height_width_ratio=2.7,
            phone_yolo_max_width_height_ratio=4.0,
            phone_yolo_torso_pass_enabled=True,
            phone_yolo_torso_conf_threshold=0.3,
            phone_yolo_max_roi_persons_per_cycle=cap,
        ),
    )
    frame = np.zeros((720, 1280, 3), dtype=np.uint8)
    boxes = {f"p{i}": (100 + i * 200, 100, 150, 400) for i in range(n_people)}
    per_cycle = []
    for _ in range(cycles):
        calls.clear()
        phone_yolo.detect_phones(frame, person_boxes=boxes)
        per_cycle.append(len(calls))
    return per_cycle


def test_sem_limite_custo_cresce_com_pessoas(monkeypatch):
    assert _run(monkeypatch, 0, 5)[0] > _run(monkeypatch, 0, 1)[0]


def test_limite_mantem_custo_constante(monkeypatch):
    c5 = _run(monkeypatch, 2, 5)[0]
    c2 = _run(monkeypatch, 2, 2)[0]
    assert c5 == c2


def test_limite_nao_afeta_uma_pessoa(monkeypatch):
    assert _run(monkeypatch, 2, 1) == _run(monkeypatch, 0, 1)


def test_rodizio_avanca_e_da_a_volta(monkeypatch):
    _run(monkeypatch, 2, 5)  # reinicia offset em 0 e roda 1 ciclo
    offs = [phone_yolo._roi_rr_offset]
    frame = np.zeros((720, 1280, 3), dtype=np.uint8)
    boxes = {f"p{i}": (100 + i * 200, 100, 150, 400) for i in range(5)}
    for _ in range(4):
        phone_yolo.detect_phones(frame, person_boxes=boxes)
        offs.append(phone_yolo._roi_rr_offset)
    assert offs == [2, 4, 1, 3, 0]  # 5 pessoas, 2 por ciclo: todas aparecem
