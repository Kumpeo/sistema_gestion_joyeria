"""
Sesión en cookie HttpOnly.

El token ya no vive en localStorage (un XSS podía leerlo): viaja en una cookie
HttpOnly + Secure + SameSite=Strict que JavaScript no puede ver. Como el
navegador envía la cookie solo, las peticiones que modifican datos exigen además
la cabecera `X-Requested-With: fetch` (defensa extra contra CSRF). El header
`Authorization: Bearer` sigue aceptándose para clientes de API.
"""

import os

from fastapi import HTTPException, Request, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .seguridad import MINUTOS_EXPIRACION_TOKEN

NOMBRE_COOKIE = "sesion"
esquema_bearer_opcional = HTTPBearer(auto_error=False)
_METODOS_SEGUROS = {"GET", "HEAD", "OPTIONS"}


def _cookie_segura() -> bool:
    return os.environ.get("ENTORNO", "produccion") != "desarrollo"


def poner_cookie_sesion(response: Response, token: str) -> None:
    response.set_cookie(
        NOMBRE_COOKIE, token,
        max_age=MINUTOS_EXPIRACION_TOKEN * 60,
        httponly=True, secure=_cookie_segura(), samesite="strict", path="/",
    )


def borrar_cookie_sesion(response: Response) -> None:
    response.delete_cookie(NOMBRE_COOKIE, path="/", httponly=True, secure=_cookie_segura(), samesite="strict")


def extraer_token(request: Request, credenciales: HTTPAuthorizationCredentials | None) -> str | None:
    """Token del header Authorization (clientes API) o de la cookie de sesión."""
    if credenciales:
        return credenciales.credentials
    token = request.cookies.get(NOMBRE_COOKIE)
    if token and request.method not in _METODOS_SEGUROS:
        if request.headers.get("x-requested-with") != "fetch":
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Petición no permitida.")
    return token
