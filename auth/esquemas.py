"""Modelos de datos (Pydantic) para login y sesión de usuario.

No hay modelo de autorregistro acá: las cuentas de empresa las crea el
admin central (ver admin_central/esquemas.py, ArtesanoIn)."""

from pydantic import BaseModel, EmailStr


class LoginDatos(BaseModel):
    email: EmailStr
    password: str


class OlvidoPasswordIn(BaseModel):
    email: EmailStr


class RestablecerPasswordIn(BaseModel):
    token: str
    password_nueva: str


class MensajeOut(BaseModel):
    mensaje: str


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UsuarioActual(BaseModel):
    """Datos del usuario logueado, extraídos del token — no requiere consultar la BD."""

    id: str
    empresa_id: str
    nombre: str
    email: str
    rol: str
