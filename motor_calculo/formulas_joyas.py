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


# Metadata de qué campos de dimensiones pide cada fórmula, y cómo describirlos
# en un formulario. Vive acá (junto al registro FORMULAS_DISPONIBLES) porque
# depende de la fórmula, no de la empresa — cualquier tipo de joya que use
# "calcular_gramos_anillo" pide los mismos campos, sea cual sea su nombre.
METADATA_POR_FORMULA = {
    "calcular_gramos_anillo": {
        "campos_requeridos": ["numero_anillo", "ancho_mm", "alto_mm"],
        "descripcion_campos": {
            "numero_anillo": "Talla/número del anillo (ej. 14)",
            "ancho_mm": "Ancho de la argolla en mm",
            "alto_mm": "Alto/grosor de la argolla en mm",
        },
    },
    "calcular_gramos_pulsera_collar": {
        "campos_requeridos": ["largo_mm", "ancho_mm", "alto_mm"],
        "descripcion_campos": {
            "largo_mm": "Largo total de la pieza en mm",
            "ancho_mm": "Ancho de la pieza en mm",
            "alto_mm": "Alto/grosor de la pieza en mm",
        },
    },
    "calcular_servicio_fijo": {
        "campos_requeridos": ["precio_servicio"],
        "descripcion_campos": {
            "precio_servicio": "Precio fijo del servicio (no usa fórmula de gramaje)",
        },
    },
}


ETIQUETA_POR_FORMULA = {
    "calcular_gramos_anillo": "Anillo (gramaje por talla y grosor)",
    "calcular_gramos_pulsera_collar": "Pulsera o collar (gramaje por largo, ancho y alto)",
    "calcular_servicio_fijo": "Servicio con precio fijo (no calcula gramaje)",
}
