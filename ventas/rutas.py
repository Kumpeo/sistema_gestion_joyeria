"""
Módulo de Ventas: registra que una cotización o un producto en stock se
vendió de verdad, con quién, por cuánto y cómo se está cobrando — el
eslabón que faltaba entre "calcular un precio" y "la plata que entra al
negocio".

Una venta puede originarse en un producto ya en stock (se descuenta 1
unidad automáticamente y, si el stock llega a 0, el producto queda
'vendido'), en una cotización guardada (sin pasar antes por stock), o
quedar suelta con solo una descripción. Ninguno de los dos orígenes es
obligatorio ni excluyente entre sí.

Medio de pago: Redcompra se paga en un solo movimiento — no lleva cuotas,
solo el código de transacción y la fecha (no se emite ningún PDF ni
comprobante, decisión explícita de Jorge). Cualquier otro medio
(efectivo/transferencia/otro) arma un plan de cuotas, cada una marcable
como pagada por separado — así se puede avisar cuáles están vencidas.
"""

from fastapi import APIRouter, Depends, HTTPException, status

from auth.esquemas import UsuarioActual
from auth.rutas import exigir_admin, obtener_usuario_desde_token
from base_datos.conexion import (
    crear_venta,
    descontar_stock_producto,
    reponer_stock_producto,
    eliminar_venta,
    listar_ventas,
    marcar_cuota_venta,
    obtener_cliente_de_empresa,
    obtener_cotizacion_por_id,
    obtener_producto_de_empresa,
    obtener_resumen_cobros,
    obtener_venta_por_id,
)

from .esquemas import MarcarCuotaIn, ResumenCobrosOut, VentaIn, VentaOut

router = APIRouter(prefix="/ventas", tags=["ventas"])


@router.get("", response_model=list[VentaOut])
def obtener_ventas(usuario: UsuarioActual = Depends(obtener_usuario_desde_token)):
    return listar_ventas(usuario.empresa_id)


@router.get("/resumen-cobros", response_model=ResumenCobrosOut)
def obtener_resumen_cobros_endpoint(usuario: UsuarioActual = Depends(obtener_usuario_desde_token)):
    """Total pendiente por cobrar y cantidad de cuotas vencidas sin pagar —
    para un aviso rápido arriba de la pestaña Ventas."""
    return obtener_resumen_cobros(usuario.empresa_id)


@router.post("", response_model=VentaOut, status_code=status.HTTP_201_CREATED)
def registrar_venta(
    datos: VentaIn,
    usuario: UsuarioActual = Depends(obtener_usuario_desde_token),
):
    if datos.cliente_id:
        if not obtener_cliente_de_empresa(usuario.empresa_id, datos.cliente_id):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Ese cliente no existe en tu empresa.")

    if datos.cotizacion_id:
        if not obtener_cotizacion_por_id(usuario.empresa_id, datos.cotizacion_id):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Esa cotización no existe.")

    if datos.producto_id:
        producto = obtener_producto_de_empresa(usuario.empresa_id, datos.producto_id)
        if not producto:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Ese producto no existe en tu stock.")
        if producto["stock"] < 1:
            raise HTTPException(
                status.HTTP_409_CONFLICT, "Ese producto ya no tiene stock disponible para vender."
            )

    estado_pago = "pagada" if datos.medio_pago == "redcompra" else "pendiente"

    # Primero se reserva el stock (atómico): si dos ventas chocan, solo una gana.
    # Si después no se puede guardar la venta, se devuelve el stock.
    if datos.producto_id:
        if not descontar_stock_producto(usuario.empresa_id, datos.producto_id, cantidad=1):
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "El stock de ese producto cambió justo ahora y ya no queda disponible.",
            )

    try:
        venta = crear_venta(
            empresa_id=usuario.empresa_id,
            cliente_id=datos.cliente_id,
            producto_id=datos.producto_id,
            cotizacion_id=datos.cotizacion_id,
            descripcion=datos.descripcion,
            total=datos.total,
            medio_pago=datos.medio_pago,
            estado_pago=estado_pago,
            codigo_transaccion=datos.codigo_transaccion,
            cuotas=[c.model_dump() for c in datos.cuotas],
        )
    except Exception:
        if datos.producto_id:
            reponer_stock_producto(usuario.empresa_id, datos.producto_id, cantidad=1)
        raise

    return venta


@router.patch("/{venta_id}/cuotas/{cuota_id}", response_model=VentaOut)
def marcar_cuota(
    venta_id: str,
    cuota_id: str,
    datos: MarcarCuotaIn,
    usuario: UsuarioActual = Depends(obtener_usuario_desde_token),
):
    """Marca una cuota como pagada (o la des-marca, por si fue un error). Cuando
    todas las cuotas de la venta quedan pagadas, la venta pasa a 'pagada' sola."""
    venta = marcar_cuota_venta(usuario.empresa_id, venta_id, cuota_id, datos.pagada)
    if not venta:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Esa cuota no existe en esa venta.")
    return venta


@router.delete("/{venta_id}", status_code=status.HTTP_204_NO_CONTENT)
def eliminar_venta_existente(
    venta_id: str,
    usuario: UsuarioActual = Depends(exigir_admin),
):
    """
    Borra el registro de la venta (y sus cuotas). No repone el stock del
    producto asociado automáticamente — si la venta se anuló de verdad,
    hay que ajustar el stock a mano desde la pestaña Productos.
    """
    venta = obtener_venta_por_id(usuario.empresa_id, venta_id)
    if not venta:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Esa venta no existe.")
    eliminar_venta(usuario.empresa_id, venta_id)
