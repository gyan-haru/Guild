from __future__ import annotations

import math
import re
from collections import Counter
from typing import NamedTuple

from app.core.config import get_settings

TOKEN_PATTERN = re.compile(r"[A-Za-z0-9]+|[一-龥ぁ-んァ-ヶー]{1,24}")


class EmbeddingResult(NamedTuple):
    vector: list[float]
    fallback_used: bool
    provider: str


def normalize_text(text: str) -> str:
    return " ".join((text or "").lower().split())


def extract_tokens(text: str) -> list[str]:
    normalized = normalize_text(text)
    tokens = TOKEN_PATTERN.findall(normalized)
    if not tokens:
        return []
    bigrams: list[str] = []
    condensed = normalized.replace(" ", "")
    for idx in range(max(0, len(condensed) - 1)):
        bigrams.append(condensed[idx : idx + 2])
        if len(bigrams) >= 64:
            break
    return tokens + bigrams


def cosine_similarity(left: list[float], right: list[float]) -> float:
    if not left or not right or len(left) != len(right):
        return 0.0
    numerator = sum(a * b for a, b in zip(left, right))
    left_norm = math.sqrt(sum(a * a for a in left))
    right_norm = math.sqrt(sum(b * b for b in right))
    if left_norm == 0 or right_norm == 0:
        return 0.0
    return numerator / (left_norm * right_norm)


def keyword_overlap_score(query: str, content: str) -> float:
    query_counts = Counter(extract_tokens(query))
    content_counts = Counter(extract_tokens(content))
    if not query_counts:
        return 0.0
    overlap = sum(min(count, content_counts.get(token, 0)) for token, count in query_counts.items())
    return overlap / max(1, sum(query_counts.values()))


def _local_hash_embedding(text: str, dimensions: int) -> list[float]:
    vector = [0.0] * dimensions
    tokens = extract_tokens(text)
    if not tokens:
        return vector

    for token in tokens:
        index = hash(token) % dimensions
        sign = 1.0 if (hash(f"{token}:sign") % 2 == 0) else -1.0
        vector[index] += sign

    norm = math.sqrt(sum(value * value for value in vector))
    if norm == 0:
        return vector
    return [value / norm for value in vector]


def generate_embedding(text: str) -> EmbeddingResult:
    settings = get_settings()
    provider = settings.embedding_provider.lower()
    if provider != "local_hash" and settings.openai_api_key:
        try:
            from openai import OpenAI

            client = OpenAI(api_key=settings.openai_api_key)
            response = client.embeddings.create(model=settings.embedding_model, input=text)
            vector = response.data[0].embedding
            return EmbeddingResult(vector=list(vector), fallback_used=False, provider=provider)
        except Exception:
            return EmbeddingResult(
                vector=_local_hash_embedding(text, settings.embedding_dimensions),
                fallback_used=True,
                provider="local_hash",
            )

    return EmbeddingResult(
        vector=_local_hash_embedding(text, settings.embedding_dimensions),
        fallback_used=False,
        provider="local_hash",
    )
