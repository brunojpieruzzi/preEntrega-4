"""Verifica que el índice Serverless exista y lo crea si hace falta.

Uso:
    python setup_index.py
"""
from pinecone import ServerlessSpec

import config


def check_index(description) -> list[str]:
    """Devuelve las incompatibilidades entre un índice existente y la configuración."""
    problems = []
    if description.dimension != config.EMBEDDING_DIMENSION:
        problems.append(
            f"dimensión {description.dimension}, se esperaba {config.EMBEDDING_DIMENSION}"
        )
    if str(description.metric) != config.METRIC:
        problems.append(f"métrica '{description.metric}', se esperaba '{config.METRIC}'")
    return problems


def setup_index(pc=None) -> None:
    pc = pc or config.get_pinecone()
    name = config.INDEX_NAME

    if pc.has_index(name):
        problems = check_index(pc.describe_index(name))
        if problems:
            raise SystemExit(
                f"El índice '{name}' ya existe pero no es compatible: {'; '.join(problems)}. "
                "Usá otro INDEX_NAME o borrá ese índice desde la consola de Pinecone."
            )
        print(f"El índice '{name}' ya existe y es compatible. No se crea nada.")
        return

    print(
        f"Creando índice Serverless '{name}' "
        f"({config.PINECONE_CLOUD}/{config.PINECONE_REGION}, "
        f"dim={config.EMBEDDING_DIMENSION}, {config.METRIC})..."
    )
    # create_index espera a que el índice quede listo antes de volver.
    pc.create_index(
        name=name,
        dimension=config.EMBEDDING_DIMENSION,
        metric=config.METRIC,
        spec=ServerlessSpec(cloud=config.PINECONE_CLOUD, region=config.PINECONE_REGION),
    )
    print("Índice creado.")


if __name__ == "__main__":
    setup_index()
