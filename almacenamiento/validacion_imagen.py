"""
Validación de imágenes subidas: tamaño máximo y contenido real.

No se confía en el Content-Type que declara el navegador: se abre el archivo
con Pillow y se usa el formato que realmente tiene.
"""

import io

from fastapi import HTTPException, UploadFile, status
from PIL import Image, UnidentifiedImageError

TAMANO_MAXIMO_BYTES = 5 * 1024 * 1024  # 5 MB
_FORMATOS = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp", "GIF": "image/gif"}
Image.MAX_IMAGE_PIXELS = 40_000_000  # frena imágenes "bomba" de descompresión


async def leer_imagen_validada(archivo: UploadFile) -> tuple[bytes, str]:
    """Devuelve (bytes, content_type real). Lanza 413/422 si no es una imagen aceptable."""
    contenido = await archivo.read(TAMANO_MAXIMO_BYTES + 1)  # nunca carga más que el límite
    if len(contenido) > TAMANO_MAXIMO_BYTES:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "La imagen supera los 5 MB.")
    try:
        with Image.open(io.BytesIO(contenido)) as imagen:
            imagen.verify()
            formato = imagen.format
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        formato = None
    if formato not in _FORMATOS:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "Solo se aceptan imágenes (JPEG, PNG, WEBP o GIF) válidas.",
        )
    return contenido, _FORMATOS[formato]
