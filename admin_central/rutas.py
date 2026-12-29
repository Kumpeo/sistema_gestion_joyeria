"""
Admin central: una cuenta separada, por encima de las empresas — no es un
usuario de ninguna empresa, vive en su propia tabla
(`administradores_centrales`). Sirve para dar de alta la cuenta de cada
artesano (una empresa + su usuario admin) y para activar/desactivar
cuentas o resetear contraseñas, sin que los artesanos puedan
autorregistrarse ni verse entre sí.

El token de sesión de un admin central lleva la marca "tipo":
"admin_central" en vez de "empresa_id" — así `obtener_admin_central_desde_token`
puede distinguir un token de admin central de un token de usuario normal
y ninguno de los dos sirve para el otro tipo de endpoint.
"""

import hmac
import os

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response, status
from fastapi.security import HTTPAuthorizationCredentials
from auth.seguridad import JWTError

from auth.seguridad import (
    crear_token,
    decodificar_token,
    generar_password_temporal,
    hashear_password,
    verificar_password,
)
from base_datos.conexion import (
    actualizar_datos_empresa,
    actualizar_estado_empresa,
    actualizar_password_usuario,
    contar_administradores_centrales,
    crear_administrador_central,
    crear_empresa_y_admin,
    listar_artesanos,
    listar_clientes,
    listar_cotizaciones,
    listar_forma_pago,
    listar_impuestos,
    listar_metales,
    listar_tipos_joya,
    obtener_administrador_central_por_email,
)

from auth.sesion import esquema_bearer_opcional, extraer_token, poner_cookie_sesion
from auth.limitador import ip_cliente, limite_por_cuenta, limite_por_ip

from .esquemas import (
    AdminCentralBootstrap,
    AdminCentralLogin,
    ArtesanoCreadoOut,
    ArtesanoEditarIn,
    ArtesanoIn,
    ArtesanoOut,
    CambiarEstadoIn,
    PasswordRestablecidaOut,
)

router = APIRouter(prefix="/admin-central", tags=["admin central"])



def _token_admin_central(admin: dict, response: Response) -> dict:
    token = crear_token({"sub": str(admin["id"]), "tipo": "admin_central", "nombre": admin["nombre"]})
    poner_cookie_sesion(response, token)
    return {"access_token": token, "token_type": "bearer"}


@router.post("/bootstrap", status_code=status.HTTP_201_CREATED)
def crear_primer_admin_central(
    datos: AdminCentralBootstrap, response: Response, x_bootstrap_token: str | None = Header(default=None)
):
    """
    Crea la cuenta de admin central — solo funciona la primera vez (si ya existe
    alguna, devuelve 409). No hay otra forma de crear un admin central desde la
    API a propósito: es una cuenta única, no un catálogo de cuentas.
    """
    # Protegido con un secreto de entorno: sin BOOTSTRAP_TOKEN configurado el
    # endpoint queda deshabilitado, así nadie puede adueñarse de la plataforma.
    esperado = os.environ.get("BOOTSTRAP_TOKEN", "")
    if len(esperado) < 24 or not x_bootstrap_token or not hmac.compare_digest(
        x_bootstrap_token.encode(), esperado.encode()
    ):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not Found")
    if contar_administradores_centrales() > 0:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Ya existe una cuenta de admin central. Si la perdiste, hay que "
            "restablecerla directamente en la base de datos (Supabase).",
        )
    admin = crear_administrador_central(
        nombre=datos.nombre, email=datos.email, password_hash=hashear_password(datos.password)
    )
    return _token_admin_central(admin, response)


@router.post("/login")
def iniciar_sesion_admin_central(datos: AdminCentralLogin, request: Request, response: Response):
    ip = ip_cliente(request)
    clave = f"admin|{datos.email.lower()}|{ip}"
    limite_por_cuenta.verificar(clave)
    limite_por_ip.verificar("admin|" + ip)
    admin = obtener_administrador_central_por_email(datos.email)
    if not admin or not verificar_password(datos.password, admin["password_hash"]):
        limite_por_cuenta.registrar_fallo(clave)
        limite_por_ip.registrar_fallo("admin|" + ip)
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Email o contraseña incorrectos.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    limite_por_cuenta.limpiar(clave)
    return _token_admin_central(admin, response)


def obtener_admin_central_desde_token(
    request: Request,
    credenciales: HTTPAuthorizationCredentials | None = Depends(esquema_bearer_opcional),
) -> str:
    """Devuelve el id del admin central si el token es válido y es de ese tipo."""
    credenciales_invalidas = HTTPException(
        status.HTTP_401_UNAUTHORIZED,
        "No se pudo validar la sesión de admin central.",
        headers={"WWW-Authenticate": "Bearer"},
    )
    token = extraer_token(request, credenciales)
    if not token:
        raise credenciales_invalidas
    try:
        payload = decodificar_token(token)
    except JWTError:
        raise credenciales_invalidas
    if payload.get("tipo") != "admin_central" or not payload.get("sub"):
        raise credenciales_invalidas
    return payload["sub"]


@router.get("/artesanos", response_model=list[ArtesanoOut])
def obtener_artesanos(_admin_id: str = Depends(obtener_admin_central_desde_token)):
    filas = listar_artesanos()
    return [{**f, "creado_en": f["creado_en"].isoformat()} for f in filas]


@router.post("/artesanos", response_model=ArtesanoCreadoOut, status_code=status.HTTP_201_CREATED)
def crear_artesano(datos: ArtesanoIn, _admin_id: str = Depends(obtener_admin_central_desde_token)):
    """Da de alta un artesano nuevo: crea su empresa y su usuario admin. Si no se
    manda password_admin, se genera una temporal — esta es la única vez que
    viaja en texto plano, hay que copiarla ahora y pasársela al artesano."""
    password_admin = datos.password_admin or generar_password_temporal()
    try:
        creado = crear_empresa_y_admin(
            nombre_empresa=datos.nombre_empresa,
            rut_empresa=datos.rut_empresa,
            nombre_admin=datos.nombre_admin,
            email_admin=datos.email_admin,
            password_hash=hashear_password(password_admin),
        )
    except ValueError as error:
        raise HTTPException(status.HTTP_409_CONFLICT, str(error))

    return ArtesanoCreadoOut(
        empresa_id=str(creado["empresa_id"]),
        nombre_empresa=datos.nombre_empresa,
        email_admin=datos.email_admin,
        password_admin=password_admin,
    )


@router.put("/artesanos/{empresa_id}", response_model=ArtesanoOut)
def editar_datos_empresa(
    empresa_id: str,
    datos: ArtesanoEditarIn,
    _admin_id: str = Depends(obtener_admin_central_desde_token),
):
    """Edita el nombre y el RUT de la empresa. No toca al usuario admin del
    artesano (nombre, email, contraseña) — eso vive en `usuarios`, no en
    `empresas`, y se cambia con otros endpoints."""
    encontrado = actualizar_datos_empresa(empresa_id, datos.nombre_empresa, datos.rut_empresa)
    if not encontrado:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ese artesano no existe.")
    artesanos = {a["id"]: a for a in listar_artesanos()}
    actualizado = artesanos[empresa_id]
    return {**actualizado, "creado_en": actualizado["creado_en"].isoformat()}


@router.patch("/artesanos/{empresa_id}/estado", status_code=status.HTTP_204_NO_CONTENT)
def cambiar_estado_artesano(
    empresa_id: str,
    datos: CambiarEstadoIn,
    _admin_id: str = Depends(obtener_admin_central_desde_token),
):
    """Activa o desactiva la cuenta del artesano. Desactivada, no puede iniciar
    sesión, pero sus datos (catálogo, clientes, cotizaciones) quedan intactos."""
    encontrado = actualizar_estado_empresa(empresa_id, datos.activo)
    if not encontrado:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ese artesano no existe.")


@router.get("/artesanos/{empresa_id}/vista")
def ver_empresa_solo_lectura(empresa_id: str, _admin_id: str = Depends(obtener_admin_central_desde_token)):
    """
    Vista de solo lectura de los datos de un artesano — para que el admin central
    pueda mirar el catálogo, los clientes y las cotizaciones de una empresa sin
    tener que iniciar sesión como ella. No hay ningún endpoint de escritura acá:
    esto es un panel de consulta, no una forma de operar la empresa por ella.
    """
    artesanos = {a["id"]: a for a in listar_artesanos()}
    artesano = artesanos.get(empresa_id)
    if not artesano:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ese artesano no existe.")
    return {
        "nombre_empresa": artesano["nombre"],
        "clientes": listar_clientes(empresa_id),
        "cotizaciones": listar_cotizaciones(empresa_id),
        "metales": listar_metales(empresa_id),
        "tipos_joya": listar_tipos_joya(empresa_id),
        "impuestos": listar_impuestos(empresa_id),
        "forma_pago": listar_forma_pago(empresa_id),
    }


@router.post("/artesanos/{empresa_id}/restablecer-password", response_model=PasswordRestablecidaOut)
def restablecer_password_artesano(
    empresa_id: str,
    _admin_id: str = Depends(obtener_admin_central_desde_token),
):
    """Genera una contraseña nueva para el usuario admin de ese artesano y la
    devuelve en texto plano — única vez que se ve, hay que copiarla ahora."""
    artesanos = {a["id"]: a for a in listar_artesanos()}
    artesano = artesanos.get(empresa_id)
    if not artesano or not artesano.get("usuario_admin_id"):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ese artesano no existe.")

    password_nueva = generar_password_temporal()
    actualizar_password_usuario(artesano["usuario_admin_id"], hashear_password(password_nueva))
    return PasswordRestablecidaOut(email_admin=artesano["email_admin"], password_nueva=password_nueva)
