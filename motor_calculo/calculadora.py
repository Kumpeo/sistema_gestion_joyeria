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
from typing import List

from .formulas_joyas import FORMULAS_DISPONIBLES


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
    costo_metales = 0.0
    for metal in metales:
        if metal.get("gramos") is not None:
            gramos = metal["gramos"]
        else:
            gramos = calcular_gramos(formula_clave, metal["dimensiones"], metal["densidad"])
        costo = gramos * metal["precio_por_gramo"]
        metales_calculados.append(MetalCalculado(gramos=round(gramos, 4), costo=round(costo)))
        costo_metales += costo

    costo_piedras = sum(piedras) if piedras else 0.0
    costo_cadenas = sum(cadenas) if cadenas else 0.0

    costo_total_antes_margen = costo_metales + costo_piedras + costo_cadenas + mano_obra
    precio_con_margen = costo_total_antes_margen * (1 + margen_pct / 100)

    precio_final = precio_con_margen
    impuestos_aplicados = []
    for impuesto in impuestos:
        if impuesto.get("incluir"):
            precio_final *= (1 + impuesto["porcentaje"] / 100)
        impuestos_aplicados.append(impuesto)

    return ResultadoCalculo(
        metales=metales_calculados,
        costo_metales=round(costo_metales),
        costo_piedras=round(costo_piedras),
        costo_cadenas=round(costo_cadenas),
        mano_obra=round(mano_obra),
        costo_total_antes_margen=round(costo_total_antes_margen),
        precio_con_margen=round(precio_con_margen),
        impuestos_aplicados=impuestos_aplicados,
        precio_sugerido_final=round(precio_final),
    )


def calcular_forma_pago(precio_final: float, cuotas: List[dict]) -> List[dict]:
    """
    cuotas: lista desde config/forma_pago.json (o forma_pago_config, ya
        ordenada por `orden` — Primer pago, Segundo pago, Tercer pago...),
        ej. [{"nombre": "Primer pago", "porcentaje": 20, "descripcion": "..."}]
    """
    resultado = []
    for cuota in cuotas:
        monto = precio_final * (cuota["porcentaje"] / 100)
        resultado.append({
            "nombre": cuota["nombre"],
            "descripcion": cuota.get("descripcion", ""),
            "porcentaje": cuota["porcentaje"],
            "monto": round(monto),
        })
    return resultado
