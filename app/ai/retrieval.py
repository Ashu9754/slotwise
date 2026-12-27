"""Retrieval for the help assistant: chunk, index, search, fuse."""
import math
import re
import zlib
from collections import Counter
from dataclasses import dataclass

import numpy as np


# region: chunk
@dataclass(frozen=True)
class Chunk:
    id: str
    org_id: int
    source: str
    heading: str
    text: str


def chunk_markdown(source: str, body: str, org_id: int,
                   max_words: int = 120) -> list[Chunk]:
    """Split at headings, then at paragraphs, and keep the heading with each."""
    chunks: list[Chunk] = []
    for number, section in enumerate(re.split(r"(?m)^#+ ", body)):
        if not section.strip():
            continue
        heading, _, content = section.partition("\n")
        pieces: list[str] = [""]
        for paragraph in re.split(r"\n\s*\n", content.strip()):
            candidate = f"{pieces[-1]}\n\n{paragraph}".strip()
            if pieces[-1] and len(candidate.split()) > max_words:
                pieces.append(paragraph)
            else:
                pieces[-1] = candidate
        for part, text in enumerate(pieces):
            chunks.append(Chunk(f"{source}#{number}.{part}", org_id, source,
                                heading.strip(), text))
    return chunks
# endregion


STOPWORDS = frozenset(
    ["a", "an", "and", "are", "be", "can", "do", "does", "for", "how", "i", "if", "in", "is", "it", "my", "of", "on", "or", "the", "to", "we", "what", "when", "will", "with", "you", "your"])


def tokens(text: str) -> list[str]:
    return [w for w in re.findall(r"\w+", text.lower()) if w not in STOPWORDS]


# region: bm25
class BM25:
    """Keyword ranking. Rare words count for more; long texts count for less."""

    def __init__(self, texts: list[str], k1: float = 1.5, b: float = 0.75):
        self.k1, self.b = k1, b
        self.counts = [Counter(tokens(text)) for text in texts]
        self.lengths = [sum(c.values()) for c in self.counts]
        self.average = sum(self.lengths) / max(len(texts), 1) or 1
        seen_in = Counter(word for c in self.counts for word in c)
        n = len(texts)
        self.idf = {word: math.log(1 + (n - df + 0.5) / (df + 0.5))
                    for word, df in seen_in.items()}

    def scores(self, query: str) -> list[float]:
        result = []
        for count, length in zip(self.counts, self.lengths):
            norm = self.k1 * (1 - self.b + self.b * length / self.average)
            result.append(sum(
                self.idf[w] * count[w] * (self.k1 + 1) / (count[w] + norm)
                for w in tokens(query) if w in count))
        return result
# endregion


# region: embed
class HashingEmbedder:
    """A stand-in for a real embedding model: character trigrams, hashed.

    It catches related forms (book, booking) but not true synonyms.
    Swap in a hosted or open embedding model behind the same method.
    """

    def __init__(self, dimensions: int = 512):
        self.dimensions = dimensions

    def embed(self, texts: list[str]) -> np.ndarray:
        matrix = np.zeros((len(texts), self.dimensions))
        for row, text in enumerate(texts):
            for word in tokens(text):
                padded = f"#{word}#"
                for i in range(len(padded) - 2):
                    slot = zlib.crc32(padded[i:i + 3].encode())
                    matrix[row, slot % self.dimensions] += 1
        norms = np.linalg.norm(matrix, axis=1, keepdims=True)
        return matrix / np.where(norms == 0, 1, norms)
# endregion


# region: hybrid
def fuse(rankings: list[list[int]], k: int = 60) -> list[int]:
    """Reciprocal rank fusion: reward items that rank well in any list."""
    scores: Counter = Counter()
    for ranking in rankings:
        for position, item in enumerate(ranking, start=1):
            scores[item] += 1 / (k + position)
    return [item for item, _ in scores.most_common()]


class Index:
    def __init__(self, chunks: list[Chunk], embedder=None):
        self.chunks = chunks
        self.embedder = embedder or HashingEmbedder()
        texts = [f"{c.heading}\n{c.text}" for c in chunks]
        self.bm25 = BM25(texts)
        self.vectors = self.embedder.embed(texts)

    def search(self, query: str, *, org_id: int, top: int = 4,
               mode: str = "hybrid") -> list[Chunk]:
        """Filter by business before ranking, never after."""
        allowed = [i for i, c in enumerate(self.chunks) if c.org_id == org_id]
        keyword = self.bm25.scores(query)
        similar = self.vectors @ self.embedder.embed([query])[0]
        by_keyword = sorted((i for i in allowed if keyword[i] > 0),
                            key=lambda i: -keyword[i])
        by_vector = sorted((i for i in allowed if similar[i] > 0),
                           key=lambda i: -similar[i])
        ranked = {"keyword": by_keyword, "vector": by_vector,
                  "hybrid": fuse([by_keyword[:20], by_vector[:20]])}[mode]
        return [self.chunks[i] for i in ranked[:top]]
# endregion
