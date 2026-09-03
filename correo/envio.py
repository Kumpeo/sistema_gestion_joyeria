"""
Envío de correos transaccionales vía la API de Resend (https://resend.com).

Se eligió Resend por ser simple para esto justamente: emails transaccionales
desde una app, sin tener que lidiar con SMTP. Usa la key de la variable de
entorno RESEND_API_KEY (configurada en Render, igual que las demás) — sin
ella, enviar_correo() lanza un error claro en vez de fallar en silencio o
mandar el correo a ningún lado.

El remitente por defecto (onboarding@resend.dev) es el dominio de pruebas de
Resend — funciona para enviar a cualquier destinatario sin tener que
verificar un dominio propio primero. Cuando haya un dominio propio para el
sistema, se puede verificar en Resend y cambiar RESEND_FROM sin tocar código.
"""

import os

import requests

_REMITENTE_POR_DEFECTO = "Sistema Cotizador de Joyas <onboarding@resend.dev>"


def enviar_correo(destinatario: str, asunto: str, cuerpo_html: str) -> None:
    api_key = os.environ.get("RESEND_API_KEY")
    if not api_key:
        raise RuntimeError(
            "Falta la variable de entorno RESEND_API_KEY. "
            "En Render: Environment -> Add variable -> RESEND_API_KEY "
            "(la API key de la cuenta de Resend)."
        )
    respuesta = requests.post(
        "https://api.resend.com/emails",
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json={
            "from": os.environ.get("RESEND_FROM", _REMITENTE_POR_DEFECTO),
            "to": [destinatario],
            "subject": asunto,
            "html": cuerpo_html,
        },
        timeout=15,
    )
    if not respuesta.ok:
        raise RuntimeError(f"No se pudo enviar el correo: {respuesta.status_code} {respuesta.text}")
