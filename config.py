"""Configuración compartida por el setup, la ingesta, el recuperador y la evaluación.

Modelo de embeddings y dimensión viven en un único lugar: así el índice se crea,
se llena y se consulta siempre con vectores compatibles.
"""
import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).parent
DATA_DIR = BASE_DIR / "data"
GOLDEN_SET = BASE_DIR / "golden_set.json"

EMBEDDING_MODEL = "text-embedding-3-small"
EMBEDDING_DIMENSION = 1536  # la que devuelve text-embedding-3-small
METRIC = "cosine"

INDEX_NAME = os.getenv("INDEX_NAME", "preentrega4-rag")
NAMESPACE = os.getenv("PINECONE_NAMESPACE", "docs-tecnicos")
PINECONE_CLOUD = os.getenv("PINECONE_CLOUD", "aws")
PINECONE_REGION = os.getenv("PINECONE_REGION", "us-east-1")

# Chunking medido en tokens (cl100k_base, el tokenizador del modelo de embeddings).
CHUNK_SIZE = 600
CHUNK_OVERLAP = 80

TOP_K = 5  # documentos que devuelve el sistema
CANDIDATE_K = 10  # candidatos que aporta cada buscador antes de fusionar
WEIGHTS = (0.5, 0.5)  # (BM25, vectorial)


def require_env(*names: str) -> None:
    """Corta con un mensaje claro si falta alguna clave en el entorno."""
    missing = [name for name in names if not os.getenv(name)]
    if missing:
        raise SystemExit(
            f"Faltan variables de entorno: {', '.join(missing)}. "
            "Copiá .env.example a .env y completalas."
        )


def get_pinecone():
    from pinecone import Pinecone

    require_env("PINECONE_API_KEY")
    return Pinecone(api_key=os.environ["PINECONE_API_KEY"])


def get_embeddings():
    """Único punto de creación de embeddings (indexación y consulta)."""
    from langchain_openai import OpenAIEmbeddings

    require_env("OPENAI_API_KEY")
    return OpenAIEmbeddings(model=EMBEDDING_MODEL)


def get_vector_store(index=None):
    """PineconeVectorStore sobre el índice y namespace configurados."""
    from langchain_pinecone import PineconeVectorStore

    embeddings = get_embeddings()
    if index is None:
        index = get_pinecone().Index(INDEX_NAME)
    return PineconeVectorStore(
        index=index, embedding=embeddings, text_key="text", namespace=NAMESPACE
    )
