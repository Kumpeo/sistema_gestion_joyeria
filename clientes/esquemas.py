"""Modelos de datos (Pydantic) para clientes."""

from pydantic import BaseModel, field_validator


class ClienteIn(BaseModel):
    nombre: str
    telefono: str | None = None
    email: str | None = None
    direccion: str | None = None
    rut: str | None = None

    @field_validator("nombre")
    @classmethod
    def nombre_no_vacio(cls, valor: str) -> str:
        valor = valor.strip()
        if not valor:
            raise ValueError("El nombre del cliente no puede estar vacío.")
        return valor


class ClienteOut(BaseModel):
    id: str
    nombre: str
    telefono: str | None = None
    email: str | None = None
    direccion: str | None = None
    rut: str | None = None
