"""
Esqueleto de publicación (Fase 0.5). Un solo endpoint "hola mundo" para
confirmar que la cadena GitHub -> Render funciona en internet, antes de
construir el resto de la interfaz web.

Cómo correrlo localmente:
    pip install -r requirements.txt
    uvicorn app:app --reload
Luego abrir http://localhost:8000
"""

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles

from admin_central.rutas import router as router_admin_central
from auth.rutas import router as router_auth
from base_datos.conexion import contar_empresas
from catalogo.rutas import router as router_catalogo
from clientes.rutas import router as router_clientes
from empresa.rutas import router as router_empresa
from materiales.rutas import router as router_materiales
from productos.rutas import router as router_productos
from proveedores.rutas import router as router_proveedores
from ventas.rutas import router as router_ventas

app = FastAPI(title="Sistema Cotizador de Joyas")
app.include_router(router_auth)
app.include_router(router_admin_central)
app.include_router(router_catalogo)
app.include_router(router_clientes)
app.include_router(router_empresa)
app.include_router(router_proveedores)
app.include_router(router_materiales)
app.include_router(router_productos)
app.include_router(router_ventas)
app.mount("/app", StaticFiles(directory="static", html=True), name="static")


@app.get("/")
def inicio():
    return {
        "mensaje": "Sistema Cotizador de Joyas — publicado correctamente.",
        "estado": "Fase 0.5: esqueleto de publicación",
    }


@app.get("/salud")
def salud():
    """Endpoint simple para que Render confirme que el servicio está vivo."""
    return {"estado": "ok"}


@app.get("/db-check")
def verificar_base_datos():
    """
    Fase 1: prueba real de conexión a Supabase (no solo que las variables
    de entorno existan). Cuenta las filas de la tabla `empresas` — debería
    responder 0 (la tabla existe pero todavía no hay empresas registradas).
    """
    try:
        total = contar_empresas()
    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"No se pudo conectar a la base de datos: {error}",
        )
    return {
        "conexion_supabase": "ok",
        "empresas_registradas": total,
    }
