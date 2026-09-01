"""Modelos de datos (Pydantic) para registro, login y sesión de usuario."""

from pydantic import BaseModel, EmailStr, Field


class EmpresaRegistro(BaseModel):
    """Datos para crear una empresa nueva junto con su primer usuario (admin)."""

    nombre_empresa: str = Field(min_length=2)
    rut_empresa: str | None = None
    nombre_admin: str = Field(min_length=2)
    email_admin: EmailStr
    password_admin: str = Field(min_length=8)


class LoginDatos(BaseModel):
    email: EmailStr
    password: str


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
