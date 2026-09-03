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
                "where empresa_id = :empresa_id order by porcentaje desc"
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
        fila = conexion.execute(
            text(
                "insert into forma_pago_config (empresa_id, nombre_cuota, porcentaje, descripcion) "
                "values (:empresa_id, :nombre_cuota, :porcentaje, :descripcion) "
                "returning id, nombre_cuota, porcentaje, descripcion"
            ),
            {
                "empresa_id": empresa_id,
                "nombre_cuota": nombre_cuota,
                "porcentaje": porcentaje,
                "descripcion": descripcion,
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
    metal_id: str,
    dimensiones: dict,
    gramos_calculados: float,
    mano_obra: float,
    subtotal: float,
    cliente_id: str | None = None,
) -> dict:
    """Guarda una cotización con un solo ítem (una joya). Todo en una transacción."""
    import json as _json

    engine = obtener_engine()
    with engine.begin() as conexion:
        cotizacion = conexion.execute(
            text(
                "insert into cotizaciones "
                "(empresa_id, cliente_id, margen_aplicado, impuestos_incluidos, forma_pago, total) "
                "values (:empresa_id, :cliente_id, :margen_aplicado, :impuestos_incluidos, :forma_pago, :total) "
                "returning id, fecha"
            ),
            {
                "empresa_id": empresa_id,
                "cliente_id": cliente_id,
                "margen_aplicado": margen_aplicado,
                "impuestos_incluidos": _json.dumps(impuestos_incluidos),
                "forma_pago": _json.dumps(forma_pago),
                "total": total,
            },
        ).mappings().one()

        conexion.execute(
            text(
                "insert into cotizacion_items "
                "(cotizacion_id, tipo_joya_id, metal_id, dimensiones_json, gramos_calculados, "
                "mano_obra, subtotal) "
                "values (:cotizacion_id, :tipo_joya_id, :metal_id, :dimensiones_json, "
                ":gramos_calculados, :mano_obra, :subtotal)"
            ),
            {
                "cotizacion_id": cotizacion["id"],
                "tipo_joya_id": tipo_joya_id,
                "metal_id": metal_id,
                "dimensiones_json": _json.dumps(dimensiones),
                "gramos_calculados": gramos_calculados,
                "mano_obra": mano_obra,
                "subtotal": subtotal,
            },
        )

    return {"id": str(cotizacion["id"]), "fecha": cotizacion["fecha"].isoformat(), "total": total}


def _como_json(valor):
    """psycopg2/SQLAlchemy suelen deserializar jsonb a dict/list automáticamente,
    pero si por alguna razón vuelve como string, lo parseamos igual."""
    if isinstance(valor, str):
        return json.loads(valor)
    return valor


def obtener_cotizacion_completa(empresa_id: str, cotizacion_id: str) -> dict | None:
    """
    Cotización con el detalle de su ítem (tipo de joya, metal, dimensiones) y
    el nombre de la empresa — todo lo que necesita el generador de PDF
    (pdf/generador.py). Devuelve None si no existe o no es de esta empresa.
    """
    engine = obtener_engine()
    with engine.connect() as conexion:
        fila = conexion.execute(
            text(
                "select c.id, c.fecha, c.margen_aplicado, c.impuestos_incluidos, "
                "c.forma_pago, c.total, c.imagen_path, "
                "ci.dimensiones_json, ci.gramos_calculados, ci.mano_obra, ci.subtotal, "
                "tj.nombre as tipo_joya_nombre, m.nombre as metal_nombre, "
                "e.nombre as empresa_nombre, cl.nombre as cliente_nombre "
                "from cotizaciones c "
                "join cotizacion_items ci on ci.cotizacion_id = c.id "
                "join tipos_joya tj on tj.id = ci.tipo_joya_id "
                "join metales m on m.id = ci.metal_id "
                "join empresas e on e.id = c.empresa_id "
                "left join clientes cl on cl.id = c.cliente_id "
                "where c.empresa_id = :empresa_id and c.id = :cotizacion_id"
            ),
            {"empresa_id": empresa_id, "cotizacion_id": cotizacion_id},
        ).mappings().first()
        if not fila:
            return None
        fila = dict(fila)
        return {
            "id": str(fila["id"]),
            "fecha": fila["fecha"].isoformat(),
            "empresa_nombre": fila["empresa_nombre"],
            "cliente_nombre": fila["cliente_nombre"],
            "tipo_joya_nombre": fila["tipo_joya_nombre"],
            "metal_nombre": fila["metal_nombre"],
            "dimensiones": _como_json(fila["dimensiones_json"]) or {},
            "gramos": float(fila["gramos_calculados"]),
            "mano_obra": float(fila["mano_obra"]),
            "subtotal": float(fila["subtotal"]),
            "margen_aplicado": float(fila["margen_aplicado"]),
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
                "select c.id, c.fecha, c.total, c.imagen_path, cl.nombre as cliente_nombre "
                "from cotizaciones c "
                "left join clientes cl on cl.id = c.cliente_id "
                "where c.empresa_id = :empresa_id order by c.fecha desc"
            ),
            {"empresa_id": empresa_id},
        ).mappings().all()
        return [
            {
                "id": str(fila["id"]),
                "fecha": fila["fecha"],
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
