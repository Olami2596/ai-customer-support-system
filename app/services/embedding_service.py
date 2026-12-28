from sentence_transformers import SentenceTransformer

from app.core.config import settings


class EmbeddingService:
    def __init__(self, model=None):
        # Lazy loading: the model is not downloaded until needed.
        self._model = model

    @property
    def model(self):
        if self._model is None:
            self._model = SentenceTransformer(settings.embedding_model_name)

        return self._model

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []

        if any(not text.strip() for text in texts):
            raise ValueError("Embedding input cannot contain empty text")

        embeddings = self.model.encode(
            texts,
            convert_to_numpy=True,
            normalize_embeddings=True,
            show_progress_bar=False,
        )

        if len(embeddings) != len(texts):
            raise ValueError("Embedding count does not match input count")

        if embeddings.shape[1] != settings.embedding_dimension:
            raise ValueError(
                f"Expected {settings.embedding_dimension} dimensions, "
                f"received {embeddings.shape[1]}"
            )

        return embeddings.tolist()

    def embed_query(self, query: str) -> list[float]:
        if not query.strip():
            raise ValueError("Query cannot be empty")

        return self.embed_texts([query])[0]
