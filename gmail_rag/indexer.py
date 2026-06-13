"""Embeddings + ChromaDB persistence."""
import chromadb
from sentence_transformers import SentenceTransformer

from . import config

_model = None
_collection = None


def get_model() -> SentenceTransformer:
    global _model
    if _model is None:
        _model = SentenceTransformer(config.EMBEDDING_MODEL)
    return _model


def get_collection():
    global _collection
    if _collection is None:
        config.CHROMA_DIR.mkdir(parents=True, exist_ok=True)
        client = chromadb.PersistentClient(path=str(config.CHROMA_DIR))
        _collection = client.get_or_create_collection(
            config.COLLECTION_NAME, metadata={"hnsw:space": "cosine"}
        )
    return _collection


def index_chunks(chunks: list[dict]) -> int:
    """Embed and upsert chunks. Returns the number indexed."""
    if not chunks:
        return 0
    texts = [c["text"] for c in chunks]
    embeddings = get_model().encode(
        texts, batch_size=64, show_progress_bar=len(texts) > 200
    )
    get_collection().upsert(
        ids=[c["id"] for c in chunks],
        embeddings=embeddings.tolist(),
        documents=texts,
        metadatas=[c["metadata"] for c in chunks],
    )
    return len(chunks)


def delete_message(message_id: str) -> None:
    get_collection().delete(where={"message_id": message_id})


def reset_collection() -> None:
    """Drop and recreate the collection (used by full re-sync)."""
    global _collection
    config.CHROMA_DIR.mkdir(parents=True, exist_ok=True)
    client = chromadb.PersistentClient(path=str(config.CHROMA_DIR))
    try:
        client.delete_collection(config.COLLECTION_NAME)
    except Exception:
        pass
    _collection = client.get_or_create_collection(
        config.COLLECTION_NAME, metadata={"hnsw:space": "cosine"}
    )


def search(query: str, top_k: int = config.QUERY_TOP_K) -> list[dict]:
    embedding = get_model().encode([query])
    res = get_collection().query(
        query_embeddings=embedding.tolist(),
        n_results=top_k,
        include=["documents", "metadatas", "distances"],
    )
    hits = []
    for doc, meta, dist in zip(
        res["documents"][0], res["metadatas"][0], res["distances"][0]
    ):
        hits.append({"text": doc, "metadata": meta, "score": 1 - dist})
    return hits
