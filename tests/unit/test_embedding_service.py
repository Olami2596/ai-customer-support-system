import numpy as np
import pytest

from app.services.embedding_service import EmbeddingService


class FakeEmbeddingModel:
    def encode(self, texts, **kwargs):
        return np.array([[0.1] * 384 for _ in texts])


def test_embed_texts_returns_correct_dimensions():
    service = EmbeddingService(model=FakeEmbeddingModel())

    embeddings = service.embed_texts(
        [
            "What is NexaFlow?",
            "How do I reset my password?",
        ]
    )

    assert len(embeddings) == 2
    assert len(embeddings[0]) == 384


def test_embed_texts_returns_empty_list_for_empty_input():
    service = EmbeddingService(model=FakeEmbeddingModel())

    assert service.embed_texts([]) == []


def test_embed_texts_rejects_empty_strings():
    service = EmbeddingService(model=FakeEmbeddingModel())

    with pytest.raises(ValueError):
        service.embed_texts([""])


def test_embed_query_returns_single_vector():
    service = EmbeddingService(model=FakeEmbeddingModel())

    embedding = service.embed_query("How do I cancel my subscription?")

    assert len(embedding) == 384
