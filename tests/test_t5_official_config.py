"""Proteções mínimas da configuração oficial T5 (phone YOLO)."""

from __future__ import annotations

from app.config import Settings
from app.vision.person_phone import PersonPhoneAssociator, _phone_lateral_to_face
from app.vision.phone_yolo import _torso_roi, _upper_phone_roi, _PHONE_DETECT_HOLD_SECONDS


def test_t5_official_conf_default_is_0_30():
    assert float(Settings.model_fields["phone_yolo_conf_threshold"].default) == 0.30
    assert float(Settings.model_fields["phone_yolo_torso_conf_threshold"].default) == 0.30


def test_t5_detection_hold_frozen_live_20260914_2s():
    """Hold 3s (T5 09/09) foi substituído por 2s no congelamento LIVE de 14/09 (eb6590e)."""
    assert float(_PHONE_DETECT_HOLD_SECONDS) == 2.0


def test_t5_torso_roi_formula_frozen_live_20260914():
    person = (100.0, 200.0, 400.0, 800.0)
    x, y, w, h = _torso_roi(person)
    assert x == int(100 - 0.12 * 400)
    assert y == int(200 + 0.08 * 800)
    assert w == int(400 * 1.24)
    assert h == int(800 * 0.68)


def test_t5_upper_roi_frozen_live_20260914():
    person = (100.0, 200.0, 400.0, 800.0)
    x, y, w, h = _upper_phone_roi(person)
    assert x == int(100 - 0.15 * 400)
    assert y == int(200 - 0.06 * 800)
    assert w == int(400 * 1.30)
    assert h == int(800 * 0.55)


def test_p4_contract_near_is_valid_association_not_forced_in_hand():
    """P4: near conta; mesa/tampo com punho não precisa virar in_hand."""
    assoc = PersonPhoneAssociator(
        minimum_interaction_seconds=1.0,
        probable_seconds=3.0,
        interaction_requires_in_hand=True,
    )
    people = {"p1": (0.0, 0.0, 200.0, 400.0)}
    # Celular baixo no tampo (parte inferior da pessoa), parcialmente "coberto"
    phones = [(70.0, 320.0, 50.0, 28.0, 0.55)]
    wrists = {"p1": [(95.0, 330.0)]}
    s = assoc.update(now=1.0, person_tracks=people, phone_boxes=phones, wrists=wrists)[0]
    assert s.phone_visible or s.phone_near_person or s.phone_in_hand
    # Contrato P4 aceita near; não exigir in_hand
    assert s.interaction_level in (
        "phone_near_person",
        "phone_visible",
        "phone_in_hand",
        "possible_phone_interaction",
        "probable_phone_interaction",
    )


def test_e1_table_phone_without_wrist_not_interaction():
    """Celular parado (peito/mesa visual) sem punho → near/visible, sem interação."""
    assoc = PersonPhoneAssociator(
        minimum_interaction_seconds=1.0,
        probable_seconds=3.0,
        interaction_requires_in_hand=True,
    )
    people = {"p1": (0.0, 0.0, 100.0, 200.0)}
    phones = [(30.0, 70.0, 40.0, 18.0, 0.75)]
    s = assoc.update(
        now=2.0,
        person_tracks=people,
        phone_boxes=phones,
        wrists={},
        head_looking_down={"p1": False},
    )[0]
    assert s.interaction_level in ("phone_near_person", "phone_visible")
    assert s.interaction_level not in (
        "possible_phone_interaction",
        "probable_phone_interaction",
        "phone_in_hand",
    )


def test_c_large_lateral_object_not_raised_to_face():
    """Fone lateral grande não deve parecer raised_to_face sem punho."""
    face = (100.0, 80.0, 80.0, 100.0)
    # Objeto lateral à direita do rosto (headset)
    phone = (200.0, 90.0, 70.0, 90.0)
    assert _phone_lateral_to_face(phone, face) is True
