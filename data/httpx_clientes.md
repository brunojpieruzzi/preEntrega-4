---
categoria: http
tags: httpx, client, connection pooling, async
---
# httpx: clientes y reutilización de conexiones

`httpx` es una biblioteca de Python para hacer peticiones HTTP, con una interfaz muy parecida a la de `requests` y soporte tanto síncrono como asíncrono.

## Funciones de módulo frente a un cliente

Las funciones de módulo, como `httpx.get()` o `httpx.post()`, son cómodas para scripts cortos. Cada llamada crea un cliente temporal, abre una conexión nueva y la cierra al terminar. Eso significa repetir la resolución DNS, el apretón de manos TCP y la negociación TLS en cada petición.

Cuando se hacen varias peticiones conviene usar `httpx.Client`. El cliente mantiene un grupo de conexiones (connection pool): si dos peticiones van al mismo host, la segunda reutiliza la conexión ya abierta. El resultado es menor latencia y menos consumo de recursos en ambos extremos.

```python
import httpx

with httpx.Client(base_url="https://api.ejemplo.com", headers={"X-App": "demo"}) as client:
    usuarios = client.get("/usuarios")
    pedidos = client.get("/pedidos", params={"estado": "abierto"})
```

El bloque `with` garantiza que las conexiones se cierren. Si no se puede usar un administrador de contexto, hay que llamar a `client.close()` explícitamente.

## Configuración compartida

El constructor del cliente acepta opciones que se aplican a todas las peticiones: `base_url`, `headers`, `params`, `cookies`, `auth`, `timeout` y `follow_redirects`. Los valores pasados en una petición concreta se combinan con los del cliente; en el caso de cabeceras y parámetros se fusionan, y para `auth` o `timeout` prevalece el de la petición.

A diferencia de `requests`, `httpx` no sigue redirecciones por defecto. Para seguirlas hay que indicar `follow_redirects=True`.

## Límites del pool

El tamaño del grupo se controla con `httpx.Limits`:

```python
limites = httpx.Limits(max_connections=100, max_keepalive_connections=20)
client = httpx.Client(limits=limites)
```

`max_connections` es el total de conexiones simultáneas permitidas y `max_keepalive_connections` cuántas se conservan abiertas en reposo. Si todas las conexiones están ocupadas, las peticiones nuevas esperan; si la espera supera el tiempo configurado se lanza `httpx.PoolTimeout`.

## Uso asíncrono

Para código con `asyncio` existe `httpx.AsyncClient`, que se usa con `async with` y cuyas peticiones se esperan con `await`. Es importante crear un solo cliente y compartirlo entre tareas, en lugar de instanciar uno dentro de cada corrutina, porque de lo contrario se pierde el beneficio del pool.

```python
async with httpx.AsyncClient() as client:
    respuestas = await asyncio.gather(*(client.get(url) for url in urls))
```

## Estado de las respuestas

Una respuesta con código 4xx o 5xx no lanza ninguna excepción por sí sola. El método `raise_for_status()` convierte esos códigos en `httpx.HTTPStatusError`, que incluye tanto la petición como la respuesta para poder registrar el detalle del fallo.

## HTTP/2

El soporte de HTTP/2 es opcional. Se instala con el extra `httpx[http2]` y se activa con `httpx.Client(http2=True)`. Con HTTP/2 varias peticiones pueden compartir una misma conexión de forma multiplexada.
