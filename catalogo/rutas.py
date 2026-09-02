"""
Fase 4: catálogo (metales, tipos de joya, impuestos, forma de pago) y
cotizaciones. Todos los endpoints están protegidos — requieren sesión — y
cada consulta a la base de datos se filtra por `usuario.empresa_id`, que
sale del token, no de nada que mande el cliente. Así una empresa nunca
puede ver ni tocar el catálogo o las cotizaciones de otra.
"""

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import Response

from auth.esquemas import UsuarioActual
from auth.rutas import obtener_usuario_desde_token
from base_datos.conexion import (
    crear_cotizacion,
    listar_cotizaciones,
    listar_forma_pago,
    listar_impuestos,
    listar_metales,
    listar_tipos_joya,
    obtener_cliente_de_empresa,
    obtener_cotizacion_completa,
    obtener_metal_de_empresa,
    obtener_tipo_joya_de_empresa,
)
from motor_calculo.calculadora import calcular_forma_pago, calcular_precio_final
from motor_calculo.formulas_joyas import METADATA_POR_FORMULA
from pdf.generador import generar_pdf_cotizacion

from .esquemas import (
    CalculoCotizacionIn,
    CalculoCotizacionOut,
    CotizacionGuardadaOut,
    CotizacionResumenOut,
    CuotaOut,
    GuardarCotizacionIn,
    ImpuestoOut,
    MetalOut,
    TipoJoyaOut,
)

router = APIRouter(tags=["catálogo y cotizaciones"])


# ---------- Catálogo (solo lectura por ahora — Fase 4 es cotizar; editar el
#             catálogo desde la interfaz es una extensión natural después) ----------

@router.get("/catalogo/metales", response_model=list[MetalOut])
def obtener_metales(usuario: UsuarioActual = Depends(obtener_usuario_desde_token)):
    return listar_metales(usuario.empresa_id)


@router.get("/catalogo/tipos-joya", response_model=list[TipoJoyaOut])
def obtener_tipos_joya(usuario: UsuarioActual = Depends(obtener_usuario_desde_token)):
    tipos = listar_tipos_joya(usuario.empresa_id)
    resultado = []
    for tipo in tipos:
        metadata = METADATA_POR_FORMULA.get(
            tipo["formula_clave"], {"campos_requeridos": [], "descripcion_campos": {}}
        )
        resultado.append({**tipo, **metadata})
    return resultado


@router.get("/catalogo/impuestos", response_model=list[ImpuestoOut])
def obtener_impuestos(usuario: UsuarioActual = Depends(obtener_usuario_desde_token)):
    return listar_impuestos(usuario.empresa_id)


@router.get("/catalogo/forma-pago", response_model=list[CuotaOut])
def obtener_forma_pago(usuario: UsuarioActual = Depends(obtener_usuario_desde_token)):
    return listar_forma_pago(usuario.empresa_id)


# ---------- Cálculo de cotización ----------

def _calcular(datos: CalculoCotizacionIn, empresa_id: str) -> tuple[CalculoCotizacionOut, dict]:
    tipo_joya = obtener_tipo_joya_de_empresa(empresa_id, datos.tipo_joya_id)
    if not tipo_joya:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ese tipo de joya no existe en tu catálogo.")

    metal = obtener_metal_de_empresa(empresa_id, datos.metal_id)
    if not metal:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ese metal no existe en tu catálogo.")

    todos_los_impuestos = {i["id"]: i for i in listar_impuestos(empresa_id)}
    seleccion_por_id = {str(s.id): s.incluir for s in datos.impuestos}
    impuestos_para_calculo = []
    for impuesto_id, impuesto in todos_los_impuestos.items():
        incluir = seleccion_por_id.get(str(impuesto_id), impuesto["activo_por_defecto"])
        impuestos_para_calculo.append(
            {
                "id": str(impuesto_id),
                "nombre": impuesto["nombre"],
                "porcentaje": impuesto["porcentaje"],
                "incluir": incluir,
            }
        )

    try:
        resultado = calcular_precio_final(
            formula_clave=tipo_joya["formula_clave"],
            dimensiones=datos.dimensiones,
            densidad_metal=metal["densidad"],
            precio_por_gramo=metal["precio_por_gramo"],
            piedras=datos.piedras,
            mano_obra=datos.mano_obra,
            margen_pct=datos.margen_pct,
            impuestos=impuestos_para_calculo,
        )
    except (ValueError, TypeError) as error:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            f"No se pudo calcular con esas dimensiones: {error}",
        )

    cuotas = listar_forma_pago(empresa_id)
    forma_pago = calcular_forma_pago(
        resultado.precio_sugerido_final,
        [{"nombre": c["nombre_cuota"], "descripcion": c["descripcion"], "porcentaje": c["porcentaje"]} for c in cuotas],
    )

    salida = CalculoCotizacionOut(
        tipo_joya_nombre=tipo_joya["nombre"],
        metal_nombre=metal["nombre"],
        gramos=resultado.gramos,
        costo_materiales=resultado.costo_materiales,
        costo_piedras=resultado.costo_piedras,
        mano_obra=resultado.mano_obra,
        costo_total_antes_margen=resultado.costo_total_antes_margen,
        precio_con_margen=resultado.precio_con_margen,
        impuestos_aplicados=resultado.impuestos_aplicados,
        precio_sugerido_final=resultado.precio_sugerido_final,
        forma_pago=forma_pago,
    )
    return salida, {"gramos": resultado.gramos}


@router.post("/cotizaciones/calcular", response_model=CalculoCotizacionOut)
def calcular_cotizacion(
    datos: CalculoCotizacionIn,
    usuario: UsuarioActual = Depends(obtener_usuario_desde_token),
):
    """Calcula el precio sin guardar nada — para que el usuario pueda ir probando valores."""
    salida, _ = _calcular(datos, usuario.empresa_id)
    return salida


@router.post("/cotizaciones", response_model=CotizacionGuardadaOut, status_code=status.HTTP_201_CREATED)
def guardar_cotizacion(
    datos: GuardarCotizacionIn,
    usuario: UsuarioActual = Depends(obtener_usuario_desde_token),
):
    """Calcula y además guarda la cotización en la base de datos, asociada a esta empresa."""
    salida, extra = _calcular(datos, usuario.empresa_id)

    cliente_nombre = None
    if datos.cliente_id:
        cliente = obtener_cliente_de_empresa(usuario.empresa_id, datos.cliente_id)
        if not cliente:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Ese cliente no existe en tu empresa.")
        cliente_nombre = cliente["nombre"]

    guardada = crear_cotizacion(
        empresa_id=usuario.empresa_id,
        margen_aplicado=datos.margen_pct,
        impuestos_incluidos=[i.model_dump() for i in salida.impuestos_aplicados],
        forma_pago=salida.forma_pago,
        total=salida.precio_sugerido_final,
        tipo_joya_id=datos.tipo_joya_id,
        metal_id=datos.metal_id,
        dimensiones=datos.dimensiones,
        gramos_calculados=extra["gramos"],
        mano_obra=datos.mano_obra,
        subtotal=salida.costo_total_antes_margen,
        cliente_id=datos.cliente_id,
    )

    return CotizacionGuardadaOut(
        id=guardada["id"],
        fecha=guardada["fecha"],
        total=guardada["total"],
        cliente_nombre=cliente_nombre,
        calculo=salida,
    )


@router.get("/cotizaciones", response_model=list[CotizacionResumenOut])
def obtener_cotizaciones(usuario: UsuarioActual = Depends(obtener_usuario_desde_token)):
    """Historial de cotizaciones de esta empresa (sin detalle de ítems, por ahora)."""
    filas = listar_cotizaciones(usuario.empresa_id)
    return [
        {
            "id": str(f["id"]),
            "fecha": f["fecha"].isoformat(),
            "total": f["total"],
            "cliente_nombre": f.get("cliente_nombre"),
        }
        for f in filas
    ]


# ---------- Fase 5: exportar una cotización guardada a PDF ----------

@router.get("/cotizaciones/{cotizacion_id}/pdf")
def descargar_pdf_cotizacion(
    cotizacion_id: str,
    usuario: UsuarioActual = Depends(obtener_usuario_desde_token),
):
    """Genera y devuelve el PDF de una cotización ya guardada, de esta empresa."""
    datos = obtener_cotizacion_completa(usuario.empresa_id, cotizacion_id)
    if not datos:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Esa cotización no existe.")

    pdf_bytes = generar_pdf_cotizacion(datos)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="cotizacion_{cotizacion_id[:8]}.pdf"'
        },
    )
