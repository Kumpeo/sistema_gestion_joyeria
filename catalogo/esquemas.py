"""Modelos de datos (Pydantic) para catálogo y cotizaciones."""

from pydantic import BaseModel, field_validator

from motor_calculo.formulas_joyas import FORMULAS_DISPONIBLES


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
    tiene_imagen: bool = False
class MetalIn(BaseModel):
    nombre: str
    densidad: float
    precio_por_gramo: float

    @field_validator("nombre")
    @classmethod
    def nombre_no_vacio(cls, valor: str) -> str:
        valor = valor.strip()
        if not valor:
            raise ValueError("El nombre del metal no puede estar vacío.")
        return valor

    @field_validator("densidad")
    @classmethod
    def densidad_positiva(cls, valor: float) -> float:
        if valor <= 0:
            raise ValueError("La densidad debe ser mayor a cero.")
        return valor

    @field_validator("precio_por_gramo")
    @classmethod
    def precio_no_negativo(cls, valor: float) -> float:
        if valor < 0:
            raise ValueError("El precio por gramo no puede ser negativo.")
        return valor


class TipoJoyaIn(BaseModel):
    nombre: str
    formula_clave: str

    @field_validator("nombre")
    @classmethod
    def nombre_no_vacio(cls, valor: str) -> str:
        valor = valor.strip()
        if not valor:
            raise ValueError("El nombre del tipo de joya no puede estar vacío.")
        return valor

    @field_validator("formula_clave")
    @classmethod
    def formula_valida(cls, valor: str) -> str:
        if valor not in FORMULAS_DISPONIBLES:
            raise ValueError(
                f"La fórmula '{valor}' no existe. Opciones válidas: {', '.join(FORMULAS_DISPONIBLES)}."
            )
        return valor


class ImpuestoIn(BaseModel):
    nombre: str
    porcentaje: float
    activo_por_defecto: bool = False

    @field_validator("nombre")
    @classmethod
    def nombre_no_vacio(cls, valor: str) -> str:
        valor = valor.strip()
        if not valor:
            raise ValueError("El nombre del impuesto no puede estar vacío.")
        return valor

    @field_validator("porcentaje")
    @classmethod
    def porcentaje_valido(cls, valor: float) -> float:
        if valor < 0:
            raise ValueError("El porcentaje no puede ser negativo.")
        return valor


class CuotaIn(BaseModel):
    nombre_cuota: str
    porcentaje: float
    descripcion: str | None = None

    @field_validator("nombre_cuota")
    @classmethod
    def nombre_no_vacio(cls, valor: str) -> str:
        valor = valor.strip()
        if not valor:
            raise ValueError("El nombre de la cuota no puede estar vacío.")
        return valor

    @field_validator("porcentaje")
    @classmethod
    def porcentaje_valido(cls, valor: float) -> float:
        if valor < 0:
            raise ValueError("El porcentaje no puede ser negativo.")
        return valor


class FormulaDisponibleOut(BaseModel):
    clave: str
    etiqueta: str
    campos_requeridos: list[str]
    descripcion_campos: dict[str, str]
