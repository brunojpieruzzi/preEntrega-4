---
categoria: http
tags: httpx, timeout, reintentos, errores
---
# httpx: timeouts, reintentos y manejo de errores

Una petición de red puede quedar colgada indefinidamente si nadie le pone un límite. Por eso `httpx` aplica timeouts por defecto: **5 segundos de inactividad**.

## Los cuatro tipos de timeout

`httpx` distingue cuatro etapas, cada una con su propia excepción:

| Parámetro | Qué limita | Excepción |
|---|---|---|
| `connect` | Establecer la conexión con el servidor | `httpx.ConnectTimeout` |
| `read` | Esperar el siguiente bloque de datos de la respuesta | `httpx.ReadTimeout` |
| `write` | Enviar un bloque de datos de la petición | `httpx.WriteTimeout` |
| `pool` | Obtener una conexión libre del pool | `httpx.PoolTimeout` |

Todas heredan de `httpx.TimeoutException`. Los valores no son un límite total de la petición: `read` mide el tiempo máximo sin recibir datos, así que una descarga grande y lenta pero constante no lo dispara.

## Cómo configurarlos

Se puede dar un único número, que se aplica a las cuatro etapas, o un objeto `httpx.Timeout` con valores distintos:

```python
timeout = httpx.Timeout(10.0, connect=3.0, read=30.0)

with httpx.Client(timeout=timeout) as client:
    client.get("https://api.ejemplo.com/reporte")
    client.get("https://api.ejemplo.com/salud", timeout=2.0)
```

En este ejemplo `write` y `pool` quedan en 10 segundos, la conexión en 3 y la lectura en 30. La segunda petición reemplaza la configuración del cliente. Para desactivar los límites se usa `timeout=None`, algo que solo tiene sentido en procesos supervisados por otro mecanismo.

Si se necesita un tope para la operación completa en código asíncrono, se puede envolver la llamada con `asyncio.timeout()`.

## Jerarquía de excepciones

La clase base es `httpx.HTTPError`. De ella derivan dos ramas:

- `httpx.RequestError`: algo falló antes de tener una respuesta (DNS, conexión rechazada, timeout, error de protocolo).
- `httpx.HTTPStatusError`: hubo respuesta, pero con estado de error, y se llamó a `raise_for_status()`.

```python
try:
    respuesta = client.get(url)
    respuesta.raise_for_status()
except httpx.RequestError as error:
    log.warning("No se pudo contactar a %s: %s", error.request.url, error)
except httpx.HTTPStatusError as error:
    log.warning("Estado %s desde %s", error.response.status_code, error.request.url)
```

## Reintentos

El transporte estándar permite reintentar **solo los fallos de conexión**:

```python
transporte = httpx.HTTPTransport(retries=3)
client = httpx.Client(transport=transporte)
```

Ese parámetro cubre `ConnectError` y `ConnectTimeout`. No reintenta lecturas fallidas ni respuestas 500 o 429. Para esos casos hace falta lógica propia o una biblioteca como `tenacity`, aplicando espera exponencial con un componente aleatorio (jitter) y respetando la cabecera `Retry-After` cuando el servidor la envía.

Antes de reintentar conviene revisar si la operación es idempotente. Repetir un `GET` es seguro; repetir un `POST` que crea un pago puede duplicarlo, salvo que la API ofrezca una clave de idempotencia.
