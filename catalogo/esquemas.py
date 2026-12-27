"""Modelos de datos (Pydantic) para catálogo y cotizaciones."""

from typing import Annotated

from pydantic import BaseModel, Field, field_validator

from motor_calculo.formulas_joyas import FORMULAS_DISPONIBLES


# Cotas para entradas numéricas de cotización: sin negativos ni valores absurdos.
Medida = Annotated[float, Field(ge=0, le=10_000)]          # mm, etc.
Dinero = Annotated[float, Field(ge=0, le=1_000_000_000)]   # CLP
Porcentaje = Annotated[float, Field(ge=0, le=500)]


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


class MetalCotizacionIn(BaseModel):
    """Un metal agregado a la cotización, con su propia medida — una joya puede
    llevar más de uno (ej. anillo dos tonos). Por defecto el peso se calcula
    con la fórmula del tipo de joya a partir de `dimensiones`; si en cambio
    se pesó el metal directo en una balanza, se manda `gramos` y ese valor
    se usa tal cual (`dimensiones` se ignora en ese caso)."""

    metal_id: str
    dimensiones: dict[str, Medida] = Field(default_factory=dict, max_length=20)
    gramos: Annotated[float, Field(gt=0, le=100_000)] | None = None


class PiedraCotizacionIn(BaseModel):
    """Una piedra agregada a la cotización: costo directo, no se calcula con
    fórmula — solo se describe (ej. "Diamante 0.5 ct")."""

    descripcion: Annotated[str, Field(max_length=300)]
    costo: Dinero = 0.0

    @field_validator("descripcion")
    @classmethod
    def descripcion_no_vacia(cls, valor: str) -> str:
        valor = valor.strip()
        if not valor:
            raise ValueError("La descripción de la piedra no puede estar vacía.")
        return valor


class CadenaCotizacionIn(BaseModel):
    """Una cadena agregada a la cotización (ej. para un collar): costo
    directo, igual que una piedra."""

    descripcion: Annotated[str, Field(max_length=300)]
    costo: Dinero = 0.0

    @field_validator("descripcion")
    @classmethod
    def descripcion_no_vacia(cls, valor: str) -> str:
        valor = valor.strip()
        if not valor:
            raise ValueError("La descripción de la cadena no puede estar vacía.")
        return valor


class CalculoCotizacionIn(BaseModel):
    tipo_joya_id: str
    metales: Annotated[list[MetalCotizacionIn], Field(max_length=20)]
    piedras: Annotated[list[PiedraCotizacionIn], Field(max_length=50)] = []
    cadenas: Annotated[list[CadenaCotizacionIn], Field(max_length=20)] = []
    mano_obra: Dinero = 0.0
    margen_pct: Porcentaje = 0.0
    impuestos: list[ImpuestoSeleccion] = []

    @field_validator("metales")
    @classmethod
    def al_menos_un_metal(cls, valor: list) -> list:
        if not valor:
            raise ValueError("Agrega al menos un metal a la cotización.")
        return valor


class ImpuestoAplicado(BaseModel):
    id: str
    nombre: str
    porcentaje: float
    incluir: bool


class MetalCalculadoOut(BaseModel):
    metal_id: str
    metal_nombre: str
    dimensiones: dict[str, float]
    gramos: float
    costo: float


class PiedraCalculadaOut(BaseModel):
    descripcion: str
    costo: float


class CadenaCalculadaOut(BaseModel):
    descripcion: str
    costo: float


class CalculoCotizacionOut(BaseModel):
    tipo_joya_nombre: str
    metales: list[MetalCalculadoOut]
    piedras: list[PiedraCalculadaOut]
    cadenas: list[CadenaCalculadaOut]
    costo_metales: float
    costo_piedras: float
    costo_cadenas: float
    mano_obra: float
    costo_total_antes_margen: float
    precio_con_margen: float
    impuestos_aplicados: list[ImpuestoAplicado]
    precio_sugerido_final: float
    forma_pago: list[dict]


class GuardarCotizacionIn(CalculoCotizacionIn):
    cliente_id: str | None = None
    descripcion: str
    codigo: str | None = None

    @field_validator("descripcion")
    @classmethod
    def descripcion_no_vacia(cls, valor: str) -> str:
        valor = valor.strip()
        if not valor:
            raise ValueError("La descripción de la cotización no puede estar vacía.")
        return valor

    @field_validator("codigo")
    @classmethod
    def codigo_limpio(cls, valor: str | None) -> str | None:
        if valor is None:
            return None
        valor = valor.strip()
        return valor or None


class CotizacionGuardadaOut(BaseModel):
    id: str
    fecha: str
    codigo: str
    descripcion: str
    total: float
    cliente_nombre: str | None = None
    calculo: CalculoCotizacionOut


class CotizacionResumenOut(BaseModel):
    id: str
    fecha: str
    codigo: str
    descripcion: str
    total: float
    cliente_id: str | None = None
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
