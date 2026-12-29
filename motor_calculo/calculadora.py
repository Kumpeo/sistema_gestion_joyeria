"""
Motor de cálculo de precio. No sabe nada de base de datos, interfaz web ni PDF:
solo recibe números y config, y entrega un precio. Esto es a propósito (pieza
"lego" independiente) para que se pueda probar y reutilizar desde cualquier
parte del sistema (o desde otro sistema, en el futuro).

Una cotización puede llevar más de un metal (ej. anillo con oro blanco y
oro amarillo), cada uno con su propia medida/dimensiones — pero todos usan
la misma fórmula de gramaje, la del tipo de joya que se está cotizando.
Piedras y cadenas son ítems de costo directo (no se calculan con fórmula),
cada uno con su propia descripción. El margen es uno solo para toda la
cotización, aplicado sobre la suma de metales + piedras + cadenas + mano de
obra — eso da el total sin IVA; los impuestos se aplican después, sobre ese
total, para llegar al precio final.
"""

from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from typing import List

from .formulas_joyas import FORMULAS_DISPONIBLES


def _d(valor) -> Decimal:
    """Convierte a Decimal vía texto (Decimal(0.1) arrastra el error binario del float)."""
    return Decimal(str(valor if valor is not None else 0))


def _clp(valor: Decimal) -> int:
    """Pesos chilenos sin decimales, redondeando .5 hacia arriba (no 'al par' como round())."""
    return int(valor.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


@dataclass
class MetalCalculado:
    gramos: float
    costo: float


@dataclass
class ResultadoCalculo:
    metales: List[MetalCalculado]
    costo_metales: float
    costo_piedras: float
    costo_cadenas: float
    mano_obra: float
    costo_total_antes_margen: float
    precio_con_margen: float
    impuestos_aplicados: List[dict] = field(default_factory=list)
    precio_sugerido_final: float = 0.0


def calcular_gramos(formula_clave: str, dimensiones: dict, densidad: float) -> float:
    """Busca la fórmula correcta según el tipo de joya y la ejecuta."""
    if formula_clave not in FORMULAS_DISPONIBLES:
        raise ValueError(
            f"No existe una fórmula registrada con la clave '{formula_clave}'. "
            f"Revisa config/tipos_joya.json o agrega la función en formulas_joyas.py."
        )
    funcion = FORMULAS_DISPONIBLES[formula_clave]
    return funcion(densidad=densidad, **dimensiones)


def calcular_precio_final(
    formula_clave: str,
    metales: List[dict],
    piedras: List[float],
    cadenas: List[float],
    mano_obra: float,
    margen_pct: float,
    impuestos: List[dict],
) -> ResultadoCalculo:
    """
    metales: lista de dicts como
        [{"densidad": 19.3, "precio_por_gramo": 55000, "dimensiones": {...}}, ...]
        — uno por cada metal que lleva la joya, cada uno con su propia medida.
        Por defecto el peso se calcula con la fórmula del tipo de joya a
        partir de "dimensiones"; si en cambio el metal se pesó directo en
        una balanza (caso real: a veces se pesa el metal y se multiplica
        por el precio, sin pasar por la fórmula de dimensiones), el dict
        puede traer "gramos" con ese peso ya medido, y entonces se usa tal
        cual, ignorando "dimensiones".
    piedras / cadenas: listas de costos directos (uno por cada piedra o
        cadena agregada; la descripción de cada una no le importa al cálculo,
        solo el monto).
    impuestos: lista de dicts como
        [{"id": "iva", "nombre": "IVA", "porcentaje": 19.0, "incluir": True}, ...]
    Cada impuesto se aplica de forma multiplicativa y secuencial, igual que en
    la planilla original (costo * (1+iva%) luego * (1+recargo%), etc.)
    """
    metales_calculados = []
    costo_metales = Decimal(0)
    for metal in metales:
        if formula_clave == "calcular_servicio_fijo":
            # Un servicio (arreglo, limpieza) es un precio fijo: no pesa metal ni
            # se multiplica por el precio por gramo.
            gramos = Decimal(0)
            costo = _d(metal["dimensiones"]["precio_servicio"])
        else:
            if metal.get("gramos") is not None:
                gramos = _d(metal["gramos"])
            else:
                gramos = _d(calcular_gramos(formula_clave, metal["dimensiones"], metal["densidad"]))
            costo = gramos * _d(metal["precio_por_gramo"])
        metales_calculados.append(
            MetalCalculado(gramos=float(gramos.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)), costo=_clp(costo))
        )
        costo_metales += costo

    costo_piedras = sum((_d(x) for x in piedras), Decimal(0)) if piedras else Decimal(0)
    costo_cadenas = sum((_d(x) for x in cadenas), Decimal(0)) if cadenas else Decimal(0)

    costo_total_antes_margen = costo_metales + costo_piedras + costo_cadenas + _d(mano_obra)
    precio_con_margen = costo_total_antes_margen * (1 + _d(margen_pct) / 100)

    precio_final = precio_con_margen
    impuestos_aplicados = []
    for impuesto in impuestos:
        if impuesto.get("incluir"):
            precio_final *= 1 + _d(impuesto["porcentaje"]) / 100
        impuestos_aplicados.append(impuesto)

    return ResultadoCalculo(
        metales=metales_calculados,
        costo_metales=_clp(costo_metales),
        costo_piedras=_clp(costo_piedras),
        costo_cadenas=_clp(costo_cadenas),
        mano_obra=_clp(_d(mano_obra)),
        costo_total_antes_margen=_clp(costo_total_antes_margen),
        precio_con_margen=_clp(precio_con_margen),
        impuestos_aplicados=impuestos_aplicados,
        precio_sugerido_final=_clp(precio_final),
    )


def calcular_forma_pago(precio_final: float, cuotas: List[dict]) -> List[dict]:
    """
    cuotas: lista desde config/forma_pago.json (o forma_pago_config, ya
        ordenada por `orden` — Primer pago, Segundo pago, Tercer pago...),
        ej. [{"nombre": "Primer pago", "porcentaje": 20, "descripcion": "..."}]
    """
    resultado = []
    total = _d(precio_final)
    acumulado = 0
    for i, cuota in enumerate(cuotas):
        if i == len(cuotas) - 1 and sum(_d(c["porcentaje"]) for c in cuotas) == 100:
            monto = _clp(total) - acumulado  # la última cuota absorbe el redondeo: la suma calza exacto
        else:
            monto = _clp(total * _d(cuota["porcentaje"]) / 100)
        acumulado += monto
        resultado.append({
            "nombre": cuota["nombre"],
            "descripcion": cuota.get("descripcion", ""),
            "porcentaje": cuota["porcentaje"],
            "monto": monto,
        })
    return resultado
