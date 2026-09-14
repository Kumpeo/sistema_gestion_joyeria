"""Modelos de datos (Pydantic) para el maestro de Productos (stock de piezas terminadas)."""

from pydantic import BaseModel, field_validator

ESTADOS_VALIDOS = ("en_stock", "vendido")


class ProductoIn(BaseModel):
    nombre: str
    descripcion: str | None = None
    codigo: str | None = None
    costo: float | None = None
    precio_venta: float | None = None
    stock: int = 1
    estado: str = "en_stock"

    @field_validator("nombre")
    @classmethod
    def nombre_no_vacio(cls, valor: str) -> str:
        valor = valor.strip()
        if not valor:
            raise ValueError("El nombre del producto no puede estar vacío.")
        return valor

    @field_validator("estado")
    @classmethod
    def estado_valido(cls, valor: str) -> str:
        if valor not in ESTADOS_VALIDOS:
            raise ValueError(f"El estado debe ser uno de: {', '.join(ESTADOS_VALIDOS)}.")
        return valor

    @field_validator("stock")
    @classmethod
    def stock_no_negativo(cls, valor: int) -> int:
        if valor < 0:
            raise ValueError("El stock no puede ser negativo.")
        return valor


class ProductoDesdeCotizacionIn(BaseModel):
    """Al enviar una cotización ya calculada a stock, por ahora lo único que
    se pide es cuántas unidades entran — el resto (nombre, costo, precio) se
    precarga desde la cotización y se puede ajustar después."""

    stock: int = 1

    @field_validator("stock")
    @classmethod
    def stock_no_negativo(cls, valor: int) -> int:
        if valor < 0:
            raise ValueError("El stock no puede ser negativo.")
        return valor


class ProductoOut(BaseModel):
    id: str
    nombre: str
    descripcion: str | None = None
    codigo: str | None = None
    costo: float | None = None
    precio_venta: float | None = None
    stock: int
    estado: str
    cotizacion_origen_id: str | None = None
    cotizacion_origen_codigo: str | None = None
    creado_en: str
