"""
Fórmulas de cálculo de gramaje por tipo de joya.

Cada función recibe las dimensiones de la joya y la densidad del metal elegido,
y retorna los gramos estimados de metal necesarios.

Para agregar un tipo de joya nuevo:
  1. Escribir una función nueva aquí, con la firma calcular_gramos_xxx(**dimensiones, densidad).
  2. Agregar una entrada en config/tipos_joya.json apuntando a esa función (campo "formula_clave").
No es necesario tocar ningún otro archivo del sistema.
"""


def calcular_gramos_anillo(numero_anillo: float, ancho_mm: float, alto_mm: float,
                            densidad: float) -> float:
    """
    Réplica de la fórmula usada históricamente en la planilla Excel del negocio.

    circunferencia (mm) = numero_anillo + 40 + (ancho * alto)
    volumen (mm3)       = circunferencia * ancho * alto
    gramos               = volumen * densidad
    """
    circunferencia = numero_anillo + 40 + (ancho_mm * alto_mm)
    volumen = circunferencia * ancho_mm * alto_mm
    return volumen * densidad


def calcular_gramos_pulsera_collar(largo_mm: float, ancho_mm: float, alto_mm: float,
                                    densidad: float) -> float:
    """
    Para pulseras y collares se usa el largo real de la pieza en vez de la
    fórmula de talla de anillo.

    volumen (mm3) = largo * ancho * alto
    gramos         = volumen * densidad
    """
    volumen = largo_mm * ancho_mm * alto_mm
    return volumen * densidad


def calcular_servicio_fijo(precio_servicio: float, **_ignorados) -> float:
    """
    Arreglos y limpiezas no usan fórmula de gramaje: son un precio fijo de
    catálogo de servicios. Se acepta **_ignorados para que la función tenga
    la misma forma de llamada que las demás (compatibilidad con el motor).
    """
    return precio_servicio


# Registro central: conecta el "formula_clave" de config/tipos_joya.json
# con la función real. Si agregas una función nueva, agrégala también aquí.
FORMULAS_DISPONIBLES = {
    "calcular_gramos_anillo": calcular_gramos_anillo,
    "calcular_gramos_pulsera_collar": calcular_gramos_pulsera_collar,
    "calcular_servicio_fijo": calcular_servicio_fijo,
}
