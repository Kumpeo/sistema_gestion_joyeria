"""Modelos de datos (Pydantic) para los datos propios de la empresa (ej. logo)."""

from pydantic import BaseModel


class EmpresaOut(BaseModel):
    id: str
    nombre: str
    rut: str | None = None
    tiene_logo: bool = False
