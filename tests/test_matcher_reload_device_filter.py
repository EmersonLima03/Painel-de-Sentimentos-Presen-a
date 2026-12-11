"""reload_matcher deve incluir alunos novos mesmo com device_id diferente.

Regressao: o M2 grava face_embeddings com o device_id do SEU processo
(ex.: 'edge-demo-001'), diferente do DEVICE_ID do Edge. O reload filtrava por
device_id, retornava 0 e mantinha o indice antigo (aluno cadastrado nao era
reconhecido ate reiniciar o Edge). Usa SQLite em memoria, sem tocar no banco real.
"""

from __future__ import annotations

import numpy as np
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db.models import Base
from app.db.repo import FaceEmbeddingRepository, StudentRepository
from app.pipeline.presence import PresencePipeline
from app.vision.matcher import FAISSMatcher

SCHOOL = "1"
EDGE_DEVICE = "edge-device-do-edge"      # DEVICE_ID do Edge
M2_DEVICE = "edge-demo-001"              # device_id gravado pelo M2


def _unit(seed: int) -> np.ndarray:
    v = np.random.default_rng(seed).normal(size=512).astype(np.float32)
    return v / np.linalg.norm(v)


@pytest.fixture()
def repos():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    yield StudentRepository(session), FaceEmbeddingRepository(session)
    session.close()


def _add_student(students, embs, sid: str, seed: int, device: str = M2_DEVICE) -> None:
    students.create_student(student_id=sid, school_id=SCHOOL, full_name=sid)
    for k in range(4):
        embs.create_embedding(
            student_id=sid, device_id=device, school_id=SCHOOL,
            embedding_vector=_unit(seed * 10 + k),
        )


def _pipeline(embs: FaceEmbeddingRepository, matcher) -> PresencePipeline:
    # Evita o __init__ pesado: so os atributos usados por reload_matcher.
    p = PresencePipeline.__new__(PresencePipeline)
    p.face_embedding_repo = embs
    p.school_id = SCHOOL
    p.device_id = EDGE_DEVICE
    p.matcher = matcher
    return p


def test_reload_includes_student_enrolled_with_other_device_id(repos):
    students, embs = repos
    _add_student(students, embs, "p01", 1)
    pipeline = _pipeline(embs, FAISSMatcher([], dim=512))

    pipeline.reload_matcher()
    assert pipeline.matcher.index.ntotal == 4

    # Aluno novo cadastrado pelo M2 (device_id diferente do Edge).
    _add_student(students, embs, "p12", 2)
    pipeline.reload_matcher()
    assert pipeline.matcher.index.ntotal == 8


def test_reload_empties_index_when_no_active_embeddings(repos):
    students, embs = repos
    _add_student(students, embs, "p01", 1)
    pipeline = _pipeline(embs, FAISSMatcher([], dim=512))
    pipeline.reload_matcher()
    assert pipeline.matcher.index.ntotal == 4

    students.create_student(student_id="p01", school_id=SCHOOL, full_name="p01", is_active=False)
    pipeline.reload_matcher()
    assert pipeline.matcher.index.ntotal == 0
