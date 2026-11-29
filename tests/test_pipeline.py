"""Pruebas sin red ni claves: Pinecone y los embeddings se sustituyen por dobles."""
from types import SimpleNamespace

import pytest
from langchain_core.documents import Document
from langchain_core.embeddings import DeterministicFakeEmbedding
from langchain_core.vectorstores import InMemoryVectorStore

import config
from evaluate import evaluate, load_golden_set, max_precision, precision_at_k, recall_at_k
from ingest import load_chunks, sync_namespace
from rag_system import RAGSystem, build_bm25, tokenize
from setup_index import setup_index


@pytest.fixture(scope="module")
def chunks():
    return load_chunks()


class FakeStore(InMemoryVectorStore):
    """Guarda los argumentos de búsqueda y entiende el filtro con formato de Pinecone."""

    def __init__(self):
        super().__init__(DeterministicFakeEmbedding(size=32))
        self.filters = []

    def similarity_search(self, query, k=4, filter=None, **kwargs):
        self.filters.append(filter)
        predicate = None
        if filter:
            wanted = filter["categoria"]["$eq"]
            predicate = lambda doc: doc.metadata["categoria"] == wanted
        return super().similarity_search(query, k=k, filter=predicate)


def make_rag(chunks):
    store = FakeStore()
    store.add_documents(chunks, ids=[c.metadata["chunk_id"] for c in chunks])
    return RAGSystem(vector_store=store, chunks=chunks), store


# --- Ingesta ---------------------------------------------------------------


def test_los_tres_formatos_se_cargan_con_metadata(chunks):
    sources = {c.metadata["source"].rsplit(".", 1)[1] for c in chunks}
    assert sources == {"md", "json", "pdf"}
    for chunk in chunks:
        assert {"source", "documento_id", "page", "categoria", "tags", "chunk_id"} <= set(
            chunk.metadata
        )
        assert chunk.metadata["tags"]
        assert chunk.metadata["categoria"] != "general"


def test_el_pdf_conserva_el_numero_de_pagina(chunks):
    pages = {c.metadata["page"] for c in chunks if c.metadata["source"].endswith(".pdf")}
    assert pages == {1, 2}


def test_chunk_ids_unicos_ascii_y_estables(chunks):
    ids = [c.metadata["chunk_id"] for c in chunks]
    assert len(ids) == len(set(ids))
    assert all(i.isascii() for i in ids)
    assert ids == [c.metadata["chunk_id"] for c in load_chunks()]


def test_ningun_fragmento_supera_el_tamano(chunks):
    import tiktoken

    encoding = tiktoken.get_encoding("cl100k_base")
    assert max(len(encoding.encode(c.page_content)) for c in chunks) <= config.CHUNK_SIZE


def test_el_golden_set_apunta_a_documentos_existentes(chunks):
    golden = load_golden_set()
    assert len(golden) == 5
    documents = {c.metadata["documento_id"] for c in chunks}
    assert {case["documento_id_esperado"] for case in golden} <= documents


def test_sync_namespace_sube_por_id_y_borra_obsoletos(chunks):
    calls = {}

    class Index:
        def list(self, namespace):
            yield [chunks[0].metadata["chunk_id"], "viejo#p1-c1"]

        def delete(self, ids, namespace):
            calls["deleted"] = (ids, namespace)

    store = SimpleNamespace(add_documents=lambda docs, ids: calls.update(ids=ids))
    assert sync_namespace(Index(), store, chunks) == 1
    assert calls["ids"] == [c.metadata["chunk_id"] for c in chunks]
    assert calls["deleted"] == (["viejo#p1-c1"], config.NAMESPACE)


# --- Setup del índice ------------------------------------------------------


class FakePinecone:
    def __init__(self, existing=None):
        self.existing = existing
        self.created = None

    def has_index(self, name):
        return self.existing is not None

    def describe_index(self, name):
        return self.existing

    def create_index(self, **kwargs):
        self.created = kwargs


def test_setup_crea_el_indice_si_no_existe():
    pc = FakePinecone()
    setup_index(pc)
    assert pc.created["dimension"] == 1536
    assert pc.created["metric"] == "cosine"
    assert pc.created["spec"].region == config.PINECONE_REGION


def test_setup_no_recrea_un_indice_compatible():
    pc = FakePinecone(SimpleNamespace(dimension=1536, metric="cosine"))
    setup_index(pc)
    assert pc.created is None


def test_setup_detecta_dimension_incompatible():
    pc = FakePinecone(SimpleNamespace(dimension=768, metric="cosine"))
    with pytest.raises(SystemExit, match="768"):
        setup_index(pc)


# --- Recuperación ----------------------------------------------------------


def test_tokenize_normaliza_y_conserva_identificadores():
    assert tokenize("¿Cómo usar model_dump()?") == ["model_dump", "model", "dump"]
    assert tokenize("Validación") == ["validacion"]


def test_bm25_encuentra_un_identificador_tecnico(chunks):
    top = build_bm25(chunks, 3).invoke("dependency_overrides")[0]
    assert top.metadata["documento_id"] == "fastapi_dependencias"


def test_bm25_no_devuelve_fragmentos_sin_coincidencias(chunks):
    assert build_bm25(chunks, 5).invoke("zzzzz inexistente") == []


def test_retrieve_devuelve_top5_sin_duplicados(chunks):
    rag, _ = make_rag(chunks)
    results = rag.retrieve("¿Qué es PoolTimeout en httpx?")
    ids = [d.metadata["chunk_id"] for d in results]
    assert len(ids) == 5
    assert len(set(ids)) == 5
    assert "httpx_timeouts" in {d.metadata["documento_id"] for d in results}


def test_el_filtro_por_categoria_se_aplica_a_ambos_buscadores(chunks):
    rag, store = make_rag(chunks)
    results = rag.retrieve("timeout", categoria="http")
    assert results
    assert {d.metadata["categoria"] for d in results} == {"http"}
    assert store.filters == [{"categoria": {"$eq": "http"}}]


def test_categoria_inexistente(chunks):
    rag, _ = make_rag(chunks)
    with pytest.raises(ValueError, match="cocina"):
        rag.retrieve("timeout", categoria="cocina")


# --- Métricas --------------------------------------------------------------


def test_precision_y_recall():
    retrieved = ["a", "b", "a", "c", "d", "e"]
    assert precision_at_k(retrieved, {"a"}, 5) == pytest.approx(0.4)
    assert recall_at_k(retrieved, {"a", "e"}, 5) == pytest.approx(0.5)


def test_precision_divide_por_k_aunque_falten_resultados():
    assert precision_at_k(["a"], {"a"}, 5) == pytest.approx(0.2)


def test_evaluate_promedia_las_preguntas():
    def search(query):
        return [Document(page_content="x", metadata={"documento_id": "a"})]

    golden = [
        {"pregunta": "1", "documento_id_esperado": "a"},
        {"pregunta": "2", "documento_id_esperado": "b"},
    ]
    result = evaluate(search, golden, k=5)
    assert result["recall"] == pytest.approx(0.5)
    assert result["precision"] == pytest.approx(0.1)


def test_precision_maxima():
    docs = [Document(page_content="x", metadata={"documento_id": "a"})] * 2
    golden = [{"pregunta": "1", "documento_id_esperado": "a"}]
    assert max_precision(docs, golden, k=5) == pytest.approx(0.4)
