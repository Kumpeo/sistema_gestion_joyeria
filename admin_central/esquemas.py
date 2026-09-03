"""Modelos de datos (Pydantic) para el admin central."""

from pydantic import BaseModel, EmailStr, Field


class AdminCentralBootstrap(BaseModel):
    """Solo se usa una vez, para crear la primera (y única) cuenta de admin central."""

    nombre: str = Field(min_length=2)
    email: EmailStr
    password: str = Field(min_length=8)


class AdminCentralLogin(BaseModel):
    email: EmailStr
    password: str


class ArtesanoIn(BaseModel):
    """Datos para dar de alta a un artesano (una empresa + su usuario admin)."""

    nombre_empresa: str = Field(min_length=2)
    rut_empresa: str | None = None
    nombre_admin: str = Field(min_length=2)
    email_admin: EmailStr
    password_admin: str | None = Field(default=None, min_length=8)


class ArtesanoCreadoOut(BaseModel):
    """Se devuelve una sola vez, justo después de crear la cuenta — es la única
    oportunidad de ver la contraseña en texto plano si se generó automáticamente."""

    empresa_id: str
    nombre_empresa: str
    email_admin: str
    password_admin: str


class ArtesanoOut(BaseModel):
    id: str
    nombre: str
    rut: str | None = None
    activo: bool
    creado_en: str
    email_admin: str | None = None
    nombre_admin: str | None = None


class ArtesanoEditarIn(BaseModel):
    """Datos editables de la empresa de un artesano — no toca el usuario admin
    (nombre, email, contraseña); para eso están los otros endpoints."""

    nombre_empresa: str = Field(min_length=2)
    rut_empresa: str | None = None


class CambiarEstadoIn(BaseModel):
    activo: bool


class PasswordRestablecidaOut(BaseModel):
    email_admin: str
    password_nueva: str
