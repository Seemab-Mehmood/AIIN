"""100% Offline ChromaDB RAG engine with deterministic hybrid local embeddings.

Prevents external model downloads from HuggingFace/S3 by implementing a fast,
deterministic 384-dimensional local hashed n-gram + word embedding function
combined with lexical BM25-style reranking for high-precision corporate citations.
"""

from __future__ import annotations

import gc
import hashlib
import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Sequence

import chromadb
from chromadb.api.types import Documents, EmbeddingFunction, Embeddings
from chromadb.config import Settings

from backend.config import CHROMA_DIR
from backend.parsers import ParsedDocument

COLLECTION_NAME = "aiin_corporate_knowledge"

STOPWORDS = {
    "the", "and", "for", "that", "this", "with", "from", "your", "have", "are",
    "was", "were", "will", "would", "could", "should", "about", "into", "their",
    "there", "which", "what", "when", "where", "how", "who", "all", "any", "can",
    "not", "but", "our", "out", "has", "had", "may", "must", "shall", "per",
    "been", "being", "than", "then", "also", "such", "other", "more", "most",
}


def _tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z0-9][a-z0-9\-_/.]{1,}", text.lower())


def _simple_stem(token: str) -> str:
    for suffix in ("ings", "ing", "tion", "ment", "ness", "ies", "es", "ed", "ly", "s"):
        if len(token) > len(suffix) + 2 and token.endswith(suffix):
            return token[: -len(suffix)]
    return token


class OfflineHybridEmbeddingFunction(EmbeddingFunction[Documents]):
    """Zero-network deterministic 384-dim embedding function for ChromaDB."""

    def __init__(self, dim: int = 384) -> None:
        self.dim = dim

    @staticmethod
    def name() -> str:
        return "aiin_offline_hybrid_v1"

    def get_config(self) -> dict[str, Any]:
        return {"dim": self.dim}

    @staticmethod
    def build_from_config(config: dict[str, Any]) -> "OfflineHybridEmbeddingFunction":
        return OfflineHybridEmbeddingFunction(dim=int(config.get("dim", 384)))

    def default_space(self) -> str:
        return "cosine"

    def _embed_single(self, text: str) -> list[float]:
        vec = [0.0] * self.dim
        tokens = _tokenize(text)
        if not tokens:
            vec[0] = 1.0
            return vec

        def _add_feature(feat: str, weight: float) -> None:
            digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
            idx = int.from_bytes(digest[:4], "little") % self.dim
            sign = 1.0 if (digest[4] & 1) == 0 else -1.0
            vec[idx] += sign * weight

        filtered = [t for t in tokens if t not in STOPWORDS]
        active_tokens = filtered if filtered else tokens

        for tok in active_tokens:
            stem = _simple_stem(tok)
            _add_feature(f"w:{tok}", 2.2)
            _add_feature(f"s:{stem}", 1.8)
            if len(tok) >= 4:
                padded = f"<{tok}>"
                for i in range(len(padded) - 3):
                    _add_feature(f"c:{padded[i:i+4]}", 0.45)

        for i in range(len(active_tokens) - 1):
            bg = f"b:{_simple_stem(active_tokens[i])}_{_simple_stem(active_tokens[i+1])}"
            _add_feature(bg, 1.4)

        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [round(v / norm, 6) for v in vec]

    def __call__(self, input: Documents) -> Embeddings:
        return [self._embed_single(str(doc)) for doc in input]


@dataclass
class RetrievedChunk:
    chunk_id: str
    filename: str
    page_number: int
    text: str
    score: float
    version: int = 1

    @property
    def citation_tag(self) -> str:
        return f"[Source: {self.filename}, Page {self.page_number}]"

    def to_dict(self) -> dict[str, Any]:
        return {
            "chunk_id": self.chunk_id,
            "filename": self.filename,
            "page_number": self.page_number,
            "citation": self.citation_tag,
            "score": round(self.score, 4),
            "excerpt": self.text[:360] + ("..." if len(self.text) > 360 else ""),
            "text": self.text,
            "version": self.version,
        }


def chunk_page_text(text: str, chunk_size: int = 680, overlap: int = 120) -> list[str]:
    """Split a page's text into overlapping chunks preserving sentence/paragraph flow."""
    clean = text.strip()
    if not clean:
        return []
    if len(clean) <= chunk_size:
        return [clean]

    chunks: list[str] = []
    start = 0
    total = len(clean)
    while start < total:
        end = min(start + chunk_size, total)
        if end < total:
            # Prefer splitting on paragraph, newline, or sentence boundary
            boundary = max(
                clean.rfind("\n\n", start + chunk_size // 2, end),
                clean.rfind("\n", start + chunk_size // 2, end),
                clean.rfind(". ", start + chunk_size // 2, end),
                clean.rfind("; ", start + chunk_size // 2, end),
            )
            if boundary > start:
                end = boundary + 1

        piece = clean[start:end].strip()
        if piece:
            chunks.append(piece)

        if end >= total:
            break
        start = max(end - overlap, start + 1)

    return chunks


class OfflineRAGEngine:
    """Manages local persistent ChromaDB storage and hybrid retrieval."""

    def __init__(self, persist_dir: Path = CHROMA_DIR) -> None:
        self.persist_dir = Path(persist_dir)
        self.persist_dir.mkdir(parents=True, exist_ok=True)
        self._embedder = OfflineHybridEmbeddingFunction(dim=384)
        self._client = None
        self._collection = None
        self._init_client()

    def _init_client(self) -> None:
        self.persist_dir.mkdir(parents=True, exist_ok=True)
        settings = Settings(anonymized_telemetry=False, allow_reset=True)
        self._client = chromadb.PersistentClient(
            path=str(self.persist_dir),
            settings=settings,
        )
        self._collection = self._client.get_or_create_collection(
            name=COLLECTION_NAME,
            embedding_function=self._embedder,
            metadata={"hnsw:space": "cosine", "engine": "aiin_offline"},
        )

    def close(self) -> None:
        """Release ChromaDB file handles cleanly (essential on Windows before .brain import)."""
        try:
            if self._client is not None and hasattr(self._client, "_system"):
                self._client._system.stop()
        except Exception:
            pass
        try:
            from chromadb.api.shared_system_client import SharedSystemClient

            SharedSystemClient.clear_system_cache()
        except Exception:
            pass
        self._collection = None
        self._client = None
        gc.collect()

    def reload(self) -> None:
        self.close()
        self._init_client()

    def index_document(self, parsed: ParsedDocument, version: int = 1) -> int:
        """Delete previous chunks for filename and index all current page chunks."""
        if self._collection is None:
            self._init_client()

        # Remove older version chunks for this filename
        try:
            existing = self._collection.get(where={"filename": parsed.filename})
            if existing and existing.get("ids"):
                self._collection.delete(ids=existing["ids"])
        except Exception:
            pass

        ids: list[str] = []
        docs: list[str] = []
        metadatas: list[dict[str, Any]] = []

        file_slug = hashlib.sha1(parsed.filename.encode("utf-8")).hexdigest()[:12]
        global_idx = 0

        for page in parsed.pages:
            page_chunks = chunk_page_text(page.text)
            for local_idx, chunk_text in enumerate(page_chunks):
                chunk_id = f"{file_slug}_v{version}_p{page.page_number}_c{local_idx}_{global_idx}"
                ids.append(chunk_id)
                docs.append(chunk_text)
                metadatas.append(
                    {
                        "filename": parsed.filename,
                        "file_type": parsed.file_type,
                        "page_number": int(page.page_number),
                        "version": int(version),
                        "chunk_index": global_idx,
                    }
                )
                global_idx += 1

        if ids:
            # Batch upsert for performance
            batch_size = 64
            for i in range(0, len(ids), batch_size):
                self._collection.upsert(
                    ids=ids[i : i + batch_size],
                    documents=docs[i : i + batch_size],
                    metadatas=metadatas[i : i + batch_size],
                )

        return len(ids)

    def total_chunks(self) -> int:
        if self._collection is None:
            self._init_client()
        try:
            return int(self._collection.count())
        except Exception:
            return 0

    def delete_document(self, filename: str) -> int:
        """Delete all indexed ChromaDB vector chunks belonging to filename."""
        if self._collection is None:
            self._init_client()
        try:
            existing = self._collection.get(where={"filename": filename})
            ids = existing.get("ids") or []
            if ids:
                self._collection.delete(ids=ids)
            return len(ids)
        except Exception:
            return 0

    def clear_all(self) -> None:
        """Remove all vector chunks from the local ChromaDB collection cleanly."""
        if self._collection is None:
            self._init_client()
        try:
            existing = self._collection.get()
            ids = existing.get("ids") or []
            if ids:
                batch_size = 200
                for i in range(0, len(ids), batch_size):
                    self._collection.delete(ids=ids[i : i + batch_size])
        except Exception:
            pass

    def query(
        self,
        query_text: str,
        top_k: int = 5,
        filename_filter: str | None = None,
    ) -> list[RetrievedChunk]:
        """Hybrid vector + lexical reranked retrieval strictly over local ChromaDB."""
        if self._collection is None:
            self._init_client()

        count = self.total_chunks()
        if count == 0:
            return []

        n_results = min(max(top_k * 4, 16), count)
        where_clause = {"filename": filename_filter} if filename_filter else None

        res = self._collection.query(
            query_texts=[query_text],
            n_results=n_results,
            where=where_clause,
            include=["documents", "metadatas", "distances"],
        )

        ids_list = (res.get("ids") or [[]])[0]
        docs_list = (res.get("documents") or [[]])[0]
        metas_list = (res.get("metadatas") or [[]])[0]
        dists_list = (res.get("distances") or [[]])[0]

        q_tokens = [t for t in _tokenize(query_text) if t not in STOPWORDS]
        q_stems = {_simple_stem(t) for t in q_tokens}
        q_lower = query_text.lower().strip()

        scored: list[RetrievedChunk] = []
        for cid, text, meta, dist in zip(ids_list, docs_list, metas_list, dists_list):
            if not text:
                continue
            vec_sim = max(0.0, 1.0 - float(dist))
            text_lower = text.lower()
            doc_tokens = _tokenize(text)
            doc_stems = {_simple_stem(t) for t in doc_tokens}

            # Lexical overlap + exact term/number match boost
            if q_stems:
                overlap = len(q_stems & doc_stems) / len(q_stems)
            else:
                overlap = 0.0

            phrase_bonus = 0.18 if (len(q_lower) >= 6 and q_lower in text_lower) else 0.0
            exact_hits = sum(1 for t in q_tokens if len(t) >= 3 and t in text_lower)
            exact_bonus = min(0.25, exact_hits * 0.05)

            filename = str(meta.get("filename", "Unknown"))
            fname_bonus = 0.12 if any(t in filename.lower() for t in q_tokens if len(t) >= 3) else 0.0

            final_score = (0.52 * vec_sim) + (0.36 * overlap) + phrase_bonus + exact_bonus + fname_bonus

            scored.append(
                RetrievedChunk(
                    chunk_id=str(cid),
                    filename=filename,
                    page_number=int(meta.get("page_number", 1)),
                    text=str(text),
                    score=final_score,
                    version=int(meta.get("version", 1)),
                )
            )

        scored.sort(key=lambda c: c.score, reverse=True)

        # Keep diverse top_k chunks while avoiding near-duplicate snippets
        selected: list[RetrievedChunk] = []
        seen_keys: set[tuple[str, int, str]] = set()
        for chunk in scored:
            sig = (chunk.filename, chunk.page_number, chunk.text[:90])
            if sig in seen_keys:
                continue
            seen_keys.add(sig)
            selected.append(chunk)
            if len(selected) >= top_k:
                break

        return selected

    def get_chunks_for_document(self, filename: str, limit: int = 30) -> list[RetrievedChunk]:
        if self._collection is None:
            self._init_client()
        try:
            res = self._collection.get(
                where={"filename": filename},
                include=["documents", "metadatas"],
            )
        except Exception:
            return []

        items: list[tuple[int, RetrievedChunk]] = []
        for cid, text, meta in zip(
            res.get("ids") or [], res.get("documents") or [], res.get("metadatas") or []
        ):
            idx = int(meta.get("chunk_index", 0))
            items.append(
                (
                    idx,
                    RetrievedChunk(
                        chunk_id=str(cid),
                        filename=str(meta.get("filename", filename)),
                        page_number=int(meta.get("page_number", 1)),
                        text=str(text),
                        score=1.0,
                        version=int(meta.get("version", 1)),
                    ),
                )
            )
        items.sort(key=lambda pair: pair[0])
        return [chunk for _, chunk in items[:limit]]
