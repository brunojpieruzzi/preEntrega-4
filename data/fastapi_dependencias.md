---
categoria: web
tags: fastapi, Depends, inyeccion de dependencias, lifespan
---
# FastAPI: inyección de dependencias y ciclo de vida

El sistema de dependencias de FastAPI permite declarar qué necesita un endpoint y dejar que el framework se lo entregue. Sirve para compartir lógica, abrir sesiones de base de datos o comprobar permisos.

## Declarar una dependencia

Una dependencia es cualquier invocable. Se declara con `Depends`, preferentemente dentro de `Annotated`:

```python
from typing import Annotated
from fastapi import Depends, FastAPI

app = FastAPI()

def paginacion(desde: int = 0, limite: int = 20) -> dict:
    return {"desde": desde, "limite": min(limite, 100)}

Paginacion = Annotated[dict, Depends(paginacion)]

@app.get("/pedidos")
def listar(pagina: Paginacion):
    return pagina
```

Los parámetros de la dependencia se interpretan igual que los de un endpoint: aquí `desde` y `limite` son parámetros de consulta y aparecen en la documentación automática.

## Dependencias con yield

Cuando hay que liberar un recurso, la dependencia usa `yield`. Lo anterior al `yield` se ejecuta antes del endpoint y lo posterior sirve de limpieza:

```python
def sesion():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
```

## Subdependencias y caché

Una dependencia puede depender de otras, formando un árbol. Si la misma dependencia aparece varias veces en una petición, FastAPI la ejecuta una sola vez y reutiliza el resultado. Para forzar una nueva ejecución se indica `Depends(funcion, use_cache=False)`.

## Dependencias globales

Cuando solo interesa el efecto, como validar un token, se pasa la lista `dependencies` al decorador, a un `APIRouter` o a la aplicación:

```python
router = APIRouter(prefix="/admin", dependencies=[Depends(exigir_admin)])
```

Una dependencia puede cortar la petición lanzando `HTTPException`, por ejemplo con estado 401 o 403.

## Reemplazo en pruebas

El diccionario `app.dependency_overrides` sustituye una dependencia por otra sin tocar el código de producción:

```python
app.dependency_overrides[sesion] = sesion_de_prueba
```

Al terminar la prueba hay que vaciarlo con `app.dependency_overrides.clear()` para que no afecte a las siguientes.

## Funciones síncronas y asíncronas

Los endpoints y dependencias declarados con `async def` corren en el bucle de eventos. Los declarados con `def` se ejecutan en un grupo de hilos, de modo que una llamada bloqueante no detiene al servidor. El error habitual es hacer trabajo bloqueante, como `time.sleep` o un cliente de base de datos síncrono, dentro de una función `async def`.

## Ciclo de vida de la aplicación

Los recursos que viven tanto como el proceso, como un cliente HTTP o un modelo cargado en memoria, se crean con un administrador de contexto `lifespan`:

```python
@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.http = httpx.AsyncClient()
    yield
    await app.state.http.aclose()

app = FastAPI(lifespan=lifespan)
```

Este mecanismo reemplaza a los eventos `startup` y `shutdown`, que están obsoletos.
