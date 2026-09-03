"""
Maestro de proveedores: CRUD simple, filtrado por empresa igual que el resto
del sistema. Es un módulo independiente — por ahora no se conecta a
Materiales ni al cálculo de cotización, solo sirve como directorio de
contactos.
"""

from fastapi import APIRouter, Depends, HTTPException, status

from auth.esquemas import UsuarioActual
from auth.rutas import obtener_usuario_desde_token
from base_datos.conexion import (
    actualizar_proveedor,
    crear_proveedor,
    eliminar_proveedor,
    listar_proveedores,
)

from .esquemas import ProveedorIn, ProveedorOut

router = APIRouter(prefix="/proveedores", tags=["proveedores"])


@router.get("", response_model=list[ProveedorOut])
def obtener_proveedores(usuario: UsuarioActual = Depends(obtener_usuario_desde_token)):
    return listar_proveedores(usuario.empresa_id)


@router.post("", response_model=ProveedorOut, status_code=status.HTTP_201_CREATED)
def crear_proveedor_nuevo(
    datos: ProveedorIn,
    usuario: UsuarioActual = Depends(obtener_usuario_desde_token),
):
    return crear_proveedor(
        empresa_id=usuario.empresa_id,
        nombre=datos.nombre,
        rut=datos.rut,
        telefono=datos.telefono,
        email=datos.email,
        direccion=datos.direccion,
        notas=datos.notas,
    )


@router.put("/{proveedor_id}", response_model=ProveedorOut)
def actualizar_proveedor_existente(
    proveedor_id: str,
    datos: ProveedorIn,
    usuario: UsuarioActual = Depends(obtener_usuario_desde_token),
):
    actualizado = actualizar_proveedor(
        empresa_id=usuario.empresa_id,
        proveedor_id=proveedor_id,
        nombre=datos.nombre,
        rut=datos.rut,
        telefono=datos.telefono,
        email=datos.email,
        direccion=datos.direccion,
        notas=datos.notas,
    )
    if not actualizado:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ese proveedor no existe en tu empresa.")
    return actualizado


@router.delete("/{proveedor_id}", status_code=status.HTTP_204_NO_CONTENT)
def eliminar_proveedor_existente(
    proveedor_id: str,
    usuario: UsuarioActual = Depends(obtener_usuario_desde_token),
):
    """
    Borra el proveedor. Los materiales que lo referenciaban NO se borran —
    `proveedor_id` en la tabla `materiales` tiene `on delete set null`, así
    que simplemente quedan sin proveedor asociado.
    """
    borrado = eliminar_proveedor(usuario.empresa_id, proveedor_id)
    if not borrado:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ese proveedor no existe en tu empresa.")
