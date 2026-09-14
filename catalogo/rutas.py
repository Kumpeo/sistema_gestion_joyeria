"""
Fase 4: catálogo (metales, tipos de joya, impuestos, forma de pago) y
cotizaciones. Todos los endpoints están protegidos — requieren sesión — y
cada consulta a la base de datos se filtra por `usuario.empresa_id`, que
sale del token, no de nada que mande el cliente. Así una empresa nunca
puede ver ni tocar el catálogo o las cotizaciones de otra.
"""

import mimetypes

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import Response

from almacenamiento.supabase_storage import descargar_imagen, eliminar_imagen, subir_imagen

from auth.esquemas import UsuarioActual
from auth.rutas import obtener_usuario_desde_token
from base_datos.conexion import (
    actualizar_forma_pago_cuota,
    actualizar_impuesto,
    actualizar_metal,
    actualizar_tipo_joya,
    crear_cotizacion,
    crear_forma_pago_cuota,
    crear_impuesto,
    crear_metal,
    crear_tipo_joya,
    eliminar_forma_pago_cuota,
    eliminar_impuesto,
    eliminar_metal,
    eliminar_tipo_joya,
    listar_cotizaciones,
    listar_forma_pago,
    listar_impuestos,
    listar_metales,
    listar_tipos_joya,
    actualizar_imagen_cotizacion,
    obtener_cliente_de_empresa,
    obtener_cotizacion_completa,
    obtener_cotizacion_por_id,
    obtener_metal_de_empresa,
    obtener_tipo_joya_de_empresa,
)
from motor_calculo.calculadora import calcular_forma_pago, calcular_precio_final
from motor_calculo.formulas_joyas import ETIQUETA_POR_FORMULA, FORMULAS_DISPONIBLES, METADATA_POR_FORMULA
from pdf.generador import generar_pdf_cotizacion

from .esquemas import (
    CalculoCotizacionIn,
    CalculoCotizacionOut,
    CotizacionGuardadaOut,
    CotizacionResumenOut,
    CuotaIn,
    CuotaOut,
    FormulaDisponibleOut,
    GuardarCotizacionIn,
    ImpuestoIn,
    ImpuestoOut,
    MetalIn,
    MetalOut,
    TipoJoyaIn,
    TipoJoyaOut,
)

router = APIRouter(tags=["catálogo y cotizaciones"])


# ---------- Catálogo: lectura y administración (crear/editar/eliminar) ----------

@router.get("/catalogo/formulas-disponibles", response_model=list[FormulaDisponibleOut])
def obtener_formulas_disponibles(usuario: UsuarioActual = Depends(obtener_usuario_desde_token)):
    """Lista las fórmulas de gramaje que existen en el sistema, para elegir al crear un tipo de joya."""
    return [
        {
            "clave": clave,
            "etiqueta": ETIQUETA_POR_FORMULA.get(clave, clave),
            "campos_requeridos": METADATA_POR_FORMULA.get(clave, {}).get("campos_requeridos", []),
            "descripcion_campos": METADATA_POR_FORMULA.get(clave, {}).get("descripcion_campos", {}),
        }
        for clave in FORMULAS_DISPONIBLES
    ]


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


# ---------- Metales: crear, editar, eliminar ----------

@router.post("/catalogo/metales", response_model=MetalOut, status_code=status.HTTP_201_CREATED)
def crear_metal_nuevo(datos: MetalIn, usuario: UsuarioActual = Depends(obtener_usuario_desde_token)):
    return crear_metal(
        empresa_id=usuario.empresa_id,
        nombre=datos.nombre,
        densidad=datos.densidad,
        precio_por_gramo=datos.precio_por_gramo,
    )


@router.put("/catalogo/metales/{metal_id}", response_model=MetalOut)
def actualizar_metal_existente(
    metal_id: str, datos: MetalIn, usuario: UsuarioActual = Depends(obtener_usuario_desde_token)
):
    actualizado = actualizar_metal(
        empresa_id=usuario.empresa_id,
        metal_id=metal_id,
        nombre=datos.nombre,
        densidad=datos.densidad,
        precio_por_gramo=datos.precio_por_gramo,
    )
    if not actualizado:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ese metal no existe en tu catálogo.")
    return actualizado


@router.delete("/catalogo/metales/{metal_id}", status_code=status.HTTP_204_NO_CONTENT)
def eliminar_metal_existente(metal_id: str, usuario: UsuarioActual = Depends(obtener_usuario_desde_token)):
    try:
        borrado = eliminar_metal(usuario.empresa_id, metal_id)
    except ValueError as error:
        raise HTTPException(status.HTTP_409_CONFLICT, str(error))
    if not borrado:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ese metal no existe en tu catálogo.")


# ---------- Tipos de joya: crear, editar, eliminar ----------

def _tipo_joya_con_metadata(tipo: dict) -> dict:
    metadata = METADATA_POR_FORMULA.get(
        tipo["formula_clave"], {"campos_requeridos": [], "descripcion_campos": {}}
    )
    return {**tipo, **metadata}


@router.post("/catalogo/tipos-joya", response_model=TipoJoyaOut, status_code=status.HTTP_201_CREATED)
def crear_tipo_joya_nuevo(
    datos: TipoJoyaIn, usuario: UsuarioActual = Depends(obtener_usuario_desde_token)
):
    creado = crear_tipo_joya(
        empresa_id=usuario.empresa_id, nombre=datos.nombre, formula_clave=datos.formula_clave
    )
    return _tipo_joya_con_metadata(creado)


@router.put("/catalogo/tipos-joya/{tipo_joya_id}", response_model=TipoJoyaOut)
def actualizar_tipo_joya_existente(
    tipo_joya_id: str, datos: TipoJoyaIn, usuario: UsuarioActual = Depends(obtener_usuario_desde_token)
):
    actualizado = actualizar_tipo_joya(
        empresa_id=usuario.empresa_id,
        tipo_joya_id=tipo_joya_id,
        nombre=datos.nombre,
        formula_clave=datos.formula_clave,
    )
    if not actualizado:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ese tipo de joya no existe en tu catálogo.")
    return _tipo_joya_con_metadata(actualizado)


@router.delete("/catalogo/tipos-joya/{tipo_joya_id}", status_code=status.HTTP_204_NO_CONTENT)
def eliminar_tipo_joya_existente(
    tipo_joya_id: str, usuario: UsuarioActual = Depends(obtener_usuario_desde_token)
):
    try:
        borrado = eliminar_tipo_joya(usuario.empresa_id, tipo_joya_id)
    except ValueError as error:
        raise HTTPException(status.HTTP_409_CONFLICT, str(error))
    if not borrado:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ese tipo de joya no existe en tu catálogo.")


# ---------- Impuestos: crear, editar, eliminar ----------

@router.post("/catalogo/impuestos", response_model=ImpuestoOut, status_code=status.HTTP_201_CREATED)
def crear_impuesto_nuevo(
    datos: ImpuestoIn, usuario: UsuarioActual = Depends(obtener_usuario_desde_token)
):
    return crear_impuesto(
        empresa_id=usuario.empresa_id,
        nombre=datos.nombre,
        porcentaje=datos.porcentaje,
        activo_por_defecto=datos.activo_por_defecto,
    )


@router.put("/catalogo/impuestos/{impuesto_id}", response_model=ImpuestoOut)
def actualizar_impuesto_existente(
    impuesto_id: str, datos: ImpuestoIn, usuario: UsuarioActual = Depends(obtener_usuario_desde_token)
):
    actualizado = actualizar_impuesto(
        empresa_id=usuario.empresa_id,
        impuesto_id=impuesto_id,
        nombre=datos.nombre,
        porcentaje=datos.porcentaje,
        activo_por_defecto=datos.activo_por_defecto,
    )
    if not actualizado:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ese impuesto no existe en tu catálogo.")
    return actualizado


@router.delete("/catalogo/impuestos/{impuesto_id}", status_code=status.HTTP_204_NO_CONTENT)
def eliminar_impuesto_existente(
    impuesto_id: str, usuario: UsuarioActual = Depends(obtener_usuario_desde_token)
):
    borrado = eliminar_impuesto(usuario.empresa_id, impuesto_id)
    if not borrado:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ese impuesto no existe en tu catálogo.")


# ---------- Forma de pago (cuotas): crear, editar, eliminar ----------

@router.post("/catalogo/forma-pago", response_model=CuotaOut, status_code=status.HTTP_201_CREATED)
def crear_cuota_nueva(datos: CuotaIn, usuario: UsuarioActual = Depends(obtener_usuario_desde_token)):
    return crear_forma_pago_cuota(
        empresa_id=usuario.empresa_id,
        nombre_cuota=datos.nombre_cuota,
        porcentaje=datos.porcentaje,
        descripcion=datos.descripcion,
    )


@router.put("/catalogo/forma-pago/{cuota_id}", response_model=CuotaOut)
def actualizar_cuota_existente(
    cuota_id: str, datos: CuotaIn, usuario: UsuarioActual = Depends(obtener_usuario_desde_token)
):
    actualizado = actualizar_forma_pago_cuota(
        empresa_id=usuario.empresa_id,
        cuota_id=cuota_id,
        nombre_cuota=datos.nombre_cuota,
        porcentaje=datos.porcentaje,
        descripcion=datos.descripcion,
    )
    if not actualizado:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Esa cuota no existe en tu catálogo.")
    return actualizado


@router.delete("/catalogo/forma-pago/{cuota_id}", status_code=status.HTTP_204_NO_CONTENT)
def eliminar_cuota_existente(cuota_id: str, usuario: UsuarioActual = Depends(obtener_usuario_desde_token)):
    borrado = eliminar_forma_pago_cuota(usuario.empresa_id, cuota_id)
    if not borrado:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Esa cuota no existe en tu catálogo.")


# ---------- Cálculo de cotización ----------

def _calcular(datos: CalculoCotizacionIn, empresa_id: str) -> tuple[CalculoCotizacionOut, dict]:
    tipo_joya = obtener_tipo_joya_de_empresa(empresa_id, datos.tipo_joya_id)
    if not tipo_joya:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ese tipo de joya no existe en tu catálogo.")

    metales_catalogo = {}
    for item in datos.metales:
        metal = obtener_metal_de_empresa(empresa_id, item.metal_id)
        if not metal:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Uno de los metales elegidos no existe en tu catálogo.")
        metales_catalogo[item.metal_id] = metal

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
            metales=[
                {
                    "dimensiones": item.dimensiones,
                    "gramos": item.gramos,
                    "densidad": metales_catalogo[item.metal_id]["densidad"],
                    "precio_por_gramo": metales_catalogo[item.metal_id]["precio_por_gramo"],
                }
                for item in datos.metales
            ],
            piedras=[p.costo for p in datos.piedras],
            cadenas=[cad.costo for cad in datos.cadenas],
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

    metales_detalle = [
        {
            "metal_id": item.metal_id,
            "metal_nombre": metales_catalogo[item.metal_id]["nombre"],
            "dimensiones": item.dimensiones,
            "gramos": calculado.gramos,
            "costo": calculado.costo,
        }
        for item, calculado in zip(datos.metales, resultado.metales)
    ]

    salida = CalculoCotizacionOut(
        tipo_joya_nombre=tipo_joya["nombre"],
        metales=metales_detalle,
        piedras=[{"descripcion": p.descripcion, "costo": p.costo} for p in datos.piedras],
        cadenas=[{"descripcion": cad.descripcion, "costo": cad.costo} for cad in datos.cadenas],
        costo_metales=resultado.costo_metales,
        costo_piedras=resultado.costo_piedras,
        costo_cadenas=resultado.costo_cadenas,
        mano_obra=resultado.mano_obra,
        costo_total_antes_margen=resultado.costo_total_antes_margen,
        precio_con_margen=resultado.precio_con_margen,
        impuestos_aplicados=resultado.impuestos_aplicados,
        precio_sugerido_final=resultado.precio_sugerido_final,
        forma_pago=forma_pago,
    )
    return salida, {"metales_detalle": metales_detalle}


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
        descripcion=datos.descripcion,
        codigo=datos.codigo,
        metales=extra["metales_detalle"],
        piedras=[{"descripcion": p.descripcion, "costo": p.costo} for p in datos.piedras],
        cadenas=[{"descripcion": cad.descripcion, "costo": cad.costo} for cad in datos.cadenas],
        mano_obra=datos.mano_obra,
        subtotal=salida.costo_total_antes_margen,
        cliente_id=datos.cliente_id,
    )

    return CotizacionGuardadaOut(
        id=guardada["id"],
        fecha=guardada["fecha"],
        codigo=guardada["codigo"],
        descripcion=datos.descripcion,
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
            "id": f["id"],
            "fecha": f["fecha"].isoformat(),
            "codigo": f["codigo"],
            "descripcion": f["descripcion"],
            "total": f["total"],
            "cliente_id": f.get("cliente_id"),
            "cliente_nombre": f.get("cliente_nombre"),
            "tiene_imagen": f["tiene_imagen"],
        }
        for f in filas
    ]


# ---------- Fase 7: foto o boceto asociado a una cotización guardada ----------

TIPOS_IMAGEN_PERMITIDOS = {"image/jpeg", "image/png", "image/webp", "image/gif"}


@router.post("/cotizaciones/{cotizacion_id}/imagen", status_code=status.HTTP_204_NO_CONTENT)
async def subir_imagen_cotizacion(
    cotizacion_id: str,
    archivo: UploadFile = File(...),
    usuario: UsuarioActual = Depends(obtener_usuario_desde_token),
):
    """Sube (o reemplaza) la foto/boceto de una cotización ya guardada, de esta empresa."""
    cotizacion = obtener_cotizacion_por_id(usuario.empresa_id, cotizacion_id)
    if not cotizacion:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Esa cotización no existe.")

    if archivo.content_type not in TIPOS_IMAGEN_PERMITIDOS:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "Solo se aceptan imágenes (JPEG, PNG, WEBP o GIF).",
        )

    extension = mimetypes.guess_extension(archivo.content_type) or ".jpg"
    ruta = f"{usuario.empresa_id}/{cotizacion_id}{extension}"
    contenido = await archivo.read()

    try:
        subir_imagen(ruta, contenido, archivo.content_type)
    except RuntimeError as error:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(error))

    actualizar_imagen_cotizacion(usuario.empresa_id, cotizacion_id, ruta)


@router.get("/cotizaciones/{cotizacion_id}/imagen")
def obtener_imagen_cotizacion(
    cotizacion_id: str,
    usuario: UsuarioActual = Depends(obtener_usuario_desde_token),
):
    """Devuelve los bytes de la imagen asociada a la cotización, de esta empresa."""
    cotizacion = obtener_cotizacion_por_id(usuario.empresa_id, cotizacion_id)
    if not cotizacion or not cotizacion.get("imagen_path"):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Esa cotización no tiene una imagen.")

    try:
        contenido = descargar_imagen(cotizacion["imagen_path"])
    except RuntimeError as error:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(error))
    if contenido is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "La imagen no se encontró en el almacenamiento.")

    tipo, _ = mimetypes.guess_type(cotizacion["imagen_path"])
    return Response(content=contenido, media_type=tipo or "application/octet-stream")


@router.delete("/cotizaciones/{cotizacion_id}/imagen", status_code=status.HTTP_204_NO_CONTENT)
def eliminar_imagen_cotizacion_existente(
    cotizacion_id: str,
    usuario: UsuarioActual = Depends(obtener_usuario_desde_token),
):
    """Quita la foto/boceto de una cotización (la cotización en sí no se toca)."""
    cotizacion = obtener_cotizacion_por_id(usuario.empresa_id, cotizacion_id)
    if not cotizacion:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Esa cotización no existe.")
    if cotizacion.get("imagen_path"):
        eliminar_imagen(cotizacion["imagen_path"])
        actualizar_imagen_cotizacion(usuario.empresa_id, cotizacion_id, None)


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

    imagen_bytes = None
    if datos.get("imagen_path"):
        try:
            imagen_bytes = descargar_imagen(datos["imagen_path"])
        except RuntimeError:
            imagen_bytes = None  # el PDF se genera igual, solo sin la imagen

    pdf_bytes = generar_pdf_cotizacion({**datos, "imagen_bytes": imagen_bytes})
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="cotizacion_{cotizacion_id[:8]}.pdf"'
        },
    )
