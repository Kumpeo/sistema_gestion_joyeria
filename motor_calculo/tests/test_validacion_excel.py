"""
Valida el motor de cálculo contra números reales tomados del Excel histórico
del negocio (ppto_joyas.xlsx). Si alguien cambia una fórmula sin querer, estas
pruebas deberían fallar y avisar.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from motor_calculo.calculadora import calcular_gramos, calcular_precio_final, calcular_forma_pago


def test_gramos_anillo_1_valeria():
    # Anillo con diamantes: numero 14, ancho 3.5mm, alto 2mm, factor histórico 0.01553
    gramos = calcular_gramos(
        "calcular_gramos_anillo",
        {"numero_anillo": 14, "ancho_mm": 3.5, "alto_mm": 2},
        densidad=0.01553,
    )
    # Valor real cacheado en el Excel (celda L86): 6.63131
    assert round(gramos, 4) == 6.6313, f"Esperado ~6.6313, obtuve {gramos}"


def test_gramos_pulsera_pamela():
    # Este segundo ítem en el Excel NO usaba la fórmula de talla de anillo:
    # el "Cm" (160) estaba escrito directo, no calculado desde el número de
    # anillo. Corresponde a nuestra fórmula de pulsera/collar (largo directo).
    gramos = calcular_gramos(
        "calcular_gramos_pulsera_collar",
        {"largo_mm": 160, "ancho_mm": 8, "alto_mm": 1},
        densidad=0.01553,
    )
    # Valor real cacheado en el Excel (celda O86): 19.8784
    assert round(gramos, 4) == 19.8784, f"Esperado ~19.8784, obtuve {gramos}"


def test_gramos_con_densidades_reales_por_metal():
    # Mismo anillo, ahora con las densidades reales que nos diste (no el factor
    # único 0.01553 que usaba el Excel antiguo). Solo valida que el sistema
    # calcula distinto peso según el metal, como corresponde.
    dimensiones = {"numero_anillo": 14, "ancho_mm": 3.5, "alto_mm": 2}
    gramos_oro_blanco = calcular_gramos("calcular_gramos_anillo", dimensiones, densidad=0.01480)
    gramos_platino = calcular_gramos("calcular_gramos_anillo", dimensiones, densidad=0.02100)
    assert gramos_platino > gramos_oro_blanco, "El platino (más denso) debe pesar más que el oro blanco a igual volumen"


def test_precio_final_con_piedras_mano_obra_e_impuestos():
    resultado = calcular_precio_final(
        formula_clave="calcular_gramos_anillo",
        metales=[{
            "dimensiones": {"numero_anillo": 14, "ancho_mm": 3.5, "alto_mm": 2},
            "densidad": 0.01480,
            "precio_por_gramo": 100400,
        }],
        piedras=[196000],  # 40 diamantes x 4900, como en el ejemplo real
        cadenas=[],
        mano_obra=100000,
        margen_pct=30,
        impuestos=[
            {"id": "iva", "nombre": "IVA", "porcentaje": 19.0, "incluir": True},
            {"id": "recargo_metales_preciosos", "nombre": "Recargo metales preciosos",
             "porcentaje": 15.0, "incluir": False},
        ],
    )
    # El precio con IVA incluido y recargo NO incluido debe ser mayor al costo base
    assert resultado.precio_sugerido_final > resultado.costo_total_antes_margen
    # Si el recargo no está incluido, no debe afectar el resultado
    assert resultado.impuestos_aplicados[1]["incluir"] is False


def test_precio_final_con_dos_metales_y_cadena():
    # Anillo dos tonos: mismo tipo de joya, dos metales distintos, cada uno
    # con su propia medida — más una cadena, para probar que ambos ítems se
    # suman al costo total antes del margen.
    resultado = calcular_precio_final(
        formula_clave="calcular_gramos_anillo",
        metales=[
            {
                "dimensiones": {"numero_anillo": 14, "ancho_mm": 2, "alto_mm": 2},
                "densidad": 0.01480,
                "precio_por_gramo": 100000,
            },
            {
                "dimensiones": {"numero_anillo": 14, "ancho_mm": 1.5, "alto_mm": 2},
                "densidad": 0.01930,
                "precio_por_gramo": 55000,
            },
        ],
        piedras=[],
        cadenas=[30000],
        mano_obra=0,
        margen_pct=0,
        impuestos=[],
    )
    assert len(resultado.metales) == 2
    assert resultado.costo_metales > 0
    assert resultado.costo_cadenas == 30000
    esperado = resultado.costo_metales + resultado.costo_cadenas
    assert resultado.costo_total_antes_margen == round(esperado)


def test_metal_con_peso_directo_en_gramos():
    # Caso real: a veces el metal se pesa directo en una balanza y se
    # multiplica por el precio, sin pasar por la fórmula de dimensiones.
    resultado = calcular_precio_final(
        formula_clave="calcular_gramos_anillo",
        metales=[
            {"gramos": 5.0, "densidad": 0.01480, "precio_por_gramo": 100000},
        ],
        piedras=[],
        cadenas=[],
        mano_obra=0,
        margen_pct=0,
        impuestos=[],
    )
    assert resultado.metales[0].gramos == 5.0
    assert resultado.costo_metales == 500000


def test_forma_pago_suma_100_por_ciento():
    cuotas = [
        {"nombre": "Primer pago", "porcentaje": 20, "descripcion": "Aprobado el presupuesto"},
        {"nombre": "Segundo pago", "porcentaje": 40, "descripcion": "Prueba"},
        {"nombre": "Tercer pago", "porcentaje": 40, "descripcion": "Entrega"},
    ]
    resultado = calcular_forma_pago(1000000, cuotas)
    total = sum(c["monto"] for c in resultado)
    assert total == 1000000


def test_arreglo_limpieza_precio_fijo():
    gramos_o_precio = calcular_gramos(
        "calcular_servicio_fijo",
        {"precio_servicio": 35500},
        densidad=0,  # no se usa, pero la firma lo exige
    )
    assert gramos_o_precio == 35500


if __name__ == "__main__":
    import traceback
    tests = [v for k, v in list(globals().items()) if k.startswith("test_")]
    ok, fallidas = 0, 0
    for t in tests:
        try:
            t()
            print(f"OK   - {t.__name__}")
            ok += 1
        except AssertionError as e:
            print(f"FAIL - {t.__name__}: {e}")
            fallidas += 1
        except Exception:
            print(f"ERROR - {t.__name__}")
            traceback.print_exc()
            fallidas += 1
    print(f"\n{ok} pruebas OK, {fallidas} fallidas")
