"""
Esqueleto de publicación (Fase 0.5). Un solo endpoint "hola mundo" para
confirmar que la cadena GitHub -> Render funciona en internet, antes de
construir el resto de la interfaz web.

Cómo correrlo localmente:
    pip install -r requirements.txt
    uvicorn app:app --reload
Luego abrir http://localhost:8000
"""

from fastapi import FastAPI

app = FastAPI(title="Sistema Cotizador de Joyas")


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
