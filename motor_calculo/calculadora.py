"""
Motor de cálculo de precio. No sabe nada de base de datos, interfaz web ni PDF:
solo recibe números y config, y entrega un precio. Esto es a propósito (pieza
"lego" independiente) para que se pueda probar y reutilizar desde cualquier
parte del sistema (o desde otro sistema, en el futuro).
"""

from dataclasses import dataclass, field
from typing import List

from .formulas_joyas import FORMULAS_DISPONIBLES


@dataclass
class ResultadoCalculo:
    gramos: float
    costo_materiales: float
    costo_piedras: float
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
    dimensiones: dict,
    densidad_metal: float,
    precio_por_gramo: float,
    piedras: List[float],
    mano_obra: float,
    margen_pct: float,
    impuestos: List[dict],
) -> ResultadoCalculo:
    """
    impuestos: lista de dicts como
        [{"id": "iva", "nombre": "IVA", "porcentaje": 19.0, "incluir": True}, ...]
    Cada impuesto se aplica de forma multiplicativa y secuencial, igual que en
    la planilla original (costo * (1+iva%) luego * (1+recargo%), etc.)
    """
    gramos = calcular_gramos(formula_clave, dimensiones, densidad_metal)
    costo_materiales = gramos * precio_por_gramo
    costo_piedras = sum(piedras) if piedras else 0.0

    costo_total_antes_margen = costo_materiales + costo_piedras + mano_obra
    precio_con_margen = costo_total_antes_margen * (1 + margen_pct / 100)

    precio_final = precio_con_margen
    impuestos_aplicados = []
    for impuesto in impuestos:
        if impuesto.get("incluir"):
            precio_final *= (1 + impuesto["porcentaje"] / 100)
        impuestos_aplicados.append(impuesto)

    return ResultadoCalculo(
        gramos=round(gramos, 4),
        costo_materiales=round(costo_materiales),
        costo_piedras=round(costo_piedras),
        mano_obra=round(mano_obra),
        costo_total_antes_margen=round(costo_total_antes_margen),
        precio_con_margen=round(precio_con_margen),
        impuestos_aplicados=impuestos_aplicados,
        precio_sugerido_final=round(precio_final),
    )


def calcular_forma_pago(precio_final: float, cuotas: List[dict]) -> List[dict]:
    """
    cuotas: lista desde config/forma_pago.json, ej.
        [{"nombre": "Primer pago", "porcentaje": 20, "descripcion": "..."}]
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
