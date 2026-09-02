"""Modelos de datos (Pydantic) para catálogo y cotizaciones."""

from pydantic import BaseModel


class MetalOut(BaseModel):
    id: str
    nombre: str
    densidad: float
    precio_por_gramo: float


class TipoJoyaOut(BaseModel):
    id: str
    nombre: str
    formula_clave: str
    campos_requeridos: list[str]
    descripcion_campos: dict[str, str]


class ImpuestoOut(BaseModel):
    id: str
    nombre: str
    porcentaje: float
    activo_por_defecto: bool


class CuotaOut(BaseModel):
    id: str
    nombre_cuota: str
    porcentaje: float
    descripcion: str | None = None


class ImpuestoSeleccion(BaseModel):
    """Qué impuestos incluir en una cotización puntual (el usuario puede tildar/destildar)."""

    id: str
    incluir: bool


class CalculoCotizacionIn(BaseModel):
    tipo_joya_id: str
    metal_id: str
    dimensiones: dict[str, float]
    piedras: list[float] = []
    mano_obra: float = 0.0
    margen_pct: float = 0.0
    impuestos: list[ImpuestoSeleccion] = []


class ImpuestoAplicado(BaseModel):
    id: str
    nombre: str
    porcentaje: float
    incluir: bool


class CalculoCotizacionOut(BaseModel):
    tipo_joya_nombre: str
    metal_nombre: str
    gramos: float
    costo_materiales: float
    costo_piedras: float
    mano_obra: float
    costo_total_antes_margen: float
    precio_con_margen: float
    impuestos_aplicados: list[ImpuestoAplicado]
    precio_sugerido_final: float
    forma_pago: list[dict]


class GuardarCotizacionIn(CalculoCotizacionIn):
    cliente_id: str | None = None


class CotizacionGuardadaOut(BaseModel):
    id: str
    fecha: str
    total: float
    cliente_nombre: str | None = None
    calculo: CalculoCotizacionOut


class CotizacionResumenOut(BaseModel):
    id: str
    fecha: str
    total: float
    cliente_nombre: str | None = None
