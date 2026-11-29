---
categoria: validacion
tags: pydantic, BaseModel, validators, tipos
---
# Pydantic v2: validación de datos

Pydantic valida y convierte datos de entrada a partir de las anotaciones de tipos. El punto de partida es heredar de `BaseModel`.

```python
from pydantic import BaseModel, Field

class Pedido(BaseModel):
    cliente: str = Field(min_length=1)
    unidades: int = Field(gt=0, le=1000)
    notas: str | None = None
```

Un campo sin valor por defecto es obligatorio. Escribir `str | None` solo indica que se admite `None`; para que el campo sea opcional además hay que asignarle un valor por defecto.

## Modo laxo y modo estricto

Por defecto Pydantic trabaja en modo laxo: la cadena `"5"` se convierte en el entero `5`. Si esa conversión no es aceptable, se puede activar el modo estricto con `model_config = ConfigDict(strict=True)`, por campo con `Field(strict=True)`, o en una llamada con `model_validate(datos, strict=True)`.

## Errores de validación

Cuando los datos no cumplen el esquema se lanza `ValidationError`. El método `errors()` devuelve una lista con una entrada por problema, que incluye `loc` (la ruta del campo), `type` (un código estable) y `msg` (el mensaje legible). Pydantic informa todos los errores encontrados, no solo el primero.

## Validadores personalizados

El decorador `field_validator` agrega reglas sobre un campo:

```python
from pydantic import field_validator

class Usuario(BaseModel):
    email: str

    @field_validator("email")
    @classmethod
    def normalizar(cls, valor: str) -> str:
        if "@" not in valor:
            raise ValueError("falta la arroba")
        return valor.strip().lower()
```

El modo por defecto es `after`: la función recibe el valor ya convertido al tipo declarado. Con `mode="before"` recibe el dato crudo, lo que sirve para aceptar formatos alternativos.

Para reglas que involucran varios campos se usa `model_validator(mode="after")`, que recibe la instancia completa y debe devolverla:

```python
from pydantic import model_validator

class Rango(BaseModel):
    desde: int
    hasta: int

    @model_validator(mode="after")
    def en_orden(self):
        if self.hasta < self.desde:
            raise ValueError("hasta debe ser mayor o igual que desde")
        return self
```

## Campos desconocidos

Por defecto los campos que no están en el modelo se ignoran en silencio. La opción `extra` de `ConfigDict` cambia ese comportamiento: `"forbid"` produce un error y `"allow"` los conserva.

## Validar sin definir un modelo

`TypeAdapter` permite validar cualquier tipo, por ejemplo una lista:

```python
from pydantic import TypeAdapter

enteros = TypeAdapter(list[int]).validate_python(["1", 2, "3"])
```

## Métodos de entrada

`model_validate()` recibe un diccionario u objeto y `model_validate_json()` recibe texto JSON; este último suele ser más rápido que decodificar primero con el módulo `json`. En cambio, `model_construct()` crea una instancia **sin validar**, así que solo debe usarse con datos ya confiables.
