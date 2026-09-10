import hashlib
import math
import re
from collections.abc import Iterable


class EmbeddingProvider:
    dimensions: int

    def embed(self, text: str) -> tuple[float, ...]:
        raise NotImplementedError

    def embed_many(self, texts: Iterable[str]) -> tuple[tuple[float, ...], ...]:
        return tuple(self.embed(text) for text in texts)


class LocalHashEmbeddingProvider(EmbeddingProvider):
    """Deterministic development embedding with no model or network dependency."""

    def __init__(self, dimensions: int = 128) -> None:
        if dimensions < 8:
            raise ValueError("Embedding dimensions must be at least 8")
        self.dimensions = dimensions

    def embed(self, text: str) -> tuple[float, ...]:
        vector = [0.0] * self.dimensions
        tokens = re.findall(r"[a-zA-Z_][a-zA-Z0-9_]*", text.lower())
        for token in tokens:
            digest = hashlib.sha256(token.encode("utf-8")).digest()
            index = int.from_bytes(digest[:4], "big") % self.dimensions
            sign = 1.0 if digest[4] % 2 else -1.0
            vector[index] += sign
        magnitude = math.sqrt(sum(value * value for value in vector))
        if magnitude == 0:
            return tuple(vector)
        return tuple(value / magnitude for value in vector)
