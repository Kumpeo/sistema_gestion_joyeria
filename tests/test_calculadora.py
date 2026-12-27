from motor_calculo.calculadora import calcular_forma_pago, calcular_precio_final

IVA = {"id": "iva", "nombre": "IVA", "porcentaje": 19.0, "incluir": True}


def _anillo(**extra):
    base = dict(
        formula_clave="calcular_gramos_anillo",
        metales=[{"densidad": 0.0148, "precio_por_gramo": 60000, "gramos": 6.63131, "dimensiones": {}}],
        piedras=[], cadenas=[], mano_obra=100000, margen_pct=30, impuestos=[IVA],
    )
    base.update(extra)
    return calcular_precio_final(**base)


def test_precio_conocido():
    r = _anillo()
    costo = 6.63131 * 60000 + 100000  # 497878.6
    assert r.costo_total_antes_margen == round(costo)
    assert r.precio_sugerido_final == round(costo * 1.3 * 1.19)


def test_servicio_fijo_no_se_multiplica_por_precio_gramo():
    r = calcular_precio_final(
        formula_clave="calcular_servicio_fijo",
        metales=[{"densidad": 0.0148, "precio_por_gramo": 60000, "dimensiones": {"precio_servicio": 35500}}],
        piedras=[], cadenas=[], mano_obra=0, margen_pct=0, impuestos=[],
    )
    assert r.precio_sugerido_final == 35500


def test_redondeo_medio_hacia_arriba():
    r = calcular_precio_final(
        formula_clave="x", metales=[], piedras=[0.5], cadenas=[], mano_obra=0, margen_pct=0, impuestos=[]
    )
    assert r.costo_piedras == 1  # round(0.5) de Python daria 0


def test_cuotas_suman_exacto():
    cuotas = [{"nombre": n, "porcentaje": p} for n, p in (("a", 20), ("b", 40), ("c", 40))]
    for total in (100001, 99999, 1234567, 7):
        assert sum(c["monto"] for c in calcular_forma_pago(total, cuotas)) == total
