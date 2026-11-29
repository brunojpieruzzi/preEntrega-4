---
categoria: concurrencia
tags: asyncio, TaskGroup, cancelacion, semaforo
---
# asyncio: tareas, concurrencia y cancelación

`asyncio` ejecuta muchas operaciones de entrada y salida en un solo hilo. Una corrutina cede el control en cada `await`, y el bucle de eventos aprovecha ese momento para avanzar otras.

## Corrutinas y tareas

Llamar a una función `async def` no la ejecuta: devuelve un objeto corrutina. El programa principal se lanza con `asyncio.run(main())`.

Esperar corrutinas una detrás de otra es secuencial. Para que avancen a la vez hay que convertirlas en tareas con `asyncio.create_task()`. Conviene guardar una referencia a cada tarea, porque el bucle solo mantiene referencias débiles y una tarea sin dueño puede ser recolectada antes de terminar.

## gather

`asyncio.gather()` recibe varias corrutinas y devuelve sus resultados en el mismo orden en que se pasaron. Si una falla, la excepción se propaga de inmediato, pero las demás **no se cancelan**. Con `return_exceptions=True` los errores se devuelven como elementos de la lista.

## TaskGroup

Desde Python 3.11 existe `asyncio.TaskGroup`, que ofrece concurrencia estructurada:

```python
async with asyncio.TaskGroup() as grupo:
    perfil = grupo.create_task(traer_perfil())
    pedidos = grupo.create_task(traer_pedidos())

print(perfil.result(), pedidos.result())
```

Al salir del bloque todas las tareas terminaron. Si una falla, el grupo cancela las restantes y lanza un `ExceptionGroup`, que se maneja con la sintaxis `except*`.

## Límites de tiempo

`asyncio.timeout()` acota un bloque completo y `asyncio.wait_for()` acota una sola espera. En ambos casos, al vencer el plazo se cancela el trabajo y se lanza `TimeoutError`.

## Cancelación

Cancelar una tarea con `task.cancel()` provoca `asyncio.CancelledError` en su próximo `await`. Si se captura para limpiar recursos, hay que volver a lanzarla; tragarse la excepción rompe `TaskGroup` y los timeouts. Lo recomendable es poner la limpieza en un bloque `finally`.

## Limitar la concurrencia

Lanzar miles de peticiones a la vez puede saturar un servidor. Un `asyncio.Semaphore` fija cuántas se ejecutan simultáneamente:

```python
semaforo = asyncio.Semaphore(10)

async def descargar(url):
    async with semaforo:
        return await client.get(url)
```

## Código bloqueante

Una llamada bloqueante, como `time.sleep()` o la lectura síncrona de un archivo grande, congela todas las tareas. `asyncio.to_thread()` la envía a un hilo y permite esperarla sin detener el bucle. Para cálculos intensivos de CPU es preferible un `ProcessPoolExecutor` con `loop.run_in_executor()`.

Al ejecutar con `debug=True` en `asyncio.run`, el bucle avisa cuando un paso tarda demasiado, lo que ayuda a localizar bloqueos.

## Colas

`asyncio.Queue` coordina productores y consumidores. El método `join()` espera a que cada elemento haya sido marcado con `task_done()`, y el parámetro `maxsize` aplica contrapresión: el productor se detiene cuando la cola está llena.
