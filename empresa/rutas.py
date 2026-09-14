"""
Datos propios de la empresa que su propio admin puede editar — por ahora,
el logo del negocio (el nombre y el RUT los sigue editando el admin central,
ver `admin_central/rutas.py` — eso no cambia acá).

El logo se guarda en Supabase Storage, mismo bucket y mismo patrón que las
fotos/bocetos de cotización (`almacenamiento/supabase_storage.py`): en la
base de datos solo se guarda la ruta (`empresas.logo_url`), nunca los bytes.
"""

import mimetypes

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import Response

from almacenamiento.supabase_storage import descargar_imagen, eliminar_imagen, subir_imagen
from auth.esquemas import UsuarioActual
from auth.rutas import obtener_usuario_desde_token
from base_datos.conexion import actualizar_logo_empresa, obtener_empresa_por_id

from .esquemas import EmpresaOut

router = APIRouter(prefix="/empresa", tags=["empresa"])

TIPOS_IMAGEN_PERMITIDOS = {"image/jpeg", "image/png", "image/webp", "image/gif"}


def _empresa_o_404(empresa_id: str) -> dict:
    empresa = obtener_empresa_por_id(empresa_id)
    if not empresa:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Empresa no encontrada.")
    return empresa


def _exigir_admin(usuario: UsuarioActual) -> None:
    if usuario.rol != "admin":
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "Solo el admin de la empresa puede cambiar el logo."
        )


@router.get("", response_model=EmpresaOut)
def obtener_mi_empresa(usuario: UsuarioActual = Depends(obtener_usuario_desde_token)):
    """Datos propios del negocio — para mostrarlos en la pestaña 'Mi negocio'."""
    empresa = _empresa_o_404(usuario.empresa_id)
    return {
        "id": empresa["id"],
        "nombre": empresa["nombre"],
        "rut": empresa["rut"],
        "tiene_logo": bool(empresa["logo_url"]),
    }


@router.post("/logo", status_code=status.HTTP_204_NO_CONTENT)
async def subir_logo_empresa(
    archivo: UploadFile = File(...),
    usuario: UsuarioActual = Depends(obtener_usuario_desde_token),
):
    """Sube (o reemplaza) el logo del negocio. Solo el admin de la empresa puede cambiarlo."""
    _exigir_admin(usuario)
    if archivo.content_type not in TIPOS_IMAGEN_PERMITIDOS:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "Solo se aceptan imágenes (JPEG, PNG, WEBP o GIF).",
        )

    extension = mimetypes.guess_extension(archivo.content_type) or ".jpg"
    ruta = f"logos/{usuario.empresa_id}{extension}"
    contenido = await archivo.read()

    try:
        subir_imagen(ruta, contenido, archivo.content_type)
    except RuntimeError as error:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(error))

    actualizar_logo_empresa(usuario.empresa_id, ruta)


@router.get("/logo")
def obtener_logo_empresa(usuario: UsuarioActual = Depends(obtener_usuario_desde_token)):
    """Devuelve los bytes del logo de esta empresa."""
    empresa = _empresa_o_404(usuario.empresa_id)
    if not empresa.get("logo_url"):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Esta empresa todavía no tiene logo.")

    try:
        contenido = descargar_imagen(empresa["logo_url"])
    except RuntimeError as error:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(error))
    if contenido is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "El logo no se encontró en el almacenamiento.")

    tipo, _ = mimetypes.guess_type(empresa["logo_url"])
    return Response(content=contenido, media_type=tipo or "application/octet-stream")


@router.delete("/logo", status_code=status.HTTP_204_NO_CONTENT)
def eliminar_logo_empresa(usuario: UsuarioActual = Depends(obtener_usuario_desde_token)):
    """Quita el logo actual (la empresa en sí no se toca)."""
    _exigir_admin(usuario)
    empresa = _empresa_o_404(usuario.empresa_id)
    if empresa.get("logo_url"):
        eliminar_imagen(empresa["logo_url"])
        actualizar_logo_empresa(usuario.empresa_id, None)
