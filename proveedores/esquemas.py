"""Modelos de datos (Pydantic) para proveedores."""

from pydantic import BaseModel, field_validator


class ProveedorIn(BaseModel):
    nombre: str
    rut: str | None = None
    telefono: str | None = None
    email: str | None = None
    direccion: str | None = None
    notas: str | None = None

    @field_validator("nombre")
    @classmethod
    def nombre_no_vacio(cls, valor: str) -> str:
        valor = valor.strip()
        if not valor:
            raise ValueError("El nombre del proveedor no puede estar vacío.")
        return valor


class ProveedorOut(BaseModel):
    id: str
    nombre: str
    rut: str | None = None
    telefono: str | None = None
    email: str | None = None
    direccion: str | None = None
    notas: str | None = None
