# Sistema Cotizador de Joyas

Sistema para calcular y generar cotizaciones de joyas a partir de dimensiones, metal, piedras,
mano de obra, margen e impuestos configurables. Diseñado en módulos independientes ("tipo lego")
para poder actualizar precios, fórmulas y funcionalidades sin tener que rehacer el sistema
completo.

Ver [`sistema_cotizador_joyas.md`](./sistema_cotizador_joyas.md) para el documento completo de
arquitectura, stack tecnológico y plan de desarrollo por fases.

## Estado actual

- ✅ Fase 1: Catálogo de configuración (`config/`)
- ✅ Fase 2: Motor de cálculo (`motor_calculo/`), validado contra datos reales del negocio
- ⏳ Fase 0.5: Publicación esqueleto (Render + Supabase) — próximo paso
- ⏳ Resto de fases: ver documento de arquitectura

## Estructura del proyecto

```
config/           Precios, fórmulas por tipo de joya, impuestos y forma de pago (editable sin código)
motor_calculo/     Lógica de cálculo de precio, independiente del resto del sistema
motor_calculo/tests/  Pruebas automáticas validadas contra el Excel histórico del negocio
```

## Cómo correr las pruebas localmente

Requiere Python 3.11 o superior instalado.

```bash
python motor_calculo/tests/test_validacion_excel.py
```

Deberías ver `6 pruebas OK, 0 fallidas`.

## Cómo agregar un tipo de joya nuevo

1. Escribe una función nueva en `motor_calculo/formulas_joyas.py`.
2. Agrégala al diccionario `FORMULAS_DISPONIBLES` en el mismo archivo.
3. Agrega una entrada en `config/tipos_joya.json` apuntando a esa función.

No es necesario modificar ningún otro archivo del sistema.
