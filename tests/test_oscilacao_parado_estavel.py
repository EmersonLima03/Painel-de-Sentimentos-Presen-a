"""Estabilidade com a pessoa parada (teste E0, 2026-12-11).

Reproduz as duas causas medidas ao vivo em 60 s parado:
- expressao: o ramo de repouso limpava o buffer (sample_count=1) e um frown_score de 0,42
  por 1 a 2 ciclos deixava 2 amostras (< minimo 3) -> `inconclusive`;
- sonolencia: EAR na faixa ambigua com rosto de frente virava `inconclusive`
  (`eyes_observation_invalid`) sem nenhuma tolerancia.
"""

from types import SimpleNamespace

import numpy as np

from app.pipeline.analytics_track import RealtimeAnalyticsEngine, TrackAnalyticsCache


# --------------------------------------------------------------------------- expressao
class _FakeProvider:
    provider_name = "fer_onnx"
    model_name = "fake"

    def __init__(self, label="neutral", conf=0.75):
        self.label, self.conf = label, conf

    def predict_batch(self, crops):
        probs = {"neutral": 0.05, "positive": 0.05, "negative": 0.05}
        probs[self.label] = self.conf
        return [
            SimpleNamespace(
                label=self.label,
                raw_label=self.label,
                confidence=self.conf,
                probabilities=probs,
                is_conclusive=True,
                inference_ms=10.0,
                provider="fer_onnx",
            )
        ]


def _expr_engine(provider=None, smile_boost=False):
    eng = RealtimeAnalyticsEngine.__new__(RealtimeAnalyticsEngine)
    eng.settings = SimpleNamespace(
        expression_minimum_samples=3,
        expression_window_seconds=8,
        expression_minimum_observation_quality=0.55,
        expression_minimum_confidence=0.45,
        expression_minimum_confidence_positive=0.50,
        expression_minimum_confidence_negative=0.42,
        expression_minimum_negative_samples=2,
        expression_negative_min_seconds=6.0,
        expression_smile_boost_enabled=smile_boost,
        expression_frown_boost_enabled=True,
    )
    eng._expression_provider = provider or _FakeProvider()
    eng._expression_provider_secondary = None
    eng._expression_provider_status = "available"
    eng._expression_health_reason = None
    return eng


def _cache(frown=0.0, smile=0.0):
    c = TrackAnalyticsCache(track_key="t1")
    c.observation_quality = {"overall_score": 0.9, "overall_observability": 0.9}
    c.facial_features = {
        "status": "available",
        "frown_score": frown,
        "smile_score": smile,
        "average_eye_openness": 0.22,
        "mouth_open_score": 0.02,
    }
    return c


_CROP = np.zeros((48, 48, 3), dtype=np.uint8)


def test_frown_plato_042_nao_derruba_expressao_para_inconclusive():
    """Rosto parado: frown oscila entre repouso (<0,28) e o platô de 0,42 por 1 a 2 ciclos."""
    eng = _expr_engine()
    cache = _cache()
    # ciclos de 1 s; platô de 0,42 nos ciclos 4 e 5 (depois do aquecimento do buffer)
    frown_por_ciclo = [0.0, 0.1, 0.0, 0.2, 0.42, 0.42, 0.1, 0.0, 0.42, 0.0, 0.1]
    estados = []
    for i, frown in enumerate(frown_por_ciclo):
        cache.facial_features["frown_score"] = frown
        out = eng._compute_expression(_CROP, cache, now=100.0 + i)
        estados.append((i, out["smoothed_state"]))
    inconclusivos = [i for i, s in estados if s == "inconclusive"]
    assert inconclusivos == [], f"ciclos inconclusive: {inconclusivos}"
    assert all(s == "predominantly_neutral" for _, s in estados)


def test_buffer_acumula_amostras_neutras_no_repouso():
    eng = _expr_engine()
    cache = _cache()
    for i in range(6):
        eng._compute_expression(_CROP, cache, now=200.0 + i)
    assert len(cache.expr_labels) >= 3


def test_sorriso_encerrado_volta_a_neutra_imediatamente():
    """EX+ -> EX=: ao terminar o sorriso, positivas saem do buffer (comportamento do S6/S7)."""
    eng = _expr_engine(provider=_FakeProvider("positive", 0.80), smile_boost=True)
    cache = _cache(smile=0.60)
    for i in range(4):
        out = eng._compute_expression(_CROP, cache, now=300.0 + i)
    assert out["smoothed_state"] == "predominantly_positive"

    eng._expression_provider = _FakeProvider("neutral", 0.75)
    cache.facial_features["smile_score"] = 0.0
    out = eng._compute_expression(_CROP, cache, now=304.0)
    assert out["smoothed_state"] == "predominantly_neutral"
    assert all(lab != "positive" for _, lab, _ in cache.expr_labels)


# -------------------------------------------------------------------------- sonolencia
def _drow_engine(**kw):
    base = dict(
        drowsiness_possible_after_seconds=6.0,
        drowsiness_probable_after_seconds=30.0,
        drowsiness_eye_closed_ear_threshold=0.18,
        drowsiness_minimum_observation_quality=0.60,
        visual_attention_minimum_observation_quality=0.55,
        head_down_pitch_threshold=0.45,
        head_down_require_landmarks_quality=0.45,
        face_occlusion_clear_hold_seconds=0.0,
        drowsiness_observation_gap_inconclusive_seconds=8.0,
        drowsiness_cooldown_seconds=20.0,
        experimental_perclos_enabled=False,
        phone_yolo_enabled=False,
        module_expression_mode="disabled",
        expression_emotion_backend="fer_onnx",
    )
    base.update(kw)
    return RealtimeAnalyticsEngine(SimpleNamespace(**base))


def _drow_cache(ear, head="head_forward", state="none"):
    c = TrackAnalyticsCache(track_key="t1")
    c.observation_quality = {
        "overall_score": 0.8,
        "overall_observability": 0.8,
        "status": "observable",
    }
    c.facial_features = {
        "status": "available",
        "average_eye_openness": ear,
        "yaw": 0.0,
        "pitch": 0.05,
        "landmarks_quality": 0.85,
    }
    c.head_state = {"state": head, "confidence": 0.8, "pose_score": 0.8}
    c.face_occlusion = {"state": "none"}
    c.drowsiness_state = state
    return c


def test_ear_ambiguo_com_rosto_de_frente_mantem_none_por_ate_3s():
    eng = _drow_engine()
    cache = _drow_cache(ear=0.14)  # entre deep_close_thr (0,09) e o limiar 0,18
    _, d0 = eng._compute_attention_drowsiness(cache, now=100.0, face_visible=True)
    assert d0["state"] == "none"
    assert d0["reasons"] == ["eyes_observation_invalid_hold"]
    _, d1 = eng._compute_attention_drowsiness(cache, now=102.5, face_visible=True)
    assert d1["state"] == "none"
    # passou a tolerancia: volta ao comportamento anterior
    _, d2 = eng._compute_attention_drowsiness(cache, now=103.5, face_visible=True)
    assert d2["state"] == "inconclusive"
    assert d2["reasons"] == ["eyes_observation_invalid"]


def test_tolerancia_reinicia_depois_que_os_olhos_voltam_a_ser_observaveis():
    eng = _drow_engine()
    cache = _drow_cache(ear=0.14)
    eng._compute_attention_drowsiness(cache, now=100.0, face_visible=True)
    cache.facial_features["average_eye_openness"] = 0.25  # olhos abertos, observaveis
    _, d = eng._compute_attention_drowsiness(cache, now=101.0, face_visible=True)
    assert d["state"] == "none"
    assert cache.drow_invalid_since is None
    cache.facial_features["average_eye_openness"] = 0.14
    _, d = eng._compute_attention_drowsiness(cache, now=110.0, face_visible=True)
    assert d["reasons"] == ["eyes_observation_invalid_hold"]  # novo episodio


def test_tolerancia_nao_se_aplica_quando_o_estado_anterior_era_de_alerta():
    eng = _drow_engine()
    cache = _drow_cache(ear=0.14, state="possible")
    _, d = eng._compute_attention_drowsiness(cache, now=100.0, face_visible=True)
    assert d["state"] == "inconclusive"


def test_tolerancia_desligada_com_zero_segundos():
    eng = _drow_engine(drowsiness_obs_invalid_hold_seconds=0.0)
    cache = _drow_cache(ear=0.14)
    _, d = eng._compute_attention_drowsiness(cache, now=100.0, face_visible=True)
    assert d["state"] == "inconclusive"


def test_tolerancia_nao_se_aplica_com_cabeca_baixa():
    """Cenario F (digitacao): cabeca baixa continua pausando como antes."""
    eng = _drow_engine()
    cache = _drow_cache(ear=0.14, head="head_down_short")
    _, d = eng._compute_attention_drowsiness(cache, now=100.0, face_visible=True)
    assert d["state"] == "inconclusive"


def test_olhos_fechados_de_verdade_continuam_gerando_alerta():
    """A tolerancia nao pode esconder sono real (EAR fundo, fora da faixa ambigua)."""
    eng = _drow_engine()
    cache = _drow_cache(ear=0.05)
    cache.eyes_closed_accum_seconds = 10.0
    cache.eyes_last_tick = 200.0
    cache.eyes_closed_since = 190.0
    _, d = eng._compute_attention_drowsiness(cache, now=205.0, face_visible=True)
    assert d["state"] == "possible"


def test_olhar_para_baixo_moderado_nao_recebe_tolerancia():
    """Cenario F: pitch 0,14 (teclado) com EAR parcial segue como `inconclusive`."""
    eng = _drow_engine()
    cache = _drow_cache(ear=0.14)
    cache.facial_features["pitch"] = 0.14
    _, d = eng._compute_attention_drowsiness(cache, now=100.0, face_visible=True)
    assert d["state"] == "inconclusive"
    assert d["reasons"] == ["eyes_observation_invalid"]


# ------------------------------------------------- expressao: buffer zerado por gesto de 1 frame
def test_gesto_de_1_frame_nao_gera_inconclusive_no_ciclo_seguinte():
    """frown >= 0,50 por 1 ciclo zera o historico neutro; o ciclo seguinte nao pode virar inconclusive."""
    eng = _expr_engine()
    cache = _cache()
    # 6 ciclos de repouso (buffer cheio), 1 ciclo de frown 0,52 (bico), depois platô 0,40 (fora do repouso)
    frown_por_ciclo = [0.0] * 6 + [0.52, 0.40, 0.40, 0.40, 0.40, 0.0, 0.0]
    estados = []
    for i, frown in enumerate(frown_por_ciclo):
        cache.facial_features["frown_score"] = frown
        out = eng._compute_expression(_CROP, cache, now=400.0 + i)
        estados.append((i, out["smoothed_state"]))
    inconclusivos = [i for i, s in estados if s == "inconclusive"]
    assert inconclusivos == [], f"ciclos inconclusive: {inconclusivos}"
    # o bico de 1 frame nao vira EX− (precisa ser sustentado): a UI segue neutra
    assert all(s == "predominantly_neutral" for _, s in estados)


def test_tolerancia_de_expressao_so_vale_para_neutra_e_expira():
    eng = _expr_engine()
    eng.settings.expression_inconclusive_hold_seconds = 3.0
    cache = _cache()
    cache.expr_last_conclusive = (100.0, "predominantly_neutral")
    assert eng._hold_neutral_when_buffer_thin(cache, 102.0, "inconclusive", 2) == "predominantly_neutral"
    assert eng._hold_neutral_when_buffer_thin(cache, 103.5, "inconclusive", 2) == "inconclusive"  # expirou
    # estados que nao sao neutros nunca sao segurados (nao mascara EX+ nem EX−)
    cache.expr_last_conclusive = (100.0, "predominantly_positive")
    assert eng._hold_neutral_when_buffer_thin(cache, 101.0, "inconclusive", 2) == "inconclusive"
    cache.expr_last_conclusive = (100.0, "predominantly_negative")
    assert eng._hold_neutral_when_buffer_thin(cache, 101.0, "inconclusive", 2) == "inconclusive"


def test_tolerancia_de_expressao_desligada_e_sem_historico():
    eng = _expr_engine()
    cache = _cache()
    assert eng._hold_neutral_when_buffer_thin(cache, 100.0, "inconclusive", 2) == "inconclusive"  # sem historico
    cache.expr_last_conclusive = (100.0, "predominantly_neutral")
    eng.settings.expression_inconclusive_hold_seconds = 0.0
    assert eng._hold_neutral_when_buffer_thin(cache, 101.0, "inconclusive", 2) == "inconclusive"  # desligada
    eng.settings.expression_inconclusive_hold_seconds = 3.0
    # buffer ja suficiente: nao interfere em um `inconclusive` que nao e de amostras
    assert eng._hold_neutral_when_buffer_thin(cache, 101.0, "inconclusive", 3) == "inconclusive"
    # estado conclusivo passa direto e registra o ultimo conclusivo
    assert eng._hold_neutral_when_buffer_thin(cache, 105.0, "predominantly_positive", 4) == "predominantly_positive"
    assert cache.expr_last_conclusive == (105.0, "predominantly_positive")
