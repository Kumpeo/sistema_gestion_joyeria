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

from jose import JWTError, jwt
from passlib.context import CryptContext

ALGORITMO = "HS256"
MINUTOS_EXPIRACION_TOKEN = 60 * 24 * 7  # el token de sesión dura 7 días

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
    return clave


def crear_token(datos: dict) -> str:
    """Crea un JWT firmado a partir de un diccionario de datos (debe incluir 'sub')."""
    expiracion = datetime.now(timezone.utc) + timedelta(minutes=MINUTOS_EXPIRACION_TOKEN)
    payload = {**datos, "exp": expiracion}
    return jwt.encode(payload, _obtener_clave_secreta(), algorithm=ALGORITMO)


def decodificar_token(token: str) -> dict:
    """Devuelve el contenido del token si es válido; lanza JWTError si no lo es o expiró."""
    return jwt.decode(token, _obtener_clave_secreta(), algorithms=[ALGORITMO])
