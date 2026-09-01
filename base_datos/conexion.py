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


def crear_empresa_y_admin(
    nombre_empresa: str,
    rut_empresa: str | None,
    nombre_admin: str,
    email_admin: str,
    password_hash: str,
) -> dict:
    """
    Crea una empresa nueva junto con su primer usuario (rol admin), en una
    sola transacción — si falla la creación del usuario, no queda una
    empresa huérfana sin usuarios.
    """
    engine = obtener_engine()
    with engine.begin() as conexion:
        existe = conexion.execute(
            text("select 1 from usuarios where email = :email"),
            {"email": email_admin},
        ).first()
        if existe:
            raise ValueError("Ya existe un usuario registrado con ese email.")

        empresa = conexion.execute(
            text(
                "insert into empresas (nombre, rut) values (:nombre, :rut) "
                "returning id"
            ),
            {"nombre": nombre_empresa, "rut": rut_empresa},
        ).mappings().one()

        usuario = conexion.execute(
            text(
                "insert into usuarios (empresa_id, nombre, email, password_hash, rol) "
                "values (:empresa_id, :nombre, :email, :password_hash, 'admin') "
                "returning id, empresa_id, nombre, email, rol"
            ),
            {
                "empresa_id": empresa["id"],
                "nombre": nombre_admin,
                "email": email_admin,
                "password_hash": password_hash,
            },
        ).mappings().one()

    return dict(usuario)


def obtener_usuario_por_email(email: str) -> dict | None:
    """Busca un usuario por email (para login). Devuelve None si no existe."""
    engine = obtener_engine()
    with engine.connect() as conexion:
        fila = conexion.execute(
            text(
                "select id, empresa_id, nombre, email, password_hash, rol "
                "from usuarios where email = :email"
            ),
            {"email": email},
        ).mappings().first()
        return dict(fila) if fila else None
