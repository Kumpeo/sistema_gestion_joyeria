"""
Maestro de Productos: piezas terminadas que el joyero decide mantener en
stock, en vez de (o antes de) entregarlas directo a un cliente por medio de
una cotización. Un producto puede nacer de una cotización ya calculada
—botón "Enviar a stock" en el historial, que copia el costo y el precio
sugerido como punto de partida— o cargarse a mano desde esta pestaña.

Es un módulo independiente, igual que Proveedores/Materiales: no modifica
ni bloquea el cálculo de cotización, solo guarda una referencia opcional a
la cotización de origen (`cotizacion_origen_id`).
"""

from fastapi import APIRouter, Depends, HTTPException, status

from auth.esquemas import UsuarioActual
from auth.rutas import obtener_usuario_desde_token
from base_datos.conexion import (
    actualizar_producto,
    crear_producto,
    crear_producto_desde_cotizacion,
    eliminar_producto,
    listar_productos,
    obtener_cotizacion_completa,
)

from .esquemas import ProductoDesdeCotizacionIn, ProductoIn, ProductoOut

router = APIRouter(prefix="/productos", tags=["productos"])


@router.get("", response_model=list[ProductoOut])
def obtener_productos(usuario: UsuarioActual = Depends(obtener_usuario_desde_token)):
    return listar_productos(usuario.empresa_id)


@router.post("", response_model=ProductoOut, status_code=status.HTTP_201_CREATED)
def crear_producto_nuevo(
    datos: ProductoIn,
    usuario: UsuarioActual = Depends(obtener_usuario_desde_token),
):
    return crear_producto(
        empresa_id=usuario.empresa_id,
        nombre=datos.nombre,
        descripcion=datos.descripcion,
        codigo=datos.codigo,
        costo=datos.costo,
        precio_venta=datos.precio_venta,
        stock=datos.stock,
        estado=datos.estado,
    )


@router.post(
    "/desde-cotizacion/{cotizacion_id}",
    response_model=ProductoOut,
    status_code=status.HTTP_201_CREATED,
)
def enviar_cotizacion_a_stock(
    cotizacion_id: str,
    datos: ProductoDesdeCotizacionIn,
    usuario: UsuarioActual = Depends(obtener_usuario_desde_token),
):
    """
    Crea un producto precargado desde una cotización ya guardada: el nombre
    sale de su descripción, el costo es el subtotal con margen (sin IVA) y
    el precio de venta sugerido es el total con IVA — ambos ajustables
    después desde la pestaña Productos, igual que cualquier otro dato acá.
    La cotización en sí no se modifica ni se bloquea.
    """
    cotizacion = obtener_cotizacion_completa(usuario.empresa_id, cotizacion_id)
    if not cotizacion:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Esa cotización no existe.")

    return crear_producto_desde_cotizacion(
        empresa_id=usuario.empresa_id,
        cotizacion_id=cotizacion_id,
        nombre=cotizacion["descripcion"] or cotizacion["tipo_joya_nombre"],
        codigo=cotizacion["codigo"],
        costo=cotizacion["subtotal_con_margen"],
        precio_venta=cotizacion["total"],
        stock=datos.stock,
    )


@router.put("/{producto_id}", response_model=ProductoOut)
def actualizar_producto_existente(
    producto_id: str,
    datos: ProductoIn,
    usuario: UsuarioActual = Depends(obtener_usuario_desde_token),
):
    actualizado = actualizar_producto(
        empresa_id=usuario.empresa_id,
        producto_id=producto_id,
        nombre=datos.nombre,
        descripcion=datos.descripcion,
        codigo=datos.codigo,
        costo=datos.costo,
        precio_venta=datos.precio_venta,
        stock=datos.stock,
        estado=datos.estado,
    )
    if not actualizado:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ese producto no existe en tu empresa.")
    return actualizado


@router.delete("/{producto_id}", status_code=status.HTTP_204_NO_CONTENT)
def eliminar_producto_existente(
    producto_id: str,
    usuario: UsuarioActual = Depends(obtener_usuario_desde_token),
):
    borrado = eliminar_producto(usuario.empresa_id, producto_id)
    if not borrado:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ese producto no existe en tu empresa.")
