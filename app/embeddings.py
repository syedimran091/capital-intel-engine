"""Embeddings for semantic search.

`hf` uses a local Hugging Face sentence-transformer (no API cost, runs on CPU).
`fake` is a hashing embedder so tests and CI run without downloading a model.
"""

import hashlib
import math
import re
from functools import lru_cache

from app.config import get_settings


def _normalise(v: list[float]) -> list[float]:
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / n for x in v]


def _hash_embed(text: str, dim: int) -> list[float]:
    v = [0.0] * dim
    for tok in re.findall(r"[a-z0-9]+", text.lower()):
        h = int(hashlib.md5(tok.encode()).hexdigest(), 16)
        v[h % dim] += 1.0 if (h >> 8) & 1 else -1.0
    return _normalise(v)


@lru_cache
def _hf_model():
    from langchain_huggingface import HuggingFaceEmbeddings

    return HuggingFaceEmbeddings(model_name=get_settings().embedding_model)


def embed(texts: list[str]) -> list[list[float]]:
    s = get_settings()
    if s.embedding_provider == "hf":
        return [_normalise(v) for v in _hf_model().embed_documents(texts)]
    return [_hash_embed(t, s.embedding_dim) for t in texts]


def cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=False))
