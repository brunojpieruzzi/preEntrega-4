---
categoria: testing
tags: pytest, fixtures, conftest, parametrize, monkeypatch
---
# pytest: fixtures, parametrización y utilidades

pytest descubre archivos `test_*.py` o `*_test.py` y ejecuta las funciones cuyo nombre empieza por `test_`. Las comprobaciones se escriben con `assert` común; pytest reescribe la expresión para mostrar los valores cuando falla.

## Fixtures

Una fixture prepara algo que la prueba necesita. Se declara con un decorador y se solicita poniendo su nombre como parámetro:

```python
import pytest

@pytest.fixture
def carrito():
    return {"items": []}

def test_carrito_vacio(carrito):
    assert carrito["items"] == []
```

Las fixtures pueden pedir otras fixtures. La limpieza se resuelve con `yield`: el código posterior se ejecuta al terminar, aunque la prueba falle.

```python
@pytest.fixture
def base_de_datos():
    db = crear_base()
    yield db
    db.borrar()
```

## Alcance

El argumento `scope` determina cada cuánto se vuelve a crear la fixture: `function` (valor por defecto), `class`, `module`, `package` o `session`. Un recurso caro, como un contenedor, suele usar `session`. Una fixture de alcance amplio no puede depender de otra más estrecha; pytest lo señala con `ScopeMismatch`.

Con `autouse=True` la fixture se aplica a todas las pruebas de su ámbito sin necesidad de pedirla.

## conftest.py

Las fixtures definidas en un archivo `conftest.py` quedan disponibles para todas las pruebas de ese directorio y sus subdirectorios, sin importarlas. Es el lugar habitual para las fixtures compartidas.

## Parametrización

`pytest.mark.parametrize` ejecuta la misma prueba con distintos datos:

```python
@pytest.mark.parametrize("entrada,esperado", [("2+2", 4), ("3*3", 9)])
def test_calculo(entrada, esperado):
    assert calcular(entrada) == esperado
```

Cada combinación se informa por separado, así se ve exactamente cuál falló.

## Excepciones y decimales

`pytest.raises` verifica que un bloque lance un error, y su argumento `match` comprueba el mensaje con una expresión regular. Para comparar números en coma flotante se usa `pytest.approx`.

## Fixtures incorporadas

- `tmp_path`: un directorio temporal único por prueba, como objeto `Path`.
- `monkeypatch`: modifica atributos, diccionarios o variables de entorno y los restaura al final. Ejemplo: `monkeypatch.setenv("API_KEY", "falsa")`.
- `capsys`: captura lo escrito en la salida estándar.
- `caplog`: captura los registros del módulo `logging`.

## Marcas y selección

Se pueden omitir pruebas con `skip` y `skipif`, o declarar un fallo conocido con `xfail`. Las marcas propias conviene registrarlas en la configuración, y la opción `--strict-markers` convierte en error cualquier marca no registrada.

Para ejecutar un subconjunto se usa `-k expresion`, que filtra por nombre, o `-m marca`. La opción `-x` detiene la ejecución en el primer fallo y `--lf` repite solo las que fallaron la vez anterior.
