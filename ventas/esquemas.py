"""Modelos de datos (Pydantic) para el módulo de Ventas."""

from pydantic import BaseModel, field_validator, model_validator

MEDIOS_PAGO_VALIDOS = ("redcompra", "efectivo", "transferencia", "otro")


class CuotaVentaIn(BaseModel):
    """Una cuota del plan de pago de una venta en efectivo/transferencia/otro
    (Redcompra no lleva cuotas: se paga en un solo movimiento)."""

    numero: int
    monto: float
    fecha_vencimiento: str | None = None  # "YYYY-MM-DD"

    @field_validator("monto")
    @classmethod
    def monto_positivo(cls, valor: float) -> float:
        if valor <= 0:
            raise ValueError("El monto de la cuota debe ser mayor a cero.")
        return valor


class VentaIn(BaseModel):
    cliente_id: str | None = None
    producto_id: str | None = None
    cotizacion_id: str | None = None
    descripcion: str | None = None
    total: float
    medio_pago: str
    codigo_transaccion: str | None = None
    cuotas: list[CuotaVentaIn] = []

    @field_validator("total")
    @classmethod
    def total_positivo(cls, valor: float) -> float:
        if valor <= 0:
            raise ValueError("El total de la venta debe ser mayor a cero.")
        return valor

    @field_validator("medio_pago")
    @classmethod
    def medio_pago_valido(cls, valor: str) -> str:
        if valor not in MEDIOS_PAGO_VALIDOS:
            raise ValueError(f"El medio de pago debe ser uno de: {', '.join(MEDIOS_PAGO_VALIDOS)}.")
        return valor

    @model_validator(mode="after")
    def validar_segun_medio_pago(self) -> "VentaIn":
        if self.medio_pago == "redcompra":
            if not self.codigo_transaccion or not self.codigo_transaccion.strip():
                raise ValueError("Falta el código de transacción de la Redcompra.")
            if self.cuotas:
                raise ValueError("Una venta pagada con Redcompra no lleva cuotas — se paga de una vez.")
        else:
            if not self.cuotas:
                raise ValueError(
                    "Agrega al menos una cuota — solo Redcompra se paga en un único movimiento."
                )
            suma_cuotas = round(sum(c.monto for c in self.cuotas))
            if abs(suma_cuotas - round(self.total)) > 1:
                raise ValueError(
                    f"La suma de las cuotas (${suma_cuotas}) no coincide con el total de la venta (${round(self.total)})."
                )
        return self


class CuotaVentaOut(BaseModel):
    id: str
    numero: int
    monto: float
    fecha_vencimiento: str | None = None
    pagada: bool
    fecha_pago: str | None = None


class VentaOut(BaseModel):
    id: str
    cliente_id: str | None = None
    cliente_nombre: str | None = None
    producto_id: str | None = None
    producto_nombre: str | None = None
    cotizacion_id: str | None = None
    cotizacion_codigo: str | None = None
    descripcion: str | None = None
    total: float
    medio_pago: str
    estado_pago: str
    codigo_transaccion: str | None = None
    fecha: str
    cuotas: list[CuotaVentaOut] = []
    monto_pendiente: float = 0.0


class MarcarCuotaIn(BaseModel):
    pagada: bool


class ResumenCobrosOut(BaseModel):
    pendiente_total: float
    cuotas_vencidas: int
