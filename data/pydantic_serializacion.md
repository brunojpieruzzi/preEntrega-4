---
categoria: validacion
tags: pydantic, model_dump, alias, JSON, settings
---
# Pydantic v2: serialización, alias y configuración

Serializar es el camino inverso de validar: convertir una instancia en estructuras simples o en texto.

## model_dump y model_dump_json

`model_dump()` devuelve un diccionario. De forma predeterminada conserva objetos de Python, como `datetime` o `UUID`. Con `model_dump(mode="json")` el diccionario contiene únicamente tipos compatibles con JSON. `model_dump_json()` genera directamente la cadena JSON.

Los argumentos más usados para recortar la salida son:

- `include` y `exclude`: seleccionan campos.
- `exclude_none=True`: omite los campos con valor `None`.
- `exclude_unset=True`: omite los campos que no se enviaron al crear la instancia. Es la opción adecuada para actualizaciones parciales (PATCH), porque distingue entre "no vino" y "vino con su valor por defecto".
- `exclude_defaults=True`: omite los que coinciden con el valor por defecto.

En Pydantic v1 estos métodos se llamaban `dict()` y `json()`. Siguen existiendo en v2 como alias obsoletos que emiten una advertencia.

## Alias

Un alias permite que el nombre externo difiera del nombre del atributo:

```python
from pydantic import BaseModel, ConfigDict, Field

class Producto(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    precio_unitario: float = Field(alias="unitPrice")
```

Al validar se espera `unitPrice`; con `populate_by_name=True` también se acepta `precio_unitario`. Para que la salida use los alias hay que pedirlo: `model_dump(by_alias=True)`. Si todo el modelo sigue una convención, `alias_generator` los produce automáticamente, por ejemplo con `to_camel`.

## Serializadores personalizados

`field_serializer` define cómo se escribe un campo:

```python
from datetime import date
from pydantic import field_serializer

class Factura(BaseModel):
    emitida: date

    @field_serializer("emitida")
    def formato_local(self, valor: date) -> str:
        return valor.strftime("%d/%m/%Y")
```

Los valores calculados se exponen con `computed_field` sobre una propiedad, y aparecen en la salida como cualquier otro campo.

## Datos sensibles

El tipo `SecretStr` oculta su contenido al imprimir el modelo o serializarlo: se muestra como asteriscos. El valor real se obtiene con `get_secret_value()`.

## Modelos desde objetos

Para construir un modelo a partir de un objeto con atributos, como una fila de un ORM, se activa `ConfigDict(from_attributes=True)` y se usa `model_validate(objeto)`. Esta opción reemplaza al antiguo `orm_mode`.

## Configuración desde variables de entorno

La clase `BaseSettings` dejó de formar parte del paquete principal: en v2 vive en `pydantic-settings`. Cada campo se completa desde la variable de entorno del mismo nombre, y `SettingsConfigDict(env_file=".env", env_prefix="APP_")` permite leer un archivo `.env` y exigir un prefijo.

## Esquema JSON

`model_json_schema()` devuelve la descripción del modelo en formato JSON Schema. FastAPI lo usa para generar la documentación OpenAPI, y las bibliotecas de modelos de lenguaje lo usan para pedir salidas estructuradas.
