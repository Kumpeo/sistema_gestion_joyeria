"""Modelos de datos (Pydantic) para materiales."""

from pydantic import BaseModel, field_validator


class MaterialIn(BaseModel):
    nombre: str
    descripcion: str | None = None
    unidad_medida: str | None = None
    costo_unitario: float | None = None
    proveedor_id: str | None = None
    notas: str | None = None

    @field_validator("nombre")
    @classmethod
    def nombre_no_vacio(cls, valor: str) -> str:
        valor = valor.strip()
        if not valor:
            raise ValueError("El nombre del material no puede estar vacío.")
        return valor


class MaterialOut(BaseModel):
    id: str
    nombre: str
    descripcion: str | None = None
    unidad_medida: str | None = None
    costo_unitario: float | None = None
    proveedor_id: str | None = None
    notas: str | None = None
