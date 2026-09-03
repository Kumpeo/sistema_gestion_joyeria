"""
Fase 3: registro de empresa nueva + login.

Cada empresa se registra una sola vez (crea su fila en `empresas` y su
primer usuario, con rol `admin`). Desde ahí, cualquier usuario de esa
empresa inicia sesión con /auth/login. La sesión es un JWT — no queda
nada guardado en el servidor; el token en sí mismo contiene el id de
usuario, el id de empresa, y el rol, así que cada endpoint futuro puede
usarlo para filtrar todo por `empresa_id` sin volver a consultar la BD.
"""

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError

from base_datos.conexion import crear_empresa_y_admin, obtener_usuario_por_email

from .esquemas import EmpresaRegistro, LoginDatos, Token, UsuarioActual
from .seguridad import crear_token, decodificar_token, hashear_password, verificar_password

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


@router.post("/registro-empresa", response_model=Token, status_code=status.HTTP_201_CREATED)
def registrar_empresa(datos: EmpresaRegistro):
    """Crea una empresa nueva con su primer usuario (admin) y devuelve una sesión ya iniciada."""
    try:
        usuario = crear_empresa_y_admin(
            nombre_empresa=datos.nombre_empresa,
            rut_empresa=datos.rut_empresa,
            nombre_admin=datos.nombre_admin,
            email_admin=datos.email_admin,
            password_hash=hashear_password(datos.password_admin),
        )
    except ValueError as error:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error))

    return _token_para_usuario(usuario)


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
