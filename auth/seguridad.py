"""
Utilidades de seguridad: hashing de contraseñas y JWT (tokens de sesión).

No hay ningún secreto escrito en el código — la clave para firmar los JWT
se lee de la variable de entorno JWT_SECRET_KEY (configurada en Render,
igual que DATABASE_URL). Si falta, el error solo aparece al intentar
crear o validar un token, no al arrancar la aplicación.
"""

import os
import secrets
import string
from datetime import datetime, timedelta, timezone

import jwt
from jwt import PyJWTError as JWTError  # noqa: F401  (las rutas importan JWTError desde aquí)
from passlib.context import CryptContext

ALGORITMO = "HS256"
MINUTOS_EXPIRACION_TOKEN = 60 * 12  # el token de sesión dura 12 horas

_contexto_password = CryptContext(schemes=["bcrypt"], deprecated="auto")

# Sin 0/O ni 1/l/I — para que una contraseña generada no se preste a confusión
# cuando se dicta o se copia a mano. La usan tanto el admin central (alta y
# reseteo de artesanos) como la recuperación por correo de auth/rutas.py.
_ALFABETO_PASSWORD = "".join(c for c in string.ascii_letters + string.digits if c not in "0O1lI")


def generar_password_temporal() -> str:
    return "".join(secrets.choice(_ALFABETO_PASSWORD) for _ in range(10))


def hashear_password(password: str) -> str:
    """Convierte una contraseña en texto plano en un hash seguro para guardar en la BD."""
    return _contexto_password.hash(password)


def verificar_password(password: str, password_hash: str) -> bool:
    """Compara una contraseña en texto plano contra el hash guardado en la BD."""
    return _contexto_password.verify(password, password_hash)


def _obtener_clave_secreta() -> str:
    clave = os.environ.get("JWT_SECRET_KEY")
    if not clave:
        raise RuntimeError(
            "Falta la variable de entorno JWT_SECRET_KEY. "
            "En Render: Environment -> Add variable -> JWT_SECRET_KEY "
            "(una cadena larga y aleatoria, usada para firmar las sesiones)."
        )
    if len(clave) < 32:
        raise RuntimeError("JWT_SECRET_KEY es demasiado corta: usa al menos 32 caracteres aleatorios.")
    return clave


def crear_token(datos: dict) -> str:
    """Crea un JWT firmado a partir de un diccionario de datos (debe incluir 'sub')."""
    expiracion = datetime.now(timezone.utc) + timedelta(minutes=MINUTOS_EXPIRACION_TOKEN)
    payload = {**datos, "exp": expiracion}
    return jwt.encode(payload, _obtener_clave_secreta(), algorithm=ALGORITMO)


def decodificar_token(token: str) -> dict:
    """Devuelve el contenido del token si es válido; lanza JWTError si no lo es o expiró."""
    return jwt.decode(token, _obtener_clave_secreta(), algorithms=[ALGORITMO])


# --- Recuperación de contraseña por enlace de un solo uso ---------------------
# El token vive 30 minutos y lleva una "huella" del hash de contraseña actual:
# en cuanto la contraseña cambia (con este mismo enlace o por otra vía), la
# huella deja de coincidir y el enlace queda inservible. No requiere tabla nueva.

import hashlib

MINUTOS_EXPIRACION_RESET = 30
LARGO_MINIMO_PASSWORD = 10


def _huella(password_hash: str) -> str:
    return hashlib.sha256(password_hash.encode()).hexdigest()[:16]


def crear_token_reset(usuario_id: str, password_hash: str) -> str:
    payload = {
        "sub": usuario_id,
        "tipo": "reset",
        "h": _huella(password_hash),
        "exp": datetime.now(timezone.utc) + timedelta(minutes=MINUTOS_EXPIRACION_RESET),
    }
    return jwt.encode(payload, _obtener_clave_secreta(), algorithm=ALGORITMO)


def validar_token_reset(token: str) -> dict:
    """Devuelve el payload si es un token de reseteo vigente; lanza JWTError si no."""
    payload = decodificar_token(token)
    if payload.get("tipo") != "reset" or not payload.get("sub") or not payload.get("h"):
        raise JWTError("token de reseteo inválido")
    return payload


def huella_coincide(payload: dict, password_hash: str) -> bool:
    return secrets.compare_digest(payload["h"], _huella(password_hash))
