# Pre-entrega 4: Sistema RAG escalable en la nube con Pinecone

Módulo de recuperación híbrida: ingesta de documentos técnicos en un índice **Pinecone Serverless**, búsqueda combinada **BM25 + vectorial** con `EnsembleRetriever` y evaluación con **Precision@5** y **Recall@5**.

## Estructura

| Archivo | Rol |
|---|---|
| `data/` | Corpus: notas técnicas sobre bibliotecas de Python en Markdown, JSON y PDF |
| `config.py` | Configuración única: modelo de embeddings, dimensión, índice, namespace, chunking |
| `setup_index.py` | Verifica el índice y lo crea en modo Serverless si no existe |
| `ingest.py` | Carga, chunking, embeddings y subida a Pinecone con metadata |
| `rag_system.py` | Clase `RAGSystem`: BM25 + Pinecone fusionados, top-5 |
| `evaluate.py` | Precision@5 y Recall@5 sobre el golden set, con reporte en consola |
| `golden_set.json` | Benchmark de 5 preguntas con su documento fuente |
| `tests/` | Pruebas sin red ni claves |

## Cómo replicar el índice

**Requisitos:** Python **3.10 a 3.13** (`langchain-pinecone` todavía no admite 3.14), una cuenta de [Pinecone](https://app.pinecone.io) (alcanza el plan gratuito) y una clave de OpenAI.

1. Crear el entorno e instalar dependencias (PowerShell):

   ```powershell
   py -3.12 -m venv .venv
   .venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```

   Con [uv](https://docs.astral.sh/uv/): `uv venv --python 3.12` y `uv pip install -r requirements.txt`.

2. Configurar las claves (el archivo `.env` no se sube al repositorio):

   ```powershell
   copy .env.example .env
   # editar .env: PINECONE_API_KEY, OPENAI_API_KEY e INDEX_NAME
   ```

3. Crear el índice Serverless (dimensión 1536, métrica coseno, `aws` / `us-east-1`):

   ```powershell
   python setup_index.py
   ```

4. Subir los documentos:

   ```powershell
   python ingest.py
   ```

5. Consultar:

   ```powershell
   python rag_system.py "¿Cómo configuro un timeout en httpx?"
   python rag_system.py "fixtures compartidas" --categoria testing
   ```

6. Evaluar:

   ```powershell
   python evaluate.py
   ```

Sin claves se puede revisar el chunking (`python ingest.py --dry-run`), medir la línea base léxica (`python evaluate.py --solo-bm25`) y correr las pruebas (`pytest`). La primera ejecución descarga el tokenizador de `tiktoken`.

### Uso desde código

```python
from rag_system import RAGSystem

documentos = RAGSystem().retrieve("¿Qué es PoolTimeout?")  # top-5
```

## Diseño

### Ingesta y metadata

- **Chunking:** `RecursiveCharacterTextSplitter` medido en tokens (`cl100k_base`), `chunk_size=600` y `chunk_overlap=80`, cortando primero por encabezados y párrafos. El corpus produce 11 documentos y 20 fragmentos.
- **Metadata por vector:** `text` (el contenido original, así no hace falta otra base de datos), `source`, `documento_id`, `page`, `categoria`, `tags` y `chunk_id`.
- **Página:** en los PDF es la página real; en Markdown y JSON es 1.
- **Categorías y etiquetas:** en Markdown salen del encabezado `categoria:` / `tags:`; en JSON, de cada objeto; en PDF, de `data/metadata_pdf.json`.
- **Namespace:** todo se guarda en `docs-tecnicos`, aislado de otros datos del mismo índice.
- **Idempotencia:** el id de cada vector es su `chunk_id`. Repetir la ingesta actualiza sin duplicar y borra del namespace los ids que ya no existen.
- **Dimensiones:** modelo y dimensión se definen juntos en `config.py`; `setup_index.py` se detiene si el índice existente tiene otra dimensión o métrica.

### Recuperador híbrido

- Cada buscador aporta hasta 10 candidatos y `EnsembleRetriever` los fusiona con **Reciprocal Rank Fusion** (pesos 0,5 / 0,5). Se devuelven los 5 mejores.
- `id_key="chunk_id"`: un fragmento encontrado por ambos suma puntaje en lugar de aparecer dos veces.
- El tokenizador de BM25 quita acentos y palabras vacías en español y conserva identificadores (`model_dump` y también `model`, `dump`).
- BM25 descarta los fragmentos con puntaje 0, para que no entren en la fusión sin compartir ninguna palabra. Por eso, usado solo, puede devolver menos de 5.
- `--categoria` aplica el mismo filtro de metadata en ambos buscadores.
- El índice BM25 vive en memoria y se construye desde `data/` con la misma función que usa la ingesta. Si cambian los documentos hay que volver a correr `python ingest.py`. Para un corpus grande convendría un índice léxico persistente.
- `BM25Retriever` viene de `langchain-community`, que avisa que dejará de mantenerse; el aviso no afecta el funcionamiento.

## Evaluación

El golden set tiene 5 preguntas con un documento esperado cada una:

```json
{"pregunta": "¿Qué diferencia hay entre ConnectTimeout, ReadTimeout y PoolTimeout?",
 "documento_id_esperado": "httpx_timeouts"}
```

- **Recall@5:** proporción de documentos esperados presentes entre los 5 recuperados (1 o 0 por pregunta).
- **Precision@5:** fragmentos del documento esperado dividido 5.

Como cada documento esperado se divide en 2 fragmentos, **la Precision@5 máxima posible es 0,40**: un 0,40 significa que se recuperaron todos los fragmentos útiles.

### Resultados

| Buscador | Recall@5 | Precision@5 |
|---|---|---|
| BM25 | 1,00 | 0,36 |
| Vectorial | 1,00 | 0,40 |
| Híbrido | 1,00 | 0,40 |

Resultado de `python evaluate.py` contra Pinecone Serverless con embeddings `text-embedding-3-small`.

- Los tres buscadores incluyen el documento correcto en el top-5 en las 5 preguntas.
- El híbrido y el vectorial alcanzan la precisión máxima posible. BM25 queda en 0,36 porque en la pregunta sobre cancelar operaciones concurrentes recupera solo uno de los dos fragmentos de `asyncio_tareas`; la parte semántica aporta el otro.
- En este benchmark el híbrido no supera al vectorial solo: con 20 fragmentos y 5 preguntas las métricas llegan al techo. Para medir esa diferencia harían falta un corpus más grande y preguntas más difíciles.

## Variables de entorno

| Variable | Obligatoria | Por defecto |
|---|---|---|
| `PINECONE_API_KEY` | Sí | — |
| `OPENAI_API_KEY` | Sí | — |
| `INDEX_NAME` | No | `preentrega4-rag` |
| `PINECONE_NAMESPACE` | No | `docs-tecnicos` |
| `PINECONE_CLOUD` | No | `aws` |
| `PINECONE_REGION` | No | `us-east-1` |
