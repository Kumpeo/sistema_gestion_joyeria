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
from sqlalchemy.exc import IntegrityError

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

        _sembrar_catalogo_por_defecto(conexion, empresa["id"])

    return dict(usuario)


def obtener_usuario_por_email(email: str) -> dict | None:
    """Busca un usuario por email (para login), con el estado activo de su empresa.
    Devuelve None si no existe."""
    engine = obtener_engine()
    with engine.connect() as conexion:
        fila = conexion.execute(
            text(
                "select u.id, u.empresa_id, u.nombre, u.email, u.password_hash, u.rol, "
                "e.activo as empresa_activa "
                "from usuarios u join empresas e on e.id = u.empresa_id "
                "where u.email = :email"
            ),
            {"email": email},
        ).mappings().first()
        return dict(fila) if fila else None


def obtener_usuario_por_id(usuario_id: str) -> dict | None:
    """Usuario por id, con el estado activo de su empresa (para validar tokens)."""
    engine = obtener_engine()
    with engine.connect() as conexion:
        fila = conexion.execute(
            text(
                "select u.id, u.empresa_id, u.nombre, u.email, u.password_hash, u.rol, "
                "e.activo as empresa_activa "
                "from usuarios u join empresas e on e.id = u.empresa_id "
                "where u.id = :usuario_id"
            ),
            {"usuario_id": usuario_id},
        ).mappings().first()
        return dict(fila) if fila else None


# ============================================================
# Admin central: cuenta separada de las empresas, crea y administra
# las cuentas de cada artesano (empresa).
# ============================================================


def contar_administradores_centrales() -> int:
    engine = obtener_engine()
    with engine.connect() as conexion:
        return conexion.execute(text("select count(*) from administradores_centrales")).scalar_one()


def crear_administrador_central(nombre: str, email: str, password_hash: str) -> dict:
    """Solo debe usarse para el arranque inicial (la ruta que la llama chequea que
    no exista ninguno todavía)."""
    engine = obtener_engine()
    with engine.begin() as conexion:
        fila = conexion.execute(
            text(
                "insert into administradores_centrales (nombre, email, password_hash) "
                "values (:nombre, :email, :password_hash) "
                "returning id, nombre, email"
            ),
            {"nombre": nombre, "email": email, "password_hash": password_hash},
        ).mappings().one()
    return {**dict(fila), "id": str(fila["id"])}


def obtener_administrador_central_por_email(email: str) -> dict | None:
    engine = obtener_engine()
    with engine.connect() as conexion:
        fila = conexion.execute(
            text(
                "select id, nombre, email, password_hash from administradores_centrales "
                "where email = :email"
            ),
            {"email": email},
        ).mappings().first()
        return dict(fila) if fila else None


def listar_artesanos() -> list[dict]:
    """Todas las empresas (artesanos), con los datos de su usuario admin."""
    engine = obtener_engine()
    with engine.connect() as conexion:
        filas = conexion.execute(
            text(
                "select e.id, e.nombre, e.rut, e.activo, e.creado_en, "
                "u.id as usuario_admin_id, u.nombre as nombre_admin, u.email as email_admin "
                "from empresas e "
                "left join usuarios u on u.empresa_id = e.id and u.rol = 'admin' "
                "order by e.creado_en desc"
            )
        ).mappings().all()
        return [
            {
                "id": str(fila["id"]),
                "nombre": fila["nombre"],
                "rut": fila["rut"],
                "activo": fila["activo"],
                "creado_en": fila["creado_en"],
                "usuario_admin_id": str(fila["usuario_admin_id"]) if fila["usuario_admin_id"] else None,
                "nombre_admin": fila["nombre_admin"],
                "email_admin": fila["email_admin"],
            }
            for fila in filas
        ]


def actualizar_estado_empresa(empresa_id: str, activo: bool) -> bool:
    engine = obtener_engine()
    with engine.begin() as conexion:
        resultado = conexion.execute(
            text("update empresas set activo = :activo where id = :empresa_id"),
            {"empresa_id": empresa_id, "activo": activo},
        )
        return resultado.rowcount > 0


def actualizar_datos_empresa(empresa_id: str, nombre: str, rut: str | None) -> bool:
    engine = obtener_engine()
    with engine.begin() as conexion:
        resultado = conexion.execute(
            text("update empresas set nombre = :nombre, rut = :rut where id = :empresa_id"),
            {"empresa_id": empresa_id, "nombre": nombre, "rut": rut},
        )
        return resultado.rowcount > 0


def obtener_empresa_por_id(empresa_id: str) -> dict | None:
    """Datos propios de la empresa (nombre, RUT, logo) — para que su propio
    admin los vea en la pestaña 'Mi negocio', sin pasar por el admin central."""
    engine = obtener_engine()
    with engine.connect() as conexion:
        fila = conexion.execute(
            text("select id, nombre, rut, logo_url from empresas where id = :empresa_id"),
            {"empresa_id": empresa_id},
        ).mappings().first()
        if not fila:
            return None
        return {**dict(fila), "id": str(fila["id"])}


def actualizar_logo_empresa(empresa_id: str, logo_url: str | None) -> None:
    engine = obtener_engine()
    with engine.begin() as conexion:
        conexion.execute(
            text("update empresas set logo_url = :logo_url where id = :empresa_id"),
            {"empresa_id": empresa_id, "logo_url": logo_url},
        )


def actualizar_password_usuario(usuario_id: str, password_hash: str) -> bool:
    engine = obtener_engine()
    with engine.begin() as conexion:
        resultado = conexion.execute(
            text("update usuarios set password_hash = :password_hash where id = :usuario_id"),
            {"usuario_id": usuario_id, "password_hash": password_hash},
        )
        return resultado.rowcount > 0


# ============================================================
# Fase 4: catálogo (metales, tipos de joya, impuestos, forma de pago)
# y cotizaciones — todo filtrado por empresa_id.
# ============================================================

import json
from pathlib import Path

_RAIZ_PROYECTO = Path(__file__).resolve().parent.parent


def _sembrar_catalogo_por_defecto(conexion, empresa_id: str) -> None:
    """
    Crea, dentro de la misma transacción que crea la empresa, un catálogo
    inicial copiado de config/*.json (los valores históricos del Excel del
    negocio). La empresa puede editarlos después — esto es solo el punto
    de partida, para que no arranque con el catálogo vacío.
    """
    with open(_RAIZ_PROYECTO / "config" / "metales.json", encoding="utf-8") as f:
        metales = json.load(f)["metales"]
    for metal in metales:
        conexion.execute(
            text(
                "insert into metales (empresa_id, nombre, densidad, precio_por_gramo) "
                "values (:empresa_id, :nombre, :densidad, :precio_por_gramo)"
            ),
            {
                "empresa_id": empresa_id,
                "nombre": metal["nombre"],
                "densidad": metal["densidad"],
                "precio_por_gramo": metal["precio_por_gramo"],
            },
        )

    with open(_RAIZ_PROYECTO / "config" / "tipos_joya.json", encoding="utf-8") as f:
        tipos_joya = json.load(f)["tipos_joya"]
    for tipo in tipos_joya:
        conexion.execute(
            text(
                "insert into tipos_joya (empresa_id, nombre, formula_clave) "
                "values (:empresa_id, :nombre, :formula_clave)"
            ),
            {
                "empresa_id": empresa_id,
                "nombre": tipo["nombre"],
                "formula_clave": tipo["formula_clave"],
            },
        )

    with open(_RAIZ_PROYECTO / "config" / "impuestos.json", encoding="utf-8") as f:
        impuestos = json.load(f)["impuestos"]
    for impuesto in impuestos:
        conexion.execute(
            text(
                "insert into impuestos_config (empresa_id, nombre, porcentaje, activo_por_defecto) "
                "values (:empresa_id, :nombre, :porcentaje, :activo_por_defecto)"
            ),
            {
                "empresa_id": empresa_id,
                "nombre": impuesto["nombre"],
                "porcentaje": impuesto["porcentaje"],
                "activo_por_defecto": impuesto["activo_por_defecto"],
            },
        )

    with open(_RAIZ_PROYECTO / "config" / "forma_pago.json", encoding="utf-8") as f:
        cuotas = json.load(f)["cuotas"]
    for cuota in cuotas:
        conexion.execute(
            text(
                "insert into forma_pago_config (empresa_id, nombre_cuota, porcentaje, descripcion) "
                "values (:empresa_id, :nombre_cuota, :porcentaje, :descripcion)"
            ),
            {
                "empresa_id": empresa_id,
                "nombre_cuota": cuota["nombre"],
                "porcentaje": cuota["porcentaje"],
                "descripcion": cuota.get("descripcion", ""),
            },
        )


def listar_metales(empresa_id: str) -> list[dict]:
    engine = obtener_engine()
    with engine.connect() as conexion:
        filas = conexion.execute(
            text(
                "select id, nombre, densidad, precio_por_gramo from metales "
                "where empresa_id = :empresa_id order by nombre"
            ),
            {"empresa_id": empresa_id},
        ).mappings().all()
        return [
            {
                **dict(fila),
                "id": str(fila["id"]),
                "densidad": float(fila["densidad"]),
                "precio_por_gramo": float(fila["precio_por_gramo"]),
            }
            for fila in filas
        ]


def listar_tipos_joya(empresa_id: str) -> list[dict]:
    engine = obtener_engine()
    with engine.connect() as conexion:
        filas = conexion.execute(
            text(
                "select id, nombre, formula_clave from tipos_joya "
                "where empresa_id = :empresa_id order by nombre"
            ),
            {"empresa_id": empresa_id},
        ).mappings().all()
        return [{**dict(fila), "id": str(fila["id"])} for fila in filas]


def listar_impuestos(empresa_id: str) -> list[dict]:
    engine = obtener_engine()
    with engine.connect() as conexion:
        filas = conexion.execute(
            text(
                "select id, nombre, porcentaje, activo_por_defecto from impuestos_config "
                "where empresa_id = :empresa_id order by nombre"
            ),
            {"empresa_id": empresa_id},
        ).mappings().all()
        return [
            {**dict(fila), "id": str(fila["id"]), "porcentaje": float(fila["porcentaje"])}
            for fila in filas
        ]


def listar_forma_pago(empresa_id: str) -> list[dict]:
    engine = obtener_engine()
    with engine.connect() as conexion:
        filas = conexion.execute(
            text(
                "select id, nombre_cuota, porcentaje, descripcion from forma_pago_config "
                "where empresa_id = :empresa_id order by orden asc nulls last, porcentaje desc"
            ),
            {"empresa_id": empresa_id},
        ).mappings().all()
        return [
            {**dict(fila), "id": str(fila["id"]), "porcentaje": float(fila["porcentaje"])}
            for fila in filas
        ]


def obtener_metal_de_empresa(empresa_id: str, metal_id: str) -> dict | None:
    engine = obtener_engine()
    with engine.connect() as conexion:
        fila = conexion.execute(
            text(
                "select id, nombre, densidad, precio_por_gramo from metales "
                "where empresa_id = :empresa_id and id = :metal_id"
            ),
            {"empresa_id": empresa_id, "metal_id": metal_id},
        ).mappings().first()
        if not fila:
            return None
        return {
            **dict(fila),
            "densidad": float(fila["densidad"]),
            "precio_por_gramo": float(fila["precio_por_gramo"]),
        }


def obtener_tipo_joya_de_empresa(empresa_id: str, tipo_joya_id: str) -> dict | None:
    engine = obtener_engine()
    with engine.connect() as conexion:
        fila = conexion.execute(
            text(
                "select id, nombre, formula_clave from tipos_joya "
                "where empresa_id = :empresa_id and id = :tipo_joya_id"
            ),
            {"empresa_id": empresa_id, "tipo_joya_id": tipo_joya_id},
        ).mappings().first()
        return dict(fila) if fila else None


# ============================================================
# Fase 4 (cierre): CRUD de catálogo — metales, tipos de joya,
# impuestos y forma de pago — filtrado por empresa_id.
# ============================================================


def crear_metal(empresa_id: str, nombre: str, densidad: float, precio_por_gramo: float) -> dict:
    engine = obtener_engine()
    with engine.begin() as conexion:
        fila = conexion.execute(
            text(
                "insert into metales (empresa_id, nombre, densidad, precio_por_gramo) "
                "values (:empresa_id, :nombre, :densidad, :precio_por_gramo) "
                "returning id, nombre, densidad, precio_por_gramo"
            ),
            {
                "empresa_id": empresa_id,
                "nombre": nombre,
                "densidad": densidad,
                "precio_por_gramo": precio_por_gramo,
            },
        ).mappings().one()
    return {
        **dict(fila),
        "id": str(fila["id"]),
        "densidad": float(fila["densidad"]),
        "precio_por_gramo": float(fila["precio_por_gramo"]),
    }


def actualizar_metal(
    empresa_id: str, metal_id: str, nombre: str, densidad: float, precio_por_gramo: float
) -> dict | None:
    engine = obtener_engine()
    with engine.begin() as conexion:
        fila = conexion.execute(
            text(
                "update metales set nombre = :nombre, densidad = :densidad, "
                "precio_por_gramo = :precio_por_gramo "
                "where empresa_id = :empresa_id and id = :metal_id "
                "returning id, nombre, densidad, precio_por_gramo"
            ),
            {
                "empresa_id": empresa_id,
                "metal_id": metal_id,
                "nombre": nombre,
                "densidad": densidad,
                "precio_por_gramo": precio_por_gramo,
            },
        ).mappings().first()
    if not fila:
        return None
    return {
        **dict(fila),
        "id": str(fila["id"]),
        "densidad": float(fila["densidad"]),
        "precio_por_gramo": float(fila["precio_por_gramo"]),
    }


def eliminar_metal(empresa_id: str, metal_id: str) -> bool:
    engine = obtener_engine()
    with engine.begin() as conexion:
        try:
            resultado = conexion.execute(
                text("delete from metales where empresa_id = :empresa_id and id = :metal_id"),
                {"empresa_id": empresa_id, "metal_id": metal_id},
            )
        except IntegrityError as error:
            raise ValueError(
                "No se puede eliminar este metal porque ya fue usado en una o más cotizaciones."
            ) from error
    return resultado.rowcount > 0


def crear_tipo_joya(empresa_id: str, nombre: str, formula_clave: str) -> dict:
    engine = obtener_engine()
    with engine.begin() as conexion:
        fila = conexion.execute(
            text(
                "insert into tipos_joya (empresa_id, nombre, formula_clave) "
                "values (:empresa_id, :nombre, :formula_clave) "
                "returning id, nombre, formula_clave"
            ),
            {"empresa_id": empresa_id, "nombre": nombre, "formula_clave": formula_clave},
        ).mappings().one()
    return {**dict(fila), "id": str(fila["id"])}


def actualizar_tipo_joya(
    empresa_id: str, tipo_joya_id: str, nombre: str, formula_clave: str
) -> dict | None:
    engine = obtener_engine()
    with engine.begin() as conexion:
        fila = conexion.execute(
            text(
                "update tipos_joya set nombre = :nombre, formula_clave = :formula_clave "
                "where empresa_id = :empresa_id and id = :tipo_joya_id "
                "returning id, nombre, formula_clave"
            ),
            {
                "empresa_id": empresa_id,
                "tipo_joya_id": tipo_joya_id,
                "nombre": nombre,
                "formula_clave": formula_clave,
            },
        ).mappings().first()
    if not fila:
        return None
    return {**dict(fila), "id": str(fila["id"])}


def eliminar_tipo_joya(empresa_id: str, tipo_joya_id: str) -> bool:
    engine = obtener_engine()
    with engine.begin() as conexion:
        try:
            resultado = conexion.execute(
                text(
                    "delete from tipos_joya where empresa_id = :empresa_id and id = :tipo_joya_id"
                ),
                {"empresa_id": empresa_id, "tipo_joya_id": tipo_joya_id},
            )
        except IntegrityError as error:
            raise ValueError(
                "No se puede eliminar este tipo de joya porque ya fue usado en una o más cotizaciones."
            ) from error
    return resultado.rowcount > 0


def crear_impuesto(empresa_id: str, nombre: str, porcentaje: float, activo_por_defecto: bool) -> dict:
    engine = obtener_engine()
    with engine.begin() as conexion:
        fila = conexion.execute(
            text(
                "insert into impuestos_config (empresa_id, nombre, porcentaje, activo_por_defecto) "
                "values (:empresa_id, :nombre, :porcentaje, :activo_por_defecto) "
                "returning id, nombre, porcentaje, activo_por_defecto"
            ),
            {
                "empresa_id": empresa_id,
                "nombre": nombre,
                "porcentaje": porcentaje,
                "activo_por_defecto": activo_por_defecto,
            },
        ).mappings().one()
    return {**dict(fila), "id": str(fila["id"]), "porcentaje": float(fila["porcentaje"])}


def actualizar_impuesto(
    empresa_id: str, impuesto_id: str, nombre: str, porcentaje: float, activo_por_defecto: bool
) -> dict | None:
    engine = obtener_engine()
    with engine.begin() as conexion:
        fila = conexion.execute(
            text(
                "update impuestos_config set nombre = :nombre, porcentaje = :porcentaje, "
                "activo_por_defecto = :activo_por_defecto "
                "where empresa_id = :empresa_id and id = :impuesto_id "
                "returning id, nombre, porcentaje, activo_por_defecto"
            ),
            {
                "empresa_id": empresa_id,
                "impuesto_id": impuesto_id,
                "nombre": nombre,
                "porcentaje": porcentaje,
                "activo_por_defecto": activo_por_defecto,
            },
        ).mappings().first()
    if not fila:
        return None
    return {**dict(fila), "id": str(fila["id"]), "porcentaje": float(fila["porcentaje"])}


def eliminar_impuesto(empresa_id: str, impuesto_id: str) -> bool:
    engine = obtener_engine()
    with engine.begin() as conexion:
        resultado = conexion.execute(
            text(
                "delete from impuestos_config where empresa_id = :empresa_id and id = :impuesto_id"
            ),
            {"empresa_id": empresa_id, "impuesto_id": impuesto_id},
        )
    return resultado.rowcount > 0


def crear_forma_pago_cuota(
    empresa_id: str, nombre_cuota: str, porcentaje: float, descripcion: str | None
) -> dict:
    engine = obtener_engine()
    with engine.begin() as conexion:
        siguiente_orden = conexion.execute(
            text(
                "select coalesce(max(orden), 0) + 1 from forma_pago_config where empresa_id = :empresa_id"
            ),
            {"empresa_id": empresa_id},
        ).scalar()
        fila = conexion.execute(
            text(
                "insert into forma_pago_config (empresa_id, nombre_cuota, porcentaje, descripcion, orden) "
                "values (:empresa_id, :nombre_cuota, :porcentaje, :descripcion, :orden) "
                "returning id, nombre_cuota, porcentaje, descripcion"
            ),
            {
                "empresa_id": empresa_id,
                "nombre_cuota": nombre_cuota,
                "porcentaje": porcentaje,
                "descripcion": descripcion,
                "orden": siguiente_orden,
            },
        ).mappings().one()
    return {**dict(fila), "id": str(fila["id"]), "porcentaje": float(fila["porcentaje"])}


def actualizar_forma_pago_cuota(
    empresa_id: str, cuota_id: str, nombre_cuota: str, porcentaje: float, descripcion: str | None
) -> dict | None:
    engine = obtener_engine()
    with engine.begin() as conexion:
        fila = conexion.execute(
            text(
                "update forma_pago_config set nombre_cuota = :nombre_cuota, "
                "porcentaje = :porcentaje, descripcion = :descripcion "
                "where empresa_id = :empresa_id and id = :cuota_id "
                "returning id, nombre_cuota, porcentaje, descripcion"
            ),
            {
                "empresa_id": empresa_id,
                "cuota_id": cuota_id,
                "nombre_cuota": nombre_cuota,
                "porcentaje": porcentaje,
                "descripcion": descripcion,
            },
        ).mappings().first()
    if not fila:
        return None
    return {**dict(fila), "id": str(fila["id"]), "porcentaje": float(fila["porcentaje"])}


def eliminar_forma_pago_cuota(empresa_id: str, cuota_id: str) -> bool:
    engine = obtener_engine()
    with engine.begin() as conexion:
        resultado = conexion.execute(
            text(
                "delete from forma_pago_config where empresa_id = :empresa_id and id = :cuota_id"
            ),
            {"empresa_id": empresa_id, "cuota_id": cuota_id},
        )
    return resultado.rowcount > 0


# ============================================================
# Fase 6: clientes — CRUD simple, filtrado por empresa_id.
# ============================================================


def crear_cliente(
    empresa_id: str,
    nombre: str,
    telefono: str | None,
    email: str | None,
    direccion: str | None,
    rut: str | None,
) -> dict:
    engine = obtener_engine()
    with engine.begin() as conexion:
        fila = conexion.execute(
            text(
                "insert into clientes (empresa_id, nombre, telefono, email, direccion, rut) "
                "values (:empresa_id, :nombre, :telefono, :email, :direccion, :rut) "
                "returning id, nombre, telefono, email, direccion, rut"
            ),
            {
                "empresa_id": empresa_id,
                "nombre": nombre,
                "telefono": telefono,
                "email": email,
                "direccion": direccion,
                "rut": rut,
            },
        ).mappings().one()
    return {**dict(fila), "id": str(fila["id"])}


def listar_clientes(empresa_id: str) -> list[dict]:
    engine = obtener_engine()
    with engine.connect() as conexion:
        filas = conexion.execute(
            text(
                "select id, nombre, telefono, email, direccion, rut from clientes "
                "where empresa_id = :empresa_id order by nombre"
            ),
            {"empresa_id": empresa_id},
        ).mappings().all()
        return [{**dict(fila), "id": str(fila["id"])} for fila in filas]


def obtener_cliente_de_empresa(empresa_id: str, cliente_id: str) -> dict | None:
    engine = obtener_engine()
    with engine.connect() as conexion:
        fila = conexion.execute(
            text(
                "select id, nombre, telefono, email, direccion, rut from clientes "
                "where empresa_id = :empresa_id and id = :cliente_id"
            ),
            {"empresa_id": empresa_id, "cliente_id": cliente_id},
        ).mappings().first()
        if not fila:
            return None
        return {**dict(fila), "id": str(fila["id"])}


def actualizar_cliente(
    empresa_id: str,
    cliente_id: str,
    nombre: str,
    telefono: str | None,
    email: str | None,
    direccion: str | None,
    rut: str | None,
) -> dict | None:
    engine = obtener_engine()
    with engine.begin() as conexion:
        fila = conexion.execute(
            text(
                "update clientes set nombre = :nombre, telefono = :telefono, email = :email, "
                "direccion = :direccion, rut = :rut "
                "where empresa_id = :empresa_id and id = :cliente_id "
                "returning id, nombre, telefono, email, direccion, rut"
            ),
            {
                "nombre": nombre,
                "telefono": telefono,
                "email": email,
                "direccion": direccion,
                "rut": rut,
                "empresa_id": empresa_id,
                "cliente_id": cliente_id,
            },
        ).mappings().first()
        if not fila:
            return None
        return {**dict(fila), "id": str(fila["id"])}


def eliminar_cliente(empresa_id: str, cliente_id: str) -> bool:
    """
    Borra el cliente. `cotizaciones.cliente_id` tiene `on delete set null` en
    el esquema, así que las cotizaciones ya guardadas de ese cliente se
    conservan, solo quedan sin cliente asociado.
    """
    engine = obtener_engine()
    with engine.begin() as conexion:
        resultado = conexion.execute(
            text("delete from clientes where empresa_id = :empresa_id and id = :cliente_id"),
            {"empresa_id": empresa_id, "cliente_id": cliente_id},
        )
        return resultado.rowcount > 0


# ============================================================
# Maestro de proveedores — CRUD simple, filtrado por empresa_id.
# Independiente de Clientes y del catálogo (Metales/Tipos de joya).
# ============================================================


def crear_proveedor(
    empresa_id: str,
    nombre: str,
    rut: str | None,
    telefono: str | None,
    email: str | None,
    direccion: str | None,
    notas: str | None,
) -> dict:
    engine = obtener_engine()
    with engine.begin() as conexion:
        fila = conexion.execute(
            text(
                "insert into proveedores (empresa_id, nombre, rut, telefono, email, direccion, notas) "
                "values (:empresa_id, :nombre, :rut, :telefono, :email, :direccion, :notas) "
                "returning id, nombre, rut, telefono, email, direccion, notas"
            ),
            {
                "empresa_id": empresa_id,
                "nombre": nombre,
                "rut": rut,
                "telefono": telefono,
                "email": email,
                "direccion": direccion,
                "notas": notas,
            },
        ).mappings().one()
    return {**dict(fila), "id": str(fila["id"])}


def listar_proveedores(empresa_id: str) -> list[dict]:
    engine = obtener_engine()
    with engine.connect() as conexion:
        filas = conexion.execute(
            text(
                "select id, nombre, rut, telefono, email, direccion, notas from proveedores "
                "where empresa_id = :empresa_id order by nombre"
            ),
            {"empresa_id": empresa_id},
        ).mappings().all()
        return [{**dict(fila), "id": str(fila["id"])} for fila in filas]


def actualizar_proveedor(
    empresa_id: str,
    proveedor_id: str,
    nombre: str,
    rut: str | None,
    telefono: str | None,
    email: str | None,
    direccion: str | None,
    notas: str | None,
) -> dict | None:
    engine = obtener_engine()
    with engine.begin() as conexion:
        fila = conexion.execute(
            text(
                "update proveedores set nombre = :nombre, rut = :rut, telefono = :telefono, "
                "email = :email, direccion = :direccion, notas = :notas "
                "where empresa_id = :empresa_id and id = :proveedor_id "
                "returning id, nombre, rut, telefono, email, direccion, notas"
            ),
            {
                "nombre": nombre,
                "rut": rut,
                "telefono": telefono,
                "email": email,
                "direccion": direccion,
                "notas": notas,
                "empresa_id": empresa_id,
                "proveedor_id": proveedor_id,
            },
        ).mappings().first()
        if not fila:
            return None
        return {**dict(fila), "id": str(fila["id"])}


def eliminar_proveedor(empresa_id: str, proveedor_id: str) -> bool:
    """
    Borra el proveedor. `materiales.proveedor_id` tiene `on delete set null`
    en el esquema, así que los materiales que lo referenciaban se conservan,
    solo quedan sin proveedor asociado.
    """
    engine = obtener_engine()
    with engine.begin() as conexion:
        resultado = conexion.execute(
            text("delete from proveedores where empresa_id = :empresa_id and id = :proveedor_id"),
            {"empresa_id": empresa_id, "proveedor_id": proveedor_id},
        )
        return resultado.rowcount > 0


# ============================================================
# Maestro de materiales — CRUD simple, filtrado por empresa_id.
# Independiente del catálogo (Metales/Tipos de joya); solo indica,
# opcionalmente, qué proveedor lo provee.
# ============================================================


def crear_material(
    empresa_id: str,
    nombre: str,
    descripcion: str | None,
    unidad_medida: str | None,
    costo_unitario: float | None,
    proveedor_id: str | None,
    notas: str | None,
) -> dict:
    engine = obtener_engine()
    with engine.begin() as conexion:
        fila = conexion.execute(
            text(
                "insert into materiales "
                "(empresa_id, nombre, descripcion, unidad_medida, costo_unitario, proveedor_id, notas) "
                "values (:empresa_id, :nombre, :descripcion, :unidad_medida, :costo_unitario, :proveedor_id, :notas) "
                "returning id, nombre, descripcion, unidad_medida, costo_unitario, proveedor_id, notas"
            ),
            {
                "empresa_id": empresa_id,
                "nombre": nombre,
                "descripcion": descripcion,
                "unidad_medida": unidad_medida,
                "costo_unitario": costo_unitario,
                "proveedor_id": proveedor_id,
                "notas": notas,
            },
        ).mappings().one()
    return {
        **dict(fila),
        "id": str(fila["id"]),
        "proveedor_id": str(fila["proveedor_id"]) if fila["proveedor_id"] else None,
        "costo_unitario": float(fila["costo_unitario"]) if fila["costo_unitario"] is not None else None,
    }


def listar_materiales(empresa_id: str) -> list[dict]:
    engine = obtener_engine()
    with engine.connect() as conexion:
        filas = conexion.execute(
            text(
                "select id, nombre, descripcion, unidad_medida, costo_unitario, proveedor_id, notas "
                "from materiales where empresa_id = :empresa_id order by nombre"
            ),
            {"empresa_id": empresa_id},
        ).mappings().all()
        return [
            {
                **dict(fila),
                "id": str(fila["id"]),
                "proveedor_id": str(fila["proveedor_id"]) if fila["proveedor_id"] else None,
                "costo_unitario": float(fila["costo_unitario"]) if fila["costo_unitario"] is not None else None,
            }
            for fila in filas
        ]


def actualizar_material(
    empresa_id: str,
    material_id: str,
    nombre: str,
    descripcion: str | None,
    unidad_medida: str | None,
    costo_unitario: float | None,
    proveedor_id: str | None,
    notas: str | None,
) -> dict | None:
    engine = obtener_engine()
    with engine.begin() as conexion:
        fila = conexion.execute(
            text(
                "update materiales set nombre = :nombre, descripcion = :descripcion, "
                "unidad_medida = :unidad_medida, costo_unitario = :costo_unitario, "
                "proveedor_id = :proveedor_id, notas = :notas "
                "where empresa_id = :empresa_id and id = :material_id "
                "returning id, nombre, descripcion, unidad_medida, costo_unitario, proveedor_id, notas"
            ),
            {
                "nombre": nombre,
                "descripcion": descripcion,
                "unidad_medida": unidad_medida,
                "costo_unitario": costo_unitario,
                "proveedor_id": proveedor_id,
                "notas": notas,
                "empresa_id": empresa_id,
                "material_id": material_id,
            },
        ).mappings().first()
        if not fila:
            return None
        return {
            **dict(fila),
            "id": str(fila["id"]),
            "proveedor_id": str(fila["proveedor_id"]) if fila["proveedor_id"] else None,
            "costo_unitario": float(fila["costo_unitario"]) if fila["costo_unitario"] is not None else None,
        }


def eliminar_material(empresa_id: str, material_id: str) -> bool:
    engine = obtener_engine()
    with engine.begin() as conexion:
        resultado = conexion.execute(
            text("delete from materiales where empresa_id = :empresa_id and id = :material_id"),
            {"empresa_id": empresa_id, "material_id": material_id},
        )
        return resultado.rowcount > 0


def crear_cotizacion(
    empresa_id: str,
    margen_aplicado: float,
    impuestos_incluidos: list,
    forma_pago: list,
    total: float,
    tipo_joya_id: str,
    descripcion: str,
    codigo: str | None,
    metales: list[dict],
    piedras: list[dict],
    cadenas: list[dict],
    mano_obra: float,
    subtotal: float,
    cliente_id: str | None = None,
) -> dict:
    """
    Guarda una cotización con sus metales, piedras y cadenas — una joya
    puede llevar más de uno de cada. Todo en una transacción: si algo falla
    a mitad de camino, no queda una cotización a medio guardar.

    metales: [{"metal_id":, "dimensiones":, "gramos":, "costo":}, ...]
    piedras / cadenas: [{"descripcion":, "costo":}, ...]
    """
    import json as _json

    engine = obtener_engine()
    with engine.begin() as conexion:
        if not codigo:
            maximo = conexion.execute(
                text(
                    "select max((regexp_match(codigo, '^COT-([0-9]+)$'))[1]::int) "
                    "from cotizaciones where empresa_id = :empresa_id"
                ),
                {"empresa_id": empresa_id},
            ).scalar()
            codigo = f"COT-{(maximo or 0) + 1:04d}"

        cotizacion = conexion.execute(
            text(
                "insert into cotizaciones "
                "(empresa_id, cliente_id, tipo_joya_id, descripcion, codigo, mano_obra, "
                "margen_aplicado, impuestos_incluidos, forma_pago, total) "
                "values (:empresa_id, :cliente_id, :tipo_joya_id, :descripcion, :codigo, :mano_obra, "
                ":margen_aplicado, :impuestos_incluidos, :forma_pago, :total) "
                "returning id, fecha"
            ),
            {
                "empresa_id": empresa_id,
                "cliente_id": cliente_id,
                "tipo_joya_id": tipo_joya_id,
                "descripcion": descripcion,
                "codigo": codigo,
                "mano_obra": mano_obra,
                "margen_aplicado": margen_aplicado,
                "impuestos_incluidos": _json.dumps(impuestos_incluidos),
                "forma_pago": _json.dumps(forma_pago),
                "total": total,
            },
        ).mappings().one()

        for metal in metales:
            conexion.execute(
                text(
                    "insert into cotizacion_metales "
                    "(cotizacion_id, metal_id, dimensiones_json, gramos, costo) "
                    "values (:cotizacion_id, :metal_id, :dimensiones_json, :gramos, :costo)"
                ),
                {
                    "cotizacion_id": cotizacion["id"],
                    "metal_id": metal["metal_id"],
                    "dimensiones_json": _json.dumps(metal["dimensiones"]),
                    "gramos": metal["gramos"],
                    "costo": metal["costo"],
                },
            )
        for piedra in piedras:
            conexion.execute(
                text(
                    "insert into cotizacion_piedras (cotizacion_id, descripcion, costo) "
                    "values (:cotizacion_id, :descripcion, :costo)"
                ),
                {"cotizacion_id": cotizacion["id"], "descripcion": piedra["descripcion"], "costo": piedra["costo"]},
            )
        for cadena in cadenas:
            conexion.execute(
                text(
                    "insert into cotizacion_cadenas (cotizacion_id, descripcion, costo) "
                    "values (:cotizacion_id, :descripcion, :costo)"
                ),
                {"cotizacion_id": cotizacion["id"], "descripcion": cadena["descripcion"], "costo": cadena["costo"]},
            )

    return {
        "id": str(cotizacion["id"]),
        "fecha": cotizacion["fecha"].isoformat(),
        "codigo": codigo,
        "total": total,
    }


def _como_json(valor):
    """psycopg2/SQLAlchemy suelen deserializar jsonb a dict/list automáticamente,
    pero si por alguna razón vuelve como string, lo parseamos igual."""
    if isinstance(valor, str):
        return json.loads(valor)
    return valor


def obtener_cotizacion_completa(empresa_id: str, cotizacion_id: str) -> dict | None:
    """
    Cotización con el detalle de sus metales, piedras y cadenas, más el
    nombre de la empresa — todo lo que necesita el generador de PDF
    (pdf/generador.py). Devuelve None si no existe o no es de esta empresa.
    """
    engine = obtener_engine()
    with engine.connect() as conexion:
        fila = conexion.execute(
            text(
                "select c.id, c.fecha, c.codigo, c.descripcion, c.mano_obra, c.margen_aplicado, "
                "c.impuestos_incluidos, c.forma_pago, c.total, c.imagen_path, "
                "tj.nombre as tipo_joya_nombre, "
                "e.nombre as empresa_nombre, cl.nombre as cliente_nombre "
                "from cotizaciones c "
                "left join tipos_joya tj on tj.id = c.tipo_joya_id "
                "join empresas e on e.id = c.empresa_id "
                "left join clientes cl on cl.id = c.cliente_id "
                "where c.empresa_id = :empresa_id and c.id = :cotizacion_id"
            ),
            {"empresa_id": empresa_id, "cotizacion_id": cotizacion_id},
        ).mappings().first()
        if not fila:
            return None
        fila = dict(fila)

        metales = conexion.execute(
            text(
                "select cm.dimensiones_json, cm.gramos, cm.costo, m.nombre as metal_nombre "
                "from cotizacion_metales cm "
                "left join metales m on m.id = cm.metal_id "
                "where cm.cotizacion_id = :cotizacion_id"
            ),
            {"cotizacion_id": cotizacion_id},
        ).mappings().all()
        piedras = conexion.execute(
            text("select descripcion, costo from cotizacion_piedras where cotizacion_id = :cotizacion_id"),
            {"cotizacion_id": cotizacion_id},
        ).mappings().all()
        cadenas = conexion.execute(
            text("select descripcion, costo from cotizacion_cadenas where cotizacion_id = :cotizacion_id"),
            {"cotizacion_id": cotizacion_id},
        ).mappings().all()

        metales_out = [
            {
                "metal_nombre": m["metal_nombre"] or "—",
                "dimensiones": _como_json(m["dimensiones_json"]) or {},
                "gramos": float(m["gramos"]) if m["gramos"] is not None else 0.0,
                "costo": float(m["costo"]),
            }
            for m in metales
        ]
        piedras_out = [{"descripcion": p["descripcion"], "costo": float(p["costo"])} for p in piedras]
        cadenas_out = [{"descripcion": cad["descripcion"], "costo": float(cad["costo"])} for cad in cadenas]
        mano_obra = float(fila["mano_obra"]) if fila["mano_obra"] is not None else 0.0
        margen_aplicado = float(fila["margen_aplicado"]) if fila["margen_aplicado"] is not None else 0.0

        # No se guarda un total "sin IVA" aparte — se reconstruye igual que en
        # el cálculo original (motor_calculo/calculadora.py): suma de
        # metales + piedras + cadenas + mano de obra, con el margen aplicado.
        subtotal_antes_margen = (
            sum(m["costo"] for m in metales_out)
            + sum(p["costo"] for p in piedras_out)
            + sum(cad["costo"] for cad in cadenas_out)
            + mano_obra
        )
        subtotal_con_margen = round(subtotal_antes_margen * (1 + margen_aplicado / 100))

        return {
            "id": str(fila["id"]),
            "fecha": fila["fecha"].isoformat(),
            "codigo": fila["codigo"],
            "descripcion": fila["descripcion"],
            "empresa_nombre": fila["empresa_nombre"],
            "cliente_nombre": fila["cliente_nombre"],
            "tipo_joya_nombre": fila["tipo_joya_nombre"],
            "metales": metales_out,
            "piedras": piedras_out,
            "cadenas": cadenas_out,
            "mano_obra": mano_obra,
            "subtotal_con_margen": subtotal_con_margen,
            "margen_aplicado": margen_aplicado,
            "impuestos_incluidos": _como_json(fila["impuestos_incluidos"]) or [],
            "forma_pago": _como_json(fila["forma_pago"]) or [],
            "total": float(fila["total"]),
            "imagen_path": fila["imagen_path"],
        }


def listar_cotizaciones(empresa_id: str) -> list[dict]:
    engine = obtener_engine()
    with engine.connect() as conexion:
        filas = conexion.execute(
            text(
                "select c.id, c.cliente_id, c.fecha, c.codigo, c.descripcion, c.total, c.imagen_path, "
                "cl.nombre as cliente_nombre "
                "from cotizaciones c "
                "left join clientes cl on cl.id = c.cliente_id "
                "where c.empresa_id = :empresa_id order by c.fecha desc"
            ),
            {"empresa_id": empresa_id},
        ).mappings().all()
        return [
            {
                "id": str(fila["id"]),
                "cliente_id": str(fila["cliente_id"]) if fila["cliente_id"] else None,
                "fecha": fila["fecha"],
                "codigo": fila["codigo"] or "—",
                "descripcion": fila["descripcion"] or "",
                "total": float(fila["total"]),
                "cliente_nombre": fila["cliente_nombre"],
                "tiene_imagen": bool(fila["imagen_path"]),
            }
            for fila in filas
        ]


def obtener_cotizacion_por_id(empresa_id: str, cotizacion_id: str) -> dict | None:
    """Cotización mínima (id, imagen_path) para los endpoints de imagen — no trae el detalle completo."""
    engine = obtener_engine()
    with engine.connect() as conexion:
        fila = conexion.execute(
            text(
                "select id, imagen_path from cotizaciones "
                "where empresa_id = :empresa_id and id = :cotizacion_id"
            ),
            {"empresa_id": empresa_id, "cotizacion_id": cotizacion_id},
        ).mappings().first()
        return dict(fila) if fila else None


def actualizar_imagen_cotizacion(empresa_id: str, cotizacion_id: str, imagen_path: str | None) -> bool:
    engine = obtener_engine()
    with engine.begin() as conexion:
        resultado = conexion.execute(
            text(
                "update cotizaciones set imagen_path = :imagen_path "
                "where empresa_id = :empresa_id and id = :cotizacion_id"
            ),
            {"empresa_id": empresa_id, "cotizacion_id": cotizacion_id, "imagen_path": imagen_path},
        )
        return resultado.rowcount > 0


# ============================================================
# Maestro de productos — piezas terminadas en stock, filtrado por
# empresa_id. Independiente del cálculo de cotización; puede nacer de una
# cotización guardada (cotizacion_origen_id) o cargarse a mano.
# ============================================================


def _producto_a_dict(fila, cotizacion_origen_codigo: str | None = None) -> dict:
    return {
        "id": str(fila["id"]),
        "nombre": fila["nombre"],
        "descripcion": fila["descripcion"],
        "codigo": fila["codigo"],
        "costo": float(fila["costo"]) if fila["costo"] is not None else None,
        "precio_venta": float(fila["precio_venta"]) if fila["precio_venta"] is not None else None,
        "stock": fila["stock"],
        "estado": fila["estado"],
        "cotizacion_origen_id": str(fila["cotizacion_origen_id"]) if fila["cotizacion_origen_id"] else None,
        "cotizacion_origen_codigo": cotizacion_origen_codigo,
        "creado_en": fila["creado_en"].isoformat(),
    }


def crear_producto(
    empresa_id: str,
    nombre: str,
    descripcion: str | None,
    codigo: str | None,
    costo: float | None,
    precio_venta: float | None,
    stock: int,
    estado: str,
) -> dict:
    engine = obtener_engine()
    with engine.begin() as conexion:
        fila = conexion.execute(
            text(
                "insert into productos "
                "(empresa_id, nombre, descripcion, codigo, costo, precio_venta, stock, estado) "
                "values (:empresa_id, :nombre, :descripcion, :codigo, :costo, :precio_venta, :stock, :estado) "
                "returning id, nombre, descripcion, codigo, costo, precio_venta, stock, estado, "
                "cotizacion_origen_id, creado_en"
            ),
            {
                "empresa_id": empresa_id,
                "nombre": nombre,
                "descripcion": descripcion,
                "codigo": codigo,
                "costo": costo,
                "precio_venta": precio_venta,
                "stock": stock,
                "estado": estado,
            },
        ).mappings().one()
    return _producto_a_dict(fila)


def crear_producto_desde_cotizacion(
    empresa_id: str,
    cotizacion_id: str,
    nombre: str,
    codigo: str | None,
    costo: float,
    precio_venta: float,
    stock: int,
) -> dict:
    engine = obtener_engine()
    with engine.begin() as conexion:
        fila = conexion.execute(
            text(
                "insert into productos "
                "(empresa_id, nombre, descripcion, codigo, costo, precio_venta, stock, estado, "
                "cotizacion_origen_id) "
                "values (:empresa_id, :nombre, :descripcion, :codigo, :costo, :precio_venta, :stock, "
                "'en_stock', :cotizacion_id) "
                "returning id, nombre, descripcion, codigo, costo, precio_venta, stock, estado, "
                "cotizacion_origen_id, creado_en"
            ),
            {
                "empresa_id": empresa_id,
                "nombre": nombre,
                "descripcion": f"Desde cotización {codigo}" if codigo else "Desde una cotización",
                "codigo": codigo,
                "costo": costo,
                "precio_venta": precio_venta,
                "stock": stock,
                "cotizacion_id": cotizacion_id,
            },
        ).mappings().one()
    return _producto_a_dict(fila, cotizacion_origen_codigo=codigo)


def listar_productos(empresa_id: str) -> list[dict]:
    engine = obtener_engine()
    with engine.connect() as conexion:
        filas = conexion.execute(
            text(
                "select p.id, p.nombre, p.descripcion, p.codigo, p.costo, p.precio_venta, "
                "p.stock, p.estado, p.cotizacion_origen_id, p.creado_en, c.codigo as cotizacion_codigo "
                "from productos p "
                "left join cotizaciones c on c.id = p.cotizacion_origen_id "
                "where p.empresa_id = :empresa_id order by p.creado_en desc"
            ),
            {"empresa_id": empresa_id},
        ).mappings().all()
        return [
            _producto_a_dict(fila, cotizacion_origen_codigo=fila["cotizacion_codigo"]) for fila in filas
        ]


def actualizar_producto(
    empresa_id: str,
    producto_id: str,
    nombre: str,
    descripcion: str | None,
    codigo: str | None,
    costo: float | None,
    precio_venta: float | None,
    stock: int,
    estado: str,
) -> dict | None:
    engine = obtener_engine()
    with engine.begin() as conexion:
        fila = conexion.execute(
            text(
                "update productos set nombre = :nombre, descripcion = :descripcion, "
                "codigo = :codigo, costo = :costo, precio_venta = :precio_venta, "
                "stock = :stock, estado = :estado "
                "where empresa_id = :empresa_id and id = :producto_id "
                "returning id, nombre, descripcion, codigo, costo, precio_venta, stock, estado, "
                "cotizacion_origen_id, creado_en"
            ),
            {
                "nombre": nombre,
                "descripcion": descripcion,
                "codigo": codigo,
                "costo": costo,
                "precio_venta": precio_venta,
                "stock": stock,
                "estado": estado,
                "empresa_id": empresa_id,
                "producto_id": producto_id,
            },
        ).mappings().first()
        if not fila:
            return None
        return _producto_a_dict(fila)


def eliminar_producto(empresa_id: str, producto_id: str) -> bool:
    engine = obtener_engine()
    with engine.begin() as conexion:
        resultado = conexion.execute(
            text("delete from productos where empresa_id = :empresa_id and id = :producto_id"),
            {"empresa_id": empresa_id, "producto_id": producto_id},
        )
        return resultado.rowcount > 0


# ============================================================
# Ventas — registra que una cotización o un producto en stock se vendió de
# verdad, con quién, por cuánto y cómo se está cobrando. Filtrado por
# empresa_id. Redcompra se paga en un solo movimiento (código de
# transacción); cualquier otro medio arma un plan de cuotas (venta_cuotas).
# ============================================================


def _fila_venta_a_dict(fila, cuotas_filas) -> dict:
    cuotas = [
        {
            "id": str(c["id"]),
            "numero": c["numero"],
            "monto": float(c["monto"]),
            "fecha_vencimiento": c["fecha_vencimiento"].isoformat() if c["fecha_vencimiento"] else None,
            "pagada": c["pagada"],
            "fecha_pago": c["fecha_pago"].isoformat() if c["fecha_pago"] else None,
        }
        for c in cuotas_filas
    ]
    monto_pendiente = round(sum(c["monto"] for c in cuotas if not c["pagada"]), 2)
    return {
        "id": str(fila["id"]),
        "cliente_id": str(fila["cliente_id"]) if fila["cliente_id"] else None,
        "cliente_nombre": fila["cliente_nombre"],
        "producto_id": str(fila["producto_id"]) if fila["producto_id"] else None,
        "producto_nombre": fila["producto_nombre"],
        "cotizacion_id": str(fila["cotizacion_id"]) if fila["cotizacion_id"] else None,
        "cotizacion_codigo": fila["cotizacion_codigo"],
        "descripcion": fila["descripcion"],
        "total": float(fila["total"]),
        "medio_pago": fila["medio_pago"],
        "estado_pago": fila["estado_pago"],
        "codigo_transaccion": fila["codigo_transaccion"],
        "fecha": fila["fecha"].isoformat(),
        "cuotas": cuotas,
        "monto_pendiente": monto_pendiente,
    }


def _obtener_venta_interna(conexion, empresa_id: str, venta_id: str) -> dict | None:
    fila = conexion.execute(
        text(
            "select v.id, v.cliente_id, v.producto_id, v.cotizacion_id, v.descripcion, v.total, "
            "v.medio_pago, v.estado_pago, v.codigo_transaccion, v.fecha, "
            "cl.nombre as cliente_nombre, p.nombre as producto_nombre, c.codigo as cotizacion_codigo "
            "from ventas v "
            "left join clientes cl on cl.id = v.cliente_id "
            "left join productos p on p.id = v.producto_id "
            "left join cotizaciones c on c.id = v.cotizacion_id "
            "where v.empresa_id = :empresa_id and v.id = :venta_id"
        ),
        {"empresa_id": empresa_id, "venta_id": venta_id},
    ).mappings().first()
    if not fila:
        return None
    cuotas_filas = conexion.execute(
        text(
            "select id, numero, monto, fecha_vencimiento, pagada, fecha_pago from venta_cuotas "
            "where venta_id = :venta_id order by numero"
        ),
        {"venta_id": venta_id},
    ).mappings().all()
    return _fila_venta_a_dict(fila, cuotas_filas)


def crear_venta(
    empresa_id: str,
    cliente_id: str | None,
    producto_id: str | None,
    cotizacion_id: str | None,
    descripcion: str | None,
    total: float,
    medio_pago: str,
    estado_pago: str,
    codigo_transaccion: str | None,
    cuotas: list[dict],
) -> dict:
    engine = obtener_engine()
    with engine.begin() as conexion:
        fila = conexion.execute(
            text(
                "insert into ventas "
                "(empresa_id, cliente_id, producto_id, cotizacion_id, descripcion, total, "
                "medio_pago, estado_pago, codigo_transaccion) "
                "values (:empresa_id, :cliente_id, :producto_id, :cotizacion_id, :descripcion, :total, "
                ":medio_pago, :estado_pago, :codigo_transaccion) "
                "returning id"
            ),
            {
                "empresa_id": empresa_id,
                "cliente_id": cliente_id,
                "producto_id": producto_id,
                "cotizacion_id": cotizacion_id,
                "descripcion": descripcion,
                "total": total,
                "medio_pago": medio_pago,
                "estado_pago": estado_pago,
                "codigo_transaccion": codigo_transaccion,
            },
        ).mappings().one()
        venta_id = fila["id"]

        for cuota in cuotas:
            conexion.execute(
                text(
                    "insert into venta_cuotas (venta_id, numero, monto, fecha_vencimiento) "
                    "values (:venta_id, :numero, :monto, :fecha_vencimiento)"
                ),
                {
                    "venta_id": venta_id,
                    "numero": cuota["numero"],
                    "monto": cuota["monto"],
                    "fecha_vencimiento": cuota.get("fecha_vencimiento"),
                },
            )

        return _obtener_venta_interna(conexion, empresa_id, str(venta_id))


def listar_ventas(empresa_id: str) -> list[dict]:
    engine = obtener_engine()
    with engine.connect() as conexion:
        filas = conexion.execute(
            text("select id from ventas where empresa_id = :empresa_id order by fecha desc"),
            {"empresa_id": empresa_id},
        ).mappings().all()
        return [_obtener_venta_interna(conexion, empresa_id, str(f["id"])) for f in filas]


def obtener_venta_por_id(empresa_id: str, venta_id: str) -> dict | None:
    engine = obtener_engine()
    with engine.connect() as conexion:
        return _obtener_venta_interna(conexion, empresa_id, venta_id)


def eliminar_venta(empresa_id: str, venta_id: str) -> bool:
    engine = obtener_engine()
    with engine.begin() as conexion:
        resultado = conexion.execute(
            text("delete from ventas where empresa_id = :empresa_id and id = :venta_id"),
            {"empresa_id": empresa_id, "venta_id": venta_id},
        )
        return resultado.rowcount > 0


def marcar_cuota_venta(empresa_id: str, venta_id: str, cuota_id: str, pagada: bool) -> dict | None:
    engine = obtener_engine()
    with engine.begin() as conexion:
        venta_fila = conexion.execute(
            text("select id from ventas where empresa_id = :empresa_id and id = :venta_id"),
            {"empresa_id": empresa_id, "venta_id": venta_id},
        ).mappings().first()
        if not venta_fila:
            return None

        resultado = conexion.execute(
            text(
                "update venta_cuotas set pagada = :pagada, "
                "fecha_pago = case when :pagada then now() else null end "
                "where venta_id = :venta_id and id = :cuota_id"
            ),
            {"pagada": pagada, "venta_id": venta_id, "cuota_id": cuota_id},
        )
        if resultado.rowcount == 0:
            return None

        pendientes = conexion.execute(
            text("select count(*) from venta_cuotas where venta_id = :venta_id and pagada = false"),
            {"venta_id": venta_id},
        ).scalar()
        nuevo_estado = "pagada" if pendientes == 0 else "pendiente"
        conexion.execute(
            text("update ventas set estado_pago = :estado where id = :venta_id"),
            {"estado": nuevo_estado, "venta_id": venta_id},
        )
        return _obtener_venta_interna(conexion, empresa_id, venta_id)


def obtener_resumen_cobros(empresa_id: str) -> dict:
    engine = obtener_engine()
    with engine.connect() as conexion:
        fila = conexion.execute(
            text(
                "select coalesce(sum(vc.monto), 0) as pendiente_total, "
                "count(*) filter (where vc.fecha_vencimiento < current_date) as cuotas_vencidas "
                "from venta_cuotas vc join ventas v on v.id = vc.venta_id "
                "where v.empresa_id = :empresa_id and vc.pagada = false"
            ),
            {"empresa_id": empresa_id},
        ).mappings().one()
        return {
            "pendiente_total": float(fila["pendiente_total"]),
            "cuotas_vencidas": fila["cuotas_vencidas"],
        }


def obtener_producto_de_empresa(empresa_id: str, producto_id: str) -> dict | None:
    engine = obtener_engine()
    with engine.connect() as conexion:
        fila = conexion.execute(
            text(
                "select id, nombre, stock, estado, precio_venta from productos "
                "where empresa_id = :empresa_id and id = :producto_id"
            ),
            {"empresa_id": empresa_id, "producto_id": producto_id},
        ).mappings().first()
        if not fila:
            return None
        return {
            **dict(fila),
            "id": str(fila["id"]),
            "precio_venta": float(fila["precio_venta"]) if fila["precio_venta"] is not None else None,
        }


def descontar_stock_producto(empresa_id: str, producto_id: str, cantidad: int = 1) -> dict | None:
    """Descuenta stock de forma atómica — la condición `stock >= :cantidad` en
    el where evita que quede en negativo si dos ventas chocan al mismo tiempo.
    Si el stock llega a 0, el producto pasa a 'vendido' solo."""
    engine = obtener_engine()
    with engine.begin() as conexion:
        fila = conexion.execute(
            text(
                "update productos set stock = stock - :cantidad, "
                "estado = case when stock - :cantidad <= 0 then 'vendido' else estado end "
                "where empresa_id = :empresa_id and id = :producto_id and stock >= :cantidad "
                "returning id"
            ),
            {"empresa_id": empresa_id, "producto_id": producto_id, "cantidad": cantidad},
        ).mappings().first()
        return dict(fila) if fila else None


def reponer_stock_producto(empresa_id: str, producto_id: str, cantidad: int = 1) -> None:
    """Deshace un descuento de stock (si la venta no pudo guardarse)."""
    engine = obtener_engine()
    with engine.begin() as conexion:
        conexion.execute(
            text(
                "update productos set stock = stock + :cantidad, "
                "estado = case when estado = 'vendido' then 'en_stock' else estado end "
                "where empresa_id = :empresa_id and id = :producto_id"
            ),
            {"empresa_id": empresa_id, "producto_id": producto_id, "cantidad": cantidad},
        )
