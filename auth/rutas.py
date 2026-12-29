"""
Login de usuarios de una empresa.

No hay autorregistro público: las cuentas de empresa (artesano) las crea
el admin central (ver `admin_central/rutas.py`, POST /admin-central/artesanos).
Desde acá cualquier usuario de esa empresa inicia sesión con /auth/login.
La sesión es un JWT — no queda nada guardado en el servidor; el token en sí
mismo contiene el id de usuario, el id de empresa, y el rol, así que cada
endpoint futuro puede usarlo para filtrar todo por `empresa_id` sin volver
a consultar la BD.
"""

import html
import logging
import os

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.security import HTTPAuthorizationCredentials
from auth.seguridad import JWTError

from base_datos.conexion import (
    actualizar_password_usuario,
    obtener_usuario_por_email,
    obtener_usuario_por_id,
)
from correo.envio import enviar_correo

_logger = logging.getLogger(__name__)

from .sesion import borrar_cookie_sesion, esquema_bearer_opcional, extraer_token, poner_cookie_sesion
from .limitador import ip_cliente, limite_por_cuenta, limite_por_ip
from .esquemas import LoginDatos, MensajeOut, OlvidoPasswordIn, RestablecerPasswordIn, Token, UsuarioActual
from .seguridad import (
    LARGO_MINIMO_PASSWORD,
    crear_token,
    crear_token_reset,
    decodificar_token,
    hashear_password,
    huella_coincide,
    validar_token_reset,
    verificar_password,
)

router = APIRouter(prefix="/auth", tags=["autenticación"])



def _token_para_usuario(usuario: dict) -> Token:
    token = crear_token(
        {
            "sub": str(usuario["id"]),
            "empresa_id": str(usuario["empresa_id"]),
            "nombre": usuario["nombre"],
            "email": usuario["email"],
            "rol": usuario["rol"],
        }
    )
    return Token(access_token=token)


@router.post("/login", response_model=Token)
def iniciar_sesion(datos: LoginDatos, request: Request, response: Response):
    ip = ip_cliente(request)
    clave = f"{datos.email.lower()}|{ip}"
    limite_por_cuenta.verificar(clave)
    limite_por_ip.verificar(ip)
    usuario = obtener_usuario_por_email(datos.email)
    if not usuario or not verificar_password(datos.password, usuario["password_hash"]):
        limite_por_cuenta.registrar_fallo(clave)
        limite_por_ip.registrar_fallo(ip)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Email o contraseña incorrectos.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    limite_por_cuenta.limpiar(clave)
    if not usuario["empresa_activa"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Esta cuenta fue desactivada. Contacta al administrador.",
        )
    token = _token_para_usuario(usuario)
    poner_cookie_sesion(response, token.access_token)
    return token


@router.post("/salir", status_code=status.HTTP_204_NO_CONTENT)
def cerrar_sesion(response: Response):
    borrar_cookie_sesion(response)


@router.post("/olvide-password", response_model=MensajeOut)
def olvide_password(datos: OlvidoPasswordIn, request: Request):
    """
    Envía por correo un enlace de un solo uso (vence en 30 minutos) para elegir
    una contraseña nueva. NO cambia la contraseña actual hasta que el dueño del
    correo abre el enlace, así nadie puede dejar fuera a otra persona
    pidiendo la recuperación de su email. Responde siempre el mismo mensaje.
    """
    mensaje_generico = MensajeOut(
        mensaje="Si el email corresponde a una cuenta activa, te enviamos un enlace para crear una contraseña nueva."
    )
    ip = ip_cliente(request)
    limite_por_ip.verificar("reset|" + ip)
    limite_por_ip.registrar_fallo("reset|" + ip)  # cada solicitud cuenta

    usuario = obtener_usuario_por_email(datos.email)
    if not usuario or not usuario["empresa_activa"]:
        return mensaje_generico

    token = crear_token_reset(str(usuario["id"]), usuario["password_hash"])
    base = os.environ.get("APP_URL", "").rstrip("/") or str(request.base_url).rstrip("/")
    enlace = f"{base}/app/?reset={token}"
    try:
        enviar_correo(
            destinatario=datos.email,
            asunto="Recupera tu contraseña — Sistema Cotizador de Joyas",
            cuerpo_html=(
                f"<p>Hola {html.escape(usuario['nombre'])},</p>"
                "<p>Pediste recuperar tu contraseña. Este enlace sirve una sola vez "
                "y vence en 30 minutos:</p>"
                f'<p><a href="{html.escape(enlace)}">Crear una contraseña nueva</a></p>'
                "<p>Si no fuiste tú, ignora este correo: tu contraseña actual sigue igual.</p>"
            ),
        )
    except RuntimeError as error:
        _logger.error("No se pudo enviar el correo de recuperación a %s: %s", datos.email, error)
    return mensaje_generico


@router.post("/restablecer-password", response_model=MensajeOut)
def restablecer_password(datos: RestablecerPasswordIn, request: Request):
    limite_por_ip.verificar("restablecer|" + ip_cliente(request))
    invalido = HTTPException(status.HTTP_400_BAD_REQUEST, "El enlace no es válido o ya venció. Pide uno nuevo.")
    try:
        payload = validar_token_reset(datos.token)
    except JWTError:
        limite_por_ip.registrar_fallo("restablecer|" + ip_cliente(request))
        raise invalido
    if len(datos.password_nueva) < LARGO_MINIMO_PASSWORD:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            f"La contraseña debe tener al menos {LARGO_MINIMO_PASSWORD} caracteres.",
        )
    usuario = obtener_usuario_por_id(payload["sub"])
    if not usuario or not usuario["empresa_activa"] or not huella_coincide(payload, usuario["password_hash"]):
        raise invalido
    actualizar_password_usuario(usuario["id"], hashear_password(datos.password_nueva))
    return MensajeOut(mensaje="Contraseña actualizada. Ya puedes iniciar sesión.")


def obtener_usuario_desde_token(
    request: Request,
    credenciales: HTTPAuthorizationCredentials | None = Depends(esquema_bearer_opcional),
) -> UsuarioActual:
    """
    Dependencia para proteger endpoints futuros: se usa como
    `usuario: UsuarioActual = Depends(obtener_usuario_desde_token)` en cualquier ruta que
    deba filtrar datos por empresa. Valida el JWT (pegado como 'Bearer <token>' en el header
    Authorization) y devuelve el usuario actual.
    """
    credenciales_invalidas = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="No se pudo validar la sesión.",
        headers={"WWW-Authenticate": "Bearer"},
    )
    token = extraer_token(request, credenciales)
    if not token:
        raise credenciales_invalidas
    try:
        payload = decodificar_token(token)
    except JWTError:
        raise credenciales_invalidas

    usuario_id = payload.get("sub")
    empresa_id = payload.get("empresa_id")
    if usuario_id is None or empresa_id is None:
        raise credenciales_invalidas

    # Se revalida contra la BD: si la empresa fue desactivada o cambió el rol,
    # el efecto es inmediato y no al vencer el token.
    usuario = obtener_usuario_por_id(usuario_id)
    if (
        not usuario
        or not usuario["empresa_activa"]
        or str(usuario["empresa_id"]) != str(empresa_id)
    ):
        raise credenciales_invalidas

    return UsuarioActual(
        id=str(usuario["id"]),
        empresa_id=str(usuario["empresa_id"]),
        nombre=usuario["nombre"],
        email=usuario["email"],
        rol=usuario["rol"],
    )


def exigir_admin(usuario: UsuarioActual = Depends(obtener_usuario_desde_token)) -> UsuarioActual:
    """Dependencia para endpoints que solo puede usar el rol 'admin' de la empresa."""
    if usuario.rol != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Esta acción requiere rol de administrador.")
    return usuario


@router.get("/yo", response_model=UsuarioActual)
def quien_soy(usuario: UsuarioActual = Depends(obtener_usuario_desde_token)):
    """Endpoint de prueba: si el token es válido, devuelve los datos del usuario logueado."""
    return usuario
