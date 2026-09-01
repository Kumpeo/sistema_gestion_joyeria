"""
Conexión a PostgreSQL (alojado en Supabase) vía SQLAlchemy.

Lee la cadena de conexión desde la variable de entorno DATABASE_URL
(configurada en Render, no en este repositorio). El motor se crea de
forma perezosa: si DATABASE_URL no está definida, el error solo aparece
al intentar usar la base de datos, no al arrancar la aplicación.
"""

import os
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

_engine: Engine | None = None


def obtener_engine() -> Engine:
    """Crea (una sola vez) y devuelve el engine de SQLAlchemy."""
    global _engine
    if _engine is None:
        database_url = os.environ.get("DATABASE_URL")
        if not database_url:
            raise RuntimeError(
                "Falta la variable de entorno DATABASE_URL. "
                "En Render: Environment -> Add variable -> DATABASE_URL "
                "(connection string de Supabase, Settings -> Connect -> Direct connection)."
            )
        _engine = create_engine(database_url, pool_pre_ping=True)
    return _engine


def contar_empresas() -> int:
    """Consulta simple para verificar que la conexión a Supabase funciona de punta a punta."""
    engine = obtener_engine()
    with engine.connect() as conexion:
        resultado = conexion.execute(text("select count(*) from empresas"))
        return resultado.scalar_one()
