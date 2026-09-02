"""Modelos de datos (Pydantic) para clientes."""

from pydantic import BaseModel


class ClienteIn(BaseModel):
    nombre: str
    telefono: str | None = None
    email: str | None = None
    direccion: str | None = None
    rut: str | None = None


class ClienteOut(BaseModel):
    id: str
    nombre: str
    telefono: str | None = None
    email: str | None = None
    direccion: str | None = None
    rut: str | None = None
