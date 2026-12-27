"""The default embedding and re-ranking models, downloaded and run for real.

Deselected by default; run with ``uv run pytest -m models``. The weekly "Models" workflow runs
these to notice changes in the model files, the Hugging Face hub or the inference stack.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from passageport.config import Settings
from passageport.ml.protocols import Embedder, Reranker
from passageport.ml.registry import build_embedder, build_reranker

pytestmark = pytest.mark.models

QUERY = "How do I recover access if I forgot my login credentials?"
RELEVANT = "Use the reset link on the sign-in page to choose a new password for your account."
# Lengths differ on purpose: the backend sorts by length internally and must restore the order.
PASSAGES = [
    "Basil grows best in a warm, sunny spot with regular watering and well-drained soil, and it "
    "should be harvested often so that the plant keeps producing new leaves all summer.",
    RELEVANT,
    "The museum is closed on Mondays.",
]


@pytest.fixture(scope="module")
def settings(tmp_path_factory: pytest.TempPathFactory) -> Settings:
    # An empty cache directory, so that the download itself is part of what is tested.
    cache: Path = tmp_path_factory.mktemp("models")
    return Settings(model_cache_dir=cache)


@pytest.fixture(scope="module")
def embedder(settings: Settings) -> Embedder:
    return build_embedder(settings)


@pytest.fixture(scope="module")
def reranker(settings: Settings) -> Reranker:
    model = build_reranker(settings)
    assert model is not None
    return model


def test_embedder_ranks_a_paraphrase_first(embedder: Embedder) -> None:
    vectors = embedder.embed_documents(PASSAGES)
    query = embedder.embed_query(QUERY)
    assert vectors.shape == (len(PASSAGES), embedder.dimensions)
    assert query.shape == (embedder.dimensions,)
    np.testing.assert_allclose(np.linalg.norm(vectors, axis=1), 1.0, atol=1e-5)
    assert np.linalg.norm(query) == pytest.approx(1.0, abs=1e-5)
    assert PASSAGES[int(np.argmax(vectors @ query))] == RELEVANT


def test_token_count_is_not_truncated_at_the_context_window(embedder: Embedder) -> None:
    # Chunk sizing relies on the true length; the model's own tokenizer stops at 512 tokens.
    assert embedder.count_tokens("word " * 1000) == 1000


def test_reranker_separates_relevant_from_irrelevant(reranker: Reranker, settings: Settings) -> None:
    scores = reranker.score(QUERY, PASSAGES)
    assert len(scores) == len(PASSAGES)
    assert PASSAGES[int(np.argmax(scores))] == RELEVANT
    # Scores are raw logits: the irrelevant passages fall below the default evidence threshold.
    assert all(s < settings.min_rerank_score for s, p in zip(scores, PASSAGES, strict=True) if p != RELEVANT)
