"""
Subida/descarga/borrado de imágenes (fotos o bocetos de cotizaciones) en
Supabase Storage, vía su API REST.

El resto del proyecto usa SQLAlchemy directo a Postgres (base_datos/conexion.py)
para todos los datos, pero los archivos binarios (imágenes) no viven en la
base de datos — viven en un bucket de Storage de Supabase, y solo se guarda
la ruta (`imagen_path`) en la columna `cotizaciones.imagen_path`.

Usa la service_role key (SUPABASE_SECRET_KEY) para autenticar — esa key
ignora Row Level Security, igual que la conexión a la base de datos. El
bucket debe crearse una sola vez a mano en el dashboard de Supabase
(Storage -> New bucket -> nombre "bocetos", privado, sin acceso público).
"""

import os

import requests

NOMBRE_BUCKET = "bocetos"


def _config() -> tuple[str, str]:
    url = os.environ.get("SUPABASE_URL")
    key = os.environ.get("SUPABASE_SECRET_KEY")
    if not url or not key:
        raise RuntimeError(
            "Faltan las variables de entorno SUPABASE_URL y/o SUPABASE_SECRET_KEY "
            "(necesarias para subir o leer imágenes en Supabase Storage)."
        )
    return url.rstrip("/"), key


def subir_imagen(ruta: str, contenido: bytes, content_type: str) -> None:
    """Sube (o reemplaza, con x-upsert) el archivo en `ruta` dentro del bucket."""
    url_base, key = _config()
    respuesta = requests.post(
        f"{url_base}/storage/v1/object/{NOMBRE_BUCKET}/{ruta}",
        headers={
            "Authorization": f"Bearer {key}",
            "apikey": key,
            "Content-Type": content_type,
            "x-upsert": "true",
        },
        data=contenido,
        timeout=30,
    )
    if not respuesta.ok:
        raise RuntimeError(f"No se pudo subir la imagen a Supabase Storage: {respuesta.text}")


def descargar_imagen(ruta: str) -> bytes | None:
    """Devuelve los bytes del archivo, o None si no existe (404)."""
    url_base, key = _config()
    respuesta = requests.get(
        f"{url_base}/storage/v1/object/{NOMBRE_BUCKET}/{ruta}",
        headers={"Authorization": f"Bearer {key}", "apikey": key},
        timeout=30,
    )
    if respuesta.status_code == 404:
        return None
    if not respuesta.ok:
        raise RuntimeError(f"No se pudo descargar la imagen de Supabase Storage: {respuesta.text}")
    return respuesta.content


def eliminar_imagen(ruta: str) -> None:
    """Borra el archivo. No falla si ya no existe."""
    url_base, key = _config()
    requests.delete(
        f"{url_base}/storage/v1/object/{NOMBRE_BUCKET}/{ruta}",
        headers={"Authorization": f"Bearer {key}", "apikey": key},
        timeout=30,
    )
