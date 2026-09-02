"""
Fase 6: CRUD de clientes, filtrado por empresa igual que el resto del
sistema. Una cotización puede (opcionalmente) asociarse a un cliente — ver
`GuardarCotizacionIn.cliente_id` en catalogo/esquemas.py.
"""

from fastapi import APIRouter, Depends, HTTPException, status

from auth.esquemas import UsuarioActual
from auth.rutas import obtener_usuario_desde_token
from base_datos.conexion import (
    actualizar_cliente,
    crear_cliente,
    eliminar_cliente,
    listar_clientes,
)

from .esquemas import ClienteIn, ClienteOut

router = APIRouter(prefix="/clientes", tags=["clientes"])


@router.get("", response_model=list[ClienteOut])
def obtener_clientes(usuario: UsuarioActual = Depends(obtener_usuario_desde_token)):
    return listar_clientes(usuario.empresa_id)


@router.post("", response_model=ClienteOut, status_code=status.HTTP_201_CREATED)
def crear_cliente_nuevo(
    datos: ClienteIn,
    usuario: UsuarioActual = Depends(obtener_usuario_desde_token),
):
    return crear_cliente(
        empresa_id=usuario.empresa_id,
        nombre=datos.nombre,
        telefono=datos.telefono,
        email=datos.email,
        direccion=datos.direccion,
        rut=datos.rut,
    )


@router.put("/{cliente_id}", response_model=ClienteOut)
def actualizar_cliente_existente(
    cliente_id: str,
    datos: ClienteIn,
    usuario: UsuarioActual = Depends(obtener_usuario_desde_token),
):
    actualizado = actualizar_cliente(
        empresa_id=usuario.empresa_id,
        cliente_id=cliente_id,
        nombre=datos.nombre,
        telefono=datos.telefono,
        email=datos.email,
        direccion=datos.direccion,
        rut=datos.rut,
    )
    if not actualizado:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ese cliente no existe en tu empresa.")
    return actualizado


@router.delete("/{cliente_id}", status_code=status.HTTP_204_NO_CONTENT)
def eliminar_cliente_existente(
    cliente_id: str,
    usuario: UsuarioActual = Depends(obtener_usuario_desde_token),
):
    """
    Borra el cliente. Las cotizaciones ya guardadas que lo referenciaban NO
    se borran — `cliente_id` en la tabla `cotizaciones` tiene
    `on delete set null`, así que simplemente quedan sin cliente asociado.
    """
    borrado = eliminar_cliente(usuario.empresa_id, cliente_id)
    if not borrado:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ese cliente no existe en tu empresa.")
