---
categoria: observabilidad
tags: logging, handlers, formatters, dictConfig
---
# logging: configuración de registros en Python

El módulo estándar `logging` separa quién genera un mensaje de dónde termina escrito.

## Piezas principales

- **Logger:** el objeto con el que se emiten mensajes.
- **Handler:** el destino (consola, archivo, red).
- **Formatter:** el formato del texto final.
- **Filter:** criterio adicional para descartar o enriquecer registros.

Cada módulo debe obtener su propio logger con `logging.getLogger(__name__)`. Los nombres con puntos forman una jerarquía: `app.pagos` es hijo de `app`.

## Niveles

En orden creciente: `DEBUG` (10), `INFO` (20), `WARNING` (30), `ERROR` (40) y `CRITICAL` (50). El nivel efectivo por defecto es `WARNING`, por eso los mensajes `info` no aparecen hasta que se configura algo. Un registro debe superar el nivel del logger y también el de cada handler.

## Configuración rápida

`logging.basicConfig()` prepara el logger raíz. Solo tiene efecto si el raíz todavía no tiene handlers; con `force=True` reemplaza los existentes.

```python
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
```

## dictConfig

Para proyectos reales se describe todo en un diccionario con `logging.config.dictConfig()`:

```python
dictConfig({
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"simple": {"format": "%(levelname)s %(name)s %(message)s"}},
    "handlers": {"consola": {"class": "logging.StreamHandler", "formatter": "simple"}},
    "root": {"level": "INFO", "handlers": ["consola"]},
})
```

`disable_existing_loggers` vale `True` por defecto, lo que silencia loggers creados antes de la configuración. Es una causa frecuente de mensajes que "desaparecen".

## Propagación y duplicados

Un registro sube por la jerarquía hasta el raíz. Si un logger hijo tiene su propio handler y además el raíz tiene otro, el mensaje se imprime dos veces. Se evita configurando handlers en un solo lugar o poniendo `propagate = False`.

## Rotación de archivos

`RotatingFileHandler` abre un archivo nuevo cuando se alcanza `maxBytes` y conserva `backupCount` copias. `TimedRotatingFileHandler` rota según el tiempo, por ejemplo cada medianoche.

## Buenas prácticas

Pasar los argumentos separados, `logger.info("pedido %s creado", pedido_id)`, retrasa el formateo hasta saber que el mensaje se va a emitir. Dentro de un bloque `except`, `logger.exception()` registra en nivel `ERROR` e incluye el traceback.

Una biblioteca no debe configurar el logging de la aplicación que la usa; como mucho agrega un `NullHandler` a su logger principal. Nunca se deben registrar contraseñas, tokens ni datos personales.

Para añadir contexto, como un identificador de petición, se puede usar el parámetro `extra`, un `LoggerAdapter` o un filtro que lea una variable de `contextvars`.
