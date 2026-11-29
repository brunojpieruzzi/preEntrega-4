"""Pipeline de ingesta: /data (Markdown, JSON, PDF) -> chunks -> embeddings -> Pinecone.

Uso:
    python ingest.py             # sube los fragmentos y borra los que ya no existen
    python ingest.py --dry-run   # solo carga y fragmenta; no necesita claves
"""
import argparse
import json
import time
from pathlib import Path

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter
from pypdf import PdfReader

import config

PDF_METADATA = "metadata_pdf.json"  # categoría y etiquetas de cada PDF


def _metadata(source: str, documento_id: str, page: int, categoria: str, tags: list[str]) -> dict:
    return {
        "source": source,
        "documento_id": documento_id,
        "page": page,
        "categoria": categoria,
        "tags": tags,
    }


def _parse_front_matter(text: str) -> tuple[dict[str, str], str]:
    """Separa el encabezado '--- clave: valor ---' del cuerpo de un Markdown."""
    if not text.startswith("---\n"):
        return {}, text
    header, separator, body = text[4:].partition("\n---\n")
    if not separator:
        return {}, text
    fields = {}
    for line in header.splitlines():
        key, _, value = line.partition(":")
        fields[key.strip()] = value.strip()
    return fields, body.strip()


def load_markdown(path: Path) -> list[Document]:
    fields, body = _parse_front_matter(path.read_text(encoding="utf-8-sig"))
    tags = [t.strip() for t in fields.get("tags", "").split(",") if t.strip()]
    metadata = _metadata(path.name, path.stem, 1, fields.get("categoria", "general"), tags)
    return [Document(page_content=body, metadata=metadata)]


def load_json(path: Path) -> list[Document]:
    """Lista de objetos con documento_id, titulo, categoria, tags y contenido."""
    docs = []
    for entry in json.loads(path.read_text(encoding="utf-8-sig")):
        metadata = _metadata(
            path.name,
            entry["documento_id"],
            1,
            entry.get("categoria", "general"),
            entry.get("tags", []),
        )
        content = f"# {entry['titulo']}\n\n{entry['contenido']}"
        docs.append(Document(page_content=content, metadata=metadata))
    return docs


def load_pdf(path: Path, extra: dict) -> list[Document]:
    """Un Document por página, para conservar el número de página en la metadata."""
    docs = []
    for number, page in enumerate(PdfReader(path).pages, start=1):
        text = (page.extract_text() or "").strip()
        if text:
            metadata = _metadata(
                path.name,
                path.stem,
                number,
                extra.get("categoria", "general"),
                extra.get("tags", []),
            )
            docs.append(Document(page_content=text, metadata=metadata))
    return docs


def load_documents(data_dir: Path = config.DATA_DIR) -> list[Document]:
    pdf_file = data_dir / PDF_METADATA
    pdf_metadata = json.loads(pdf_file.read_text(encoding="utf-8")) if pdf_file.exists() else {}

    docs: list[Document] = []
    for path in sorted(data_dir.iterdir()):
        suffix = path.suffix.lower()
        if suffix == ".md":
            docs += load_markdown(path)
        elif suffix == ".json" and path.name != PDF_METADATA:
            docs += load_json(path)
        elif suffix == ".pdf":
            docs += load_pdf(path, pdf_metadata.get(path.name, {}))
    if not docs:
        raise FileNotFoundError(f"No hay documentos .md, .json o .pdf en {data_dir}")
    return docs


def split_documents(docs: list[Document]) -> list[Document]:
    """Chunking por tokens; cada fragmento recibe un chunk_id estable."""
    splitter = RecursiveCharacterTextSplitter.from_tiktoken_encoder(
        encoding_name="cl100k_base",
        chunk_size=config.CHUNK_SIZE,
        chunk_overlap=config.CHUNK_OVERLAP,
        separators=["\n## ", "\n### ", "\n\n", "\n", ". ", " ", ""],
    )
    chunks = splitter.split_documents(docs)
    counters: dict[tuple[str, int], int] = {}
    for chunk in chunks:
        key = (chunk.metadata["documento_id"], chunk.metadata["page"])
        counters[key] = counters.get(key, 0) + 1
        chunk.metadata["chunk_id"] = f"{key[0]}#p{key[1]}-c{counters[key]}"
    return chunks


def load_chunks(data_dir: Path = config.DATA_DIR) -> list[Document]:
    """Fragmentos usados tanto por la ingesta como por el índice BM25."""
    return split_documents(load_documents(data_dir))


def sync_namespace(index, store, chunks: list[Document]) -> int:
    """Sube los fragmentos (upsert por id) y borra los ids que sobran.

    Repetir la ingesta no duplica vectores. Devuelve cuántos se borraron.
    """
    ids = [chunk.metadata["chunk_id"] for chunk in chunks]
    store.add_documents(chunks, ids=ids)

    current = set(ids)
    stale = [
        vector_id
        for batch in index.list(namespace=config.NAMESPACE)
        for vector_id in batch
        if vector_id not in current
    ]
    for start in range(0, len(stale), 1000):  # límite de ids por borrado
        index.delete(ids=stale[start : start + 1000], namespace=config.NAMESPACE)
    return len(stale)


def wait_for_count(index, expected: int, timeout: float = 60) -> bool:
    """Serverless es eventualmente consistente: espera a que las estadísticas cuadren."""
    deadline = time.monotonic() + timeout
    while True:
        summary = index.describe_index_stats().namespaces.get(config.NAMESPACE)
        if summary and summary.vector_count == expected:
            return True
        if time.monotonic() >= deadline:
            return False
        time.sleep(2)


def ingest(dry_run: bool = False) -> None:
    chunks = load_chunks()
    documents = {c.metadata["documento_id"] for c in chunks}
    print(f"{len(documents)} documentos -> {len(chunks)} fragmentos.")

    if dry_run:
        for chunk in chunks:
            m = chunk.metadata
            print(f"  {m['chunk_id']:<40} {m['source']:<28} {m['categoria']}")
        return

    pc = config.get_pinecone()
    if not pc.has_index(config.INDEX_NAME):
        raise SystemExit(f"No existe el índice '{config.INDEX_NAME}'. Corré: python setup_index.py")
    index = pc.Index(config.INDEX_NAME)
    removed = sync_namespace(index, config.get_vector_store(index), chunks)
    print(
        f"Subidos {len(chunks)} fragmentos a '{config.INDEX_NAME}' "
        f"(namespace '{config.NAMESPACE}'); borrados {removed} obsoletos."
    )
    if wait_for_count(index, len(chunks)):
        print("Verificado: el namespace tiene la cantidad esperada de vectores.")
    else:
        print("Aviso: las estadísticas del índice todavía no se actualizaron; esperá unos segundos.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Ingesta de documentos en Pinecone")
    parser.add_argument("--dry-run", action="store_true", help="fragmentar sin subir nada")
    ingest(dry_run=parser.parse_args().dry_run)
