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

import logging

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError

from base_datos.conexion import actualizar_password_usuario, obtener_usuario_por_email
from correo.envio import enviar_correo

_logger = logging.getLogger(__name__)

from .esquemas import LoginDatos, MensajeOut, OlvidoPasswordIn, Token, UsuarioActual
from .seguridad import crear_token, decodificar_token, generar_password_temporal, hashear_password, verificar_password

router = APIRouter(prefix="/auth", tags=["autenticación"])

_esquema_bearer = HTTPBearer()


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
def iniciar_sesion(datos: LoginDatos):
    usuario = obtener_usuario_por_email(datos.email)
    if not usuario or not verificar_password(datos.password, usuario["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Email o contraseña incorrectos.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not usuario["empresa_activa"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Esta cuenta fue desactivada. Contacta al administrador.",
        )
    return _token_para_usuario(usuario)


@router.post("/olvide-password", response_model=MensajeOut)
def olvide_password(datos: OlvidoPasswordIn):
    """
    Genera una contraseña nueva y la manda por correo. Responde siempre el
    mismo mensaje exista o no esa cuenta — así nadie puede usar este
    endpoint para averiguar qué emails están registrados. Si el envío del
    correo falla (por ejemplo, Resend no está configurado todavía), no se
    toca la contraseña actual: mejor eso que dejar a alguien con una
    contraseña nueva que nunca le llegó.
    """
    mensaje_generico = MensajeOut(
        mensaje="Si el email corresponde a una cuenta activa, te enviamos una contraseña nueva."
    )
    usuario = obtener_usuario_por_email(datos.email)
    if not usuario or not usuario["empresa_activa"]:
        return mensaje_generico

    password_nueva = generar_password_temporal()
    try:
        enviar_correo(
            destinatario=datos.email,
            asunto="Tu nueva contraseña — Sistema Cotizador de Joyas",
            cuerpo_html=(
                f"<p>Hola {usuario['nombre']},</p>"
                "<p>Pediste recuperar tu contraseña. Esta es tu nueva contraseña temporal:</p>"
                f"<p style=\"font-size:1.3rem; font-weight:bold;\">{password_nueva}</p>"
                "<p>Inicia sesión con ella en el sistema. Si no pediste este cambio, "
                "puedes ignorar este correo — tu contraseña anterior ya no funciona, "
                "así que conviene que avises al administrador.</p>"
            ),
        )
    except RuntimeError as error:
        # Se guarda en los logs de Render para poder diagnosticar (ej. Resend
        # sin dominio verificado solo entrega al email de la cuenta) — al
        # usuario igual le llega el mensaje genérico, nunca el detalle del
        # error, para no filtrar información.
        _logger.error("No se pudo enviar el correo de recuperación a %s: %s", datos.email, error)
        return mensaje_generico

    actualizar_password_usuario(usuario["id"], hashear_password(password_nueva))
    return mensaje_generico


def obtener_usuario_desde_token(
    credenciales: HTTPAuthorizationCredentials = Depends(_esquema_bearer),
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
    try:
        payload = decodificar_token(credenciales.credentials)
    except JWTError:
        raise credenciales_invalidas

    usuario_id = payload.get("sub")
    empresa_id = payload.get("empresa_id")
    if usuario_id is None or empresa_id is None:
        raise credenciales_invalidas

    return UsuarioActual(
        id=usuario_id,
        empresa_id=empresa_id,
        nombre=payload.get("nombre", ""),
        email=payload.get("email", ""),
        rol=payload.get("rol", ""),
    )


@router.get("/yo", response_model=UsuarioActual)
def quien_soy(usuario: UsuarioActual = Depends(obtener_usuario_desde_token)):
    """Endpoint de prueba: si el token es válido, devuelve los datos del usuario logueado."""
    return usuario
