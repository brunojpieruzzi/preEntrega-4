"""Evalúa el recuperador con el golden set: Precision@k y Recall@k.

Uso:
    python evaluate.py               # compara BM25, vectorial e híbrido
    python evaluate.py --solo-bm25   # línea base léxica, sin claves ni red
"""
import argparse
import json
from collections.abc import Callable
from pathlib import Path

from langchain_core.documents import Document

import config
from ingest import load_chunks
from rag_system import RAGSystem, build_bm25


def precision_at_k(retrieved: list[str], expected: set[str], k: int) -> float:
    """Proporción de las k posiciones ocupadas por fragmentos de un documento esperado."""
    return sum(doc_id in expected for doc_id in retrieved[:k]) / k


def recall_at_k(retrieved: list[str], expected: set[str], k: int) -> float:
    """Proporción de los documentos esperados que aparecen en el top-k."""
    return len(expected.intersection(retrieved[:k])) / len(expected)


def load_golden_set(path: Path = config.GOLDEN_SET) -> list[dict]:
    return json.loads(path.read_text(encoding="utf-8"))


def evaluate(
    search: Callable[[str], list[Document]], golden_set: list[dict], k: int = config.TOP_K
) -> dict:
    """Ejecuta cada pregunta y promedia las métricas."""
    rows = []
    for case in golden_set:
        expected = {case["documento_id_esperado"]}
        retrieved = [d.metadata["documento_id"] for d in search(case["pregunta"])[:k]]
        rows.append(
            {
                "pregunta": case["pregunta"],
                "esperado": case["documento_id_esperado"],
                "recuperados": retrieved,
                "precision": precision_at_k(retrieved, expected, k),
                "recall": recall_at_k(retrieved, expected, k),
            }
        )
    return {
        "filas": rows,
        "precision": sum(r["precision"] for r in rows) / len(rows),
        "recall": sum(r["recall"] for r in rows) / len(rows),
    }


def max_precision(chunks: list[Document], golden_set: list[dict], k: int = config.TOP_K) -> float:
    """Techo de Precision@k: un documento con menos de k fragmentos no puede llenar el top-k."""
    per_document: dict[str, int] = {}
    for chunk in chunks:
        doc_id = chunk.metadata["documento_id"]
        per_document[doc_id] = per_document.get(doc_id, 0) + 1
    return sum(
        min(per_document.get(c["documento_id_esperado"], 0), k) / k for c in golden_set
    ) / len(golden_set)


def print_report(results: dict[str, dict], ceiling: float, k: int) -> None:
    name, detail = list(results.items())[-1]
    print(f"\nDetalle por pregunta ({name})")
    print("-" * 72)
    for number, row in enumerate(detail["filas"], start=1):
        print(f"{number}. {row['pregunta']}")
        print(f"   esperado:    {row['esperado']}")
        print(f"   recuperados: {', '.join(row['recuperados']) or '(ninguno)'}")
        print(f"   Recall@{k}: {row['recall']:.2f}   Precision@{k}: {row['precision']:.2f}")

    print(f"\nResumen ({len(detail['filas'])} preguntas)")
    print("-" * 72)
    print(f"{'Buscador':<14}{f'Recall@{k}':>12}{f'Precision@{k}':>16}")
    for name, result in results.items():
        print(f"{name:<14}{result['recall']:>12.2f}{result['precision']:>16.2f}")
    print(f"\nPrecision@{k} máxima posible con este corpus: {ceiling:.2f}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Precision@k y Recall@k sobre el golden set")
    parser.add_argument("--solo-bm25", action="store_true", help="no usa Pinecone ni OpenAI")
    args = parser.parse_args()

    k = config.TOP_K
    golden_set = load_golden_set()
    chunks = load_chunks()

    if args.solo_bm25:
        bm25 = build_bm25(chunks, config.CANDIDATE_K)
        results = {"BM25": evaluate(bm25.invoke, golden_set, k)}
    else:
        config.require_env("PINECONE_API_KEY", "OPENAI_API_KEY")
        rag = RAGSystem(chunks=chunks)
        results = {
            "BM25": evaluate(rag.bm25_retriever().invoke, golden_set, k),
            "Vectorial": evaluate(rag.vector_retriever().invoke, golden_set, k),
            "Híbrido": evaluate(rag.retrieve, golden_set, k),
        }
    print_report(results, max_precision(chunks, golden_set, k), k)


if __name__ == "__main__":
    main()
