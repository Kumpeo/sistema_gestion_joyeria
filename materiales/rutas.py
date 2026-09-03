"""
Maestro de materiales: CRUD simple, filtrado por empresa igual que el resto
del sistema. Módulo independiente del catálogo de Metales/Tipos de joya —
solo indica, opcionalmente, qué proveedor lo provee (`proveedor_id`). Por
ahora no se conecta al cálculo de cotización.
"""

from fastapi import APIRouter, Depends, HTTPException, status

from auth.esquemas import UsuarioActual
from auth.rutas import obtener_usuario_desde_token
from base_datos.conexion import (
    actualizar_material,
    crear_material,
    eliminar_material,
    listar_materiales,
)

from .esquemas import MaterialIn, MaterialOut

router = APIRouter(prefix="/materiales", tags=["materiales"])


@router.get("", response_model=list[MaterialOut])
def obtener_materiales(usuario: UsuarioActual = Depends(obtener_usuario_desde_token)):
    return listar_materiales(usuario.empresa_id)


@router.post("", response_model=MaterialOut, status_code=status.HTTP_201_CREATED)
def crear_material_nuevo(
    datos: MaterialIn,
    usuario: UsuarioActual = Depends(obtener_usuario_desde_token),
):
    return crear_material(
        empresa_id=usuario.empresa_id,
        nombre=datos.nombre,
        descripcion=datos.descripcion,
        unidad_medida=datos.unidad_medida,
        costo_unitario=datos.costo_unitario,
        proveedor_id=datos.proveedor_id,
        notas=datos.notas,
    )


@router.put("/{material_id}", response_model=MaterialOut)
def actualizar_material_existente(
    material_id: str,
    datos: MaterialIn,
    usuario: UsuarioActual = Depends(obtener_usuario_desde_token),
):
    actualizado = actualizar_material(
        empresa_id=usuario.empresa_id,
        material_id=material_id,
        nombre=datos.nombre,
        descripcion=datos.descripcion,
        unidad_medida=datos.unidad_medida,
        costo_unitario=datos.costo_unitario,
        proveedor_id=datos.proveedor_id,
        notas=datos.notas,
    )
    if not actualizado:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ese material no existe en tu empresa.")
    return actualizado


@router.delete("/{material_id}", status_code=status.HTTP_204_NO_CONTENT)
def eliminar_material_existente(
    material_id: str,
    usuario: UsuarioActual = Depends(obtener_usuario_desde_token),
):
    borrado = eliminar_material(usuario.empresa_id, material_id)
    if not borrado:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ese material no existe en tu empresa.")
