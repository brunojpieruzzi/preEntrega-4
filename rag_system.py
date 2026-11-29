"""Recuperador híbrido: BM25 (léxico) + Pinecone (semántico) con EnsembleRetriever.

Uso:
    python rag_system.py "¿Cómo configuro un timeout en httpx?"
    python rag_system.py "fixtures compartidas" --categoria testing
"""
import argparse
import re
import unicodedata

from langchain_classic.retrievers import EnsembleRetriever
from langchain_community.retrievers import BM25Retriever
from langchain_core.documents import Document
from langchain_core.vectorstores import VectorStore

import config
from ingest import load_chunks

STOPWORDS = frozenset(
    "a al algo ante como con cual cuales cuando de del desde donde el ella en entre es esa ese eso "
    "esta este esto hace hacer hay la las le les lo los mas me mi muy no nos o para pero por porque "
    "puedo que quien se si sin sobre son su sus tambien te tiene un una uno unos usar uso y ya yo".split()
)


def tokenize(text: str) -> list[str]:
    """Minúsculas, sin acentos ni signos; los identificadores se conservan.

    'model_dump()' produce 'model_dump', 'model' y 'dump', así coincide tanto la
    búsqueda del nombre exacto como la de sus partes.
    """
    text = unicodedata.normalize("NFKD", text.lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    tokens = []
    for word in re.findall(r"[a-z0-9_]+", text):
        parts = [p for p in word.split("_") if p]
        if len(parts) > 1:
            tokens.append(word)
        tokens += parts
    return [t for t in tokens if t not in STOPWORDS]


class MatchingBM25Retriever(BM25Retriever):
    """BM25Retriever que descarta fragmentos sin ninguna coincidencia.

    El original completa siempre k resultados, aunque tengan puntaje 0; en la
    fusión eso premiaría fragmentos que no comparten ni una palabra.
    """

    def _get_relevant_documents(self, query: str, *, run_manager) -> list[Document]:
        scores = self.vectorizer.get_scores(self.preprocess_func(query))
        ranked = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)
        return [self.docs[i] for i in ranked[: self.k] if scores[i] > 0]


def build_bm25(chunks: list[Document], k: int) -> BM25Retriever:
    """Índice léxico en memoria sobre los fragmentos."""
    return MatchingBM25Retriever.from_documents(chunks, preprocess_func=tokenize, k=k)


class RAGSystem:
    """Encapsula el EnsembleRetriever y devuelve los top-k fragmentos."""

    def __init__(
        self,
        vector_store: VectorStore | None = None,
        chunks: list[Document] | None = None,
        top_k: int = config.TOP_K,
        candidate_k: int = config.CANDIDATE_K,
        weights: tuple[float, float] = config.WEIGHTS,
    ):
        self.vector_store = vector_store if vector_store is not None else config.get_vector_store()
        self.chunks = chunks if chunks is not None else load_chunks()
        self.top_k = top_k
        self.candidate_k = candidate_k
        self.weights = list(weights)

    def bm25_retriever(self, categoria: str | None = None) -> BM25Retriever:
        chunks = [
            c for c in self.chunks if categoria is None or c.metadata["categoria"] == categoria
        ]
        if not chunks:
            raise ValueError(f"No hay fragmentos con la categoría '{categoria}'")
        return build_bm25(chunks, self.candidate_k)

    def vector_retriever(self, categoria: str | None = None):
        search_kwargs: dict = {"k": self.candidate_k}
        if categoria:
            search_kwargs["filter"] = {"categoria": {"$eq": categoria}}
        return self.vector_store.as_retriever(search_kwargs=search_kwargs)

    def ensemble_retriever(self, categoria: str | None = None) -> EnsembleRetriever:
        """Fusiona ambos rankings con Reciprocal Rank Fusion ponderado."""
        return EnsembleRetriever(
            retrievers=[self.bm25_retriever(categoria), self.vector_retriever(categoria)],
            weights=self.weights,
            id_key="chunk_id",  # un mismo fragmento de ambos buscadores suma, no se duplica
        )

    def retrieve(self, query: str, categoria: str | None = None) -> list[Document]:
        """Top-k híbrido para una consulta, opcionalmente filtrado por categoría."""
        return self.ensemble_retriever(categoria).invoke(query)[: self.top_k]


def main() -> None:
    parser = argparse.ArgumentParser(description="Consulta híbrida sobre el corpus")
    parser.add_argument("consulta")
    parser.add_argument("--categoria", help="filtrar por categoría (metadata)")
    args = parser.parse_args()

    results = RAGSystem().retrieve(args.consulta, args.categoria)
    print(f"\nTop {len(results)} para: {args.consulta}\n")
    for position, doc in enumerate(results, start=1):
        m = doc.metadata
        preview = " ".join(doc.page_content.split())[:160]
        # Pinecone devuelve los números como float.
        print(f"{position}. {m['chunk_id']}  ({m['source']}, pág. {int(m['page'])}, {m['categoria']})")
        print(f"   {preview}...\n")


if __name__ == "__main__":
    main()
