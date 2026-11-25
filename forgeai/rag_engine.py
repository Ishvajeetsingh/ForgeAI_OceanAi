import numpy as np
from rank_bm25 import BM25Okapi
from sklearn.feature_extraction.text import TfidfVectorizer
from typing import Any, List


class HybridRetriever:
    def __init__(self, chunk_size: int = 512, chunk_overlap: int = 50,
                 top_k: int = 5, min_similarity_score: float = 0.3,
                 bm25_weight: float = 0.5, tfidf_weight: float = 0.5):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.top_k = top_k
        self.min_similarity_score = min_similarity_score
        self.bm25_weight = bm25_weight
        self.tfidf_weight = tfidf_weight
        self.corpus: List[str] = []
        self.bm25: BM25Okapi | None = None
        self.tfidf_vectorizer: TfidfVectorizer | None = None
        self.tfidf_matrix = None

    def index_documents(self, chunks: List[str]) -> None:
        self.corpus = chunks
        self.bm25 = BM25Okapi(chunks)
        self.tfidf_vectorizer = TfidfVectorizer(stop_words="english")
        self.tfidf_matrix = self.tfidf_vectorizer.fit_transform(chunks)

    def retrieve(self, query: str) -> list[dict[str, Any]]:
        if not self.corpus:
            return []

        bm25_scores = self.bm25.get_scores(query) if self.bm25 else [0.0] * len(self.corpus)
        bm25_scores = np.array(bm25_scores, dtype=float)
        bm25_min, bm25_max = float(bm25_scores.min()), float(bm25_scores.max())
        if bm25_max > bm25_min:
            bm25_scores = (bm25_scores - bm25_min) / (bm25_max - bm25_min)
        else:
            bm25_scores = np.zeros_like(bm25_scores)

        tfidf_query = self.tfidf_vectorizer.transform([query])
        tfidf_scores = (tfidf_query * self.tfidf_matrix.T).toarray()[0]

        combined = self.bm25_weight * bm25_scores + self.tfidf_weight * tfidf_scores
        threshold = max(self.min_similarity_score, 0.0)

        top_indices = sorted(range(len(self.corpus)), key=lambda i: combined[i], reverse=True)[: self.top_k]
        results = []
        for idx in top_indices:
            if combined[idx] >= threshold:
                results.append({
                    "chunk_index": idx,
                    "text": self.corpus[idx],
                    "score": float(combined[idx]),
                })
        return results